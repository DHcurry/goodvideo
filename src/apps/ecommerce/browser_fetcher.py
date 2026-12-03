"""Playwright browser-based product & video page fetcher (reuses installed Edge/Chrome).

Handles JS-rendered SPAs (Douyin, Xiaohongshu, Kuaishou, generic e-commerce pages)
by passively observing normal page API responses and rendered DOM elements.
Supports a user-operated persistent login profile (e.g. QR login in a visible
browser window) and optional user-supplied platform cookies. Never attempts to
solve or bypass CAPTCHAs.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import threading
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

import httpx

from .models import PlatformType
from .video_composer import resolve_ffmpeg_executable
from ...utils import get_logger

logger = get_logger(__name__)

BROWSER_PROFILE_DIR = os.path.join("output", "ecommerce", "browser_profile")
PLATFORM_COOKIES_PATH = os.path.join("output", "ecommerce", "platform_cookies.json")

PLATFORM_LOGIN_URLS = {
    "douyin": "https://www.douyin.com/",
    "xiaohongshu": "https://www.xiaohongshu.com/",
    "kuaishou": "https://www.kuaishou.com/",
}

PLATFORM_COOKIE_DOMAINS = {
    "douyin": ".douyin.com",
    "xiaohongshu": ".xiaohongshu.com",
    "kuaishou": ".kuaishou.com",
}

_BROWSER_LOCK = threading.Lock()


@dataclass
class BrowserFetchResult:
    final_url: str = ""
    title: str = ""
    description: str = ""
    price: Optional[str] = None
    hashtags: List[str] = field(default_factory=list)
    main_image_urls: List[str] = field(default_factory=list)
    detail_image_urls: List[str] = field(default_factory=list)
    video_url: Optional[str] = None
    hit_login_wall: bool = False
    error: Optional[str] = None


def find_chromium_executable() -> Optional[str]:
    """Locate an installed Chromium-based browser (Edge/Chrome) to avoid downloading 300MB Chromium."""
    candidates = [
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
        "/Applications/Arc.app/Contents/MacOS/Arc",
        "/usr/bin/google-chrome",
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
    ]
    for path in candidates:
        if os.path.isfile(path) and os.access(path, os.X_OK):
            return path
    return None


def load_platform_cookies() -> Dict[str, str]:
    if not os.path.isfile(PLATFORM_COOKIES_PATH):
        return {}
    try:
        with open(PLATFORM_COOKIES_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        return {str(k): str(v) for k, v in data.items() if v}
    except Exception:
        return {}


def save_platform_cookie(platform: str, cookie_str: str) -> Dict[str, str]:
    os.makedirs(os.path.dirname(PLATFORM_COOKIES_PATH), exist_ok=True)
    cookies = load_platform_cookies()
    cleaned = (cookie_str or "").strip()
    if cleaned:
        cookies[platform] = cleaned
    else:
        cookies.pop(platform, None)
    with open(PLATFORM_COOKIES_PATH, "w", encoding="utf-8") as f:
        json.dump(cookies, f, ensure_ascii=False, indent=2)
    return cookies


def get_platform_auth_status() -> Dict[str, Any]:
    exe = find_chromium_executable()
    cookies = load_platform_cookies()
    profile_exists = os.path.isdir(BROWSER_PROFILE_DIR) and any(os.scandir(BROWSER_PROFILE_DIR))
    return {
        "browser_available": bool(exe),
        "browser_name": os.path.basename(exe) if exe else None,
        "profile_initialized": profile_exists,
        "cookies_configured": {
            "douyin": bool(cookies.get("douyin") or os.getenv("DOUYIN_COOKIE")),
            "xiaohongshu": bool(cookies.get("xiaohongshu") or os.getenv("XHS_COOKIE")),
            "kuaishou": bool(cookies.get("kuaishou") or os.getenv("KUAISHOU_COOKIE")),
        },
    }


def _parse_cookie_string(cookie_str: str, domain: str) -> List[Dict[str, Any]]:
    parsed: List[Dict[str, Any]] = []
    for part in (cookie_str or "").split(";"):
        part = part.strip()
        if "=" not in part:
            continue
        name, val = part.split("=", 1)
        name = name.strip()
        val = val.strip()
        if name:
            parsed.append({
                "name": name,
                "value": val,
                "domain": domain,
                "path": "/",
            })
    return parsed


def open_interactive_login_browser(platform: str = "douyin") -> Dict[str, Any]:
    """Open a visible Edge/Chrome window with the persistent profile so the user can sign in."""
    exe = find_chromium_executable()
    if not exe:
        raise RuntimeError("未检测到本机 Chrome/Edge 浏览器，无法打开可视化登录窗口。")

    target_url = PLATFORM_LOGIN_URLS.get(platform, PLATFORM_LOGIN_URLS["douyin"])
    os.makedirs(BROWSER_PROFILE_DIR, exist_ok=True)

    # Launch Edge/Chrome directly with the dedicated user-data-dir in the background so
    # the user can complete QR login interactively and close the browser when done.
    subprocess.Popen(
        [
            exe,
            f"--user-data-dir={os.path.abspath(BROWSER_PROFILE_DIR)}",
            "--no-first-run",
            "--no-default-browser-check",
            target_url,
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return {
        "ok": True,
        "platform": platform,
        "url": target_url,
        "message": f"已在 {os.path.basename(exe)} 中打开 {platform} 页面，请扫码登录后关闭该浏览器窗口，再点击「重新解析链接」。",
    }


def _extract_douyin_detail_payload(aweme: Dict[str, Any], result: BrowserFetchResult) -> None:
    desc = str(aweme.get("desc") or "").strip()
    if desc:
        tags = re.findall(r"#([^\s#]+)", desc)
        if tags:
            result.hashtags = list(dict.fromkeys([*result.hashtags, *tags]))
        clean_title = re.sub(r"#[^\s#]+", "", desc).strip()
        result.title = clean_title[:100] or desc[:100]
        result.description = desc

    # Multi-image / carousel post
    for img_obj in aweme.get("images") or []:
        if isinstance(img_obj, dict):
            urls = img_obj.get("url_list") or img_obj.get("download_url_list") or []
            if urls and urls[0] not in result.main_image_urls:
                result.main_image_urls.append(urls[0])

    # Video covers & playback URL
    vid = aweme.get("video") or {}
    if isinstance(vid, dict):
        for key in ("origin_cover", "cover", "dynamic_cover"):
            ul = (vid.get(key) or {}).get("url_list") or []
            if ul and ul[0] not in result.main_image_urls:
                result.main_image_urls.append(ul[0])
                break
        play_urls = (vid.get("play_addr") or {}).get("url_list") or []
        if play_urls and not result.video_url:
            result.video_url = play_urls[0]

    # Attached e-commerce anchor / product promotions if present
    for promo_key in ("promotions", "simple_promotions", "product_info"):
        promos = aweme.get(promo_key)
        if isinstance(promos, list):
            for p in promos:
                if not isinstance(p, dict):
                    continue
                if p.get("title") and not result.title:
                    result.title = str(p["title"])
                if p.get("price") and not result.price:
                    raw_p = p["price"]
                    # Douyin often stores price in cents
                    try:
                        val = float(raw_p)
                        result.price = f"{val / 100:.2f}" if val > 1000 and float(val).is_integer() else str(raw_p)
                    except Exception:
                        result.price = str(raw_p)
                for img_field in ("images", "imgs", "cover"):
                    im = p.get(img_field)
                    if isinstance(im, list):
                        for entry in im:
                            u = entry.get("url_list", [None])[0] if isinstance(entry, dict) else (entry if isinstance(entry, str) else None)
                            if u and u not in result.main_image_urls:
                                result.main_image_urls.append(u)
                    elif isinstance(im, dict):
                        ul = im.get("url_list") or []
                        if ul and ul[0] not in result.main_image_urls:
                            result.main_image_urls.append(ul[0])


def _extract_xhs_feed_payload(payload: Dict[str, Any], result: BrowserFetchResult) -> None:
    items = ((payload.get("data") or {}).get("items")) or []
    if not items:
        return
    card = (items[0] or {}).get("note_card") or {}
    title = str(card.get("title") or "").strip()
    desc = str(card.get("desc") or "").strip()
    if title:
        result.title = title[:120]
    if desc:
        result.description = desc
        tags = re.findall(r"#([^\s#\[\]]+)", desc)
        if tags:
            result.hashtags = list(dict.fromkeys([*result.hashtags, *tags]))
    for img in card.get("image_list") or []:
        if not isinstance(img, dict):
            continue
        url = img.get("url_default") or img.get("url_pre") or img.get("url")
        if url and url not in result.main_image_urls:
            result.main_image_urls.append(url)


def fetch_page_with_browser(
    url: str,
    platform: PlatformType,
    timeout_ms: int = 22000,
) -> BrowserFetchResult:
    """Render target URL in headless Edge/Chrome using Playwright and capture public/session metadata."""
    result = BrowserFetchResult(final_url=url)

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        result.error = "playwright 未安装"
        return result

    exe = find_chromium_executable()
    cookies_map = load_platform_cookies()

    with _BROWSER_LOCK:
        try:
            with sync_playwright() as p:
                launch_kwargs: Dict[str, Any] = {
                    "headless": True,
                    "args": ["--mute-audio"],
                }
                if exe:
                    launch_kwargs["executable_path"] = exe

                # Try persistent profile first (reuses user's QR login session if available);
                # if the profile is locked by an open login window, gracefully fall back to a fresh context.
                ctx = None
                browser = None
                try:
                    os.makedirs(BROWSER_PROFILE_DIR, exist_ok=True)
                    ctx = p.chromium.launch_persistent_context(
                        user_data_dir=os.path.abspath(BROWSER_PROFILE_DIR),
                        viewport={"width": 1280, "height": 840},
                        locale="zh-CN",
                        **launch_kwargs,
                    )
                except Exception as lock_exc:
                    logger.info("Persistent profile busy (%s); falling back to ephemeral browser context", lock_exc)
                    browser = p.chromium.launch(**launch_kwargs)
                    ctx = browser.new_context(viewport={"width": 1280, "height": 840}, locale="zh-CN")

                try:
                    # Inject optional user-provided cookies for the platform
                    plat_key = platform.value
                    cookie_str = cookies_map.get(plat_key) or os.getenv(f"{plat_key.upper()}_COOKIE", "")
                    if cookie_str and plat_key in PLATFORM_COOKIE_DOMAINS:
                        parsed_cookies = _parse_cookie_string(cookie_str, PLATFORM_COOKIE_DOMAINS[plat_key])
                        if parsed_cookies:
                            ctx.add_cookies(parsed_cookies)

                    page = ctx.new_page()
                    aweme_id_match = re.search(r"/(?:video|note)/(\d{10,25})", url)
                    target_aweme_id = aweme_id_match.group(1) if aweme_id_match else None
                    captured_primary = {"done": False}

                    def _on_response(resp) -> None:
                        try:
                            r_url = resp.url
                            if resp.status != 200:
                                return
                            if "/aweme/v1/web/aweme/detail/" in r_url:
                                if captured_primary["done"]:
                                    return
                                data = resp.json()
                                aweme = data.get("aweme_detail") if isinstance(data, dict) else None
                                if isinstance(aweme, dict) and aweme:
                                    resp_id = str(aweme.get("aweme_id") or "")
                                    if target_aweme_id and resp_id and resp_id != target_aweme_id:
                                        return
                                    _extract_douyin_detail_payload(aweme, result)
                                    captured_primary["done"] = True
                            elif "/api/sns/web/v1/feed" in r_url:
                                if captured_primary["done"]:
                                    return
                                data = resp.json()
                                if isinstance(data, dict):
                                    _extract_xhs_feed_payload(data, result)
                                    if result.main_image_urls or result.title:
                                        captured_primary["done"] = True
                        except Exception:
                            pass

                    page.on("response", _on_response)
                    page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
                    # Wait briefly for SPA API hydration
                    page.wait_for_timeout(4800)

                    result.final_url = page.url or url
                    page_title = (page.title() or "").strip()

                    # Strip trailing platform suffixes from browser title
                    clean_page_title = re.sub(r"\s*[-_|]\s*(?:抖音|小红书|快手|淘宝|天猫|京东).*$", "", page_title).strip()
                    if clean_page_title and not result.title:
                        result.title = clean_page_title[:120]

                    # Inspect rendered DOM for fallback images / text if API payload wasn't intercepted
                    if not result.main_image_urls:
                        dom_imgs = page.eval_on_selector_all(
                            "img",
                            """els => els
                                .map(e => ({
                                    src: e.currentSrc || e.src || e.getAttribute('data-src') || '',
                                    w: e.naturalWidth || 0,
                                    h: e.naturalHeight || 0
                                }))
                                .filter(x => x.src.startsWith('http') && x.w >= 260 && x.h >= 260)
                                .slice(0, 10)
                            """,
                        )
                        for item in dom_imgs:
                            src = item.get("src", "")
                            low = src.lower()
                            if any(bad in low for bad in ("avatar", "logo", "icon", "qrcode", "douyinstatic.com/obj/douyin-pc-web")):
                                continue
                            if src not in result.main_image_urls:
                                result.main_image_urls.append(src)

                    # Extract <video poster> or <video src> if present
                    if not result.main_image_urls:
                        posters = page.eval_on_selector_all(
                            "video",
                            "els => els.map(e => e.poster || '').filter(s => s.startsWith('http')).slice(0, 2)",
                        )
                        for poster in posters:
                            if poster not in result.main_image_urls:
                                result.main_image_urls.append(poster)

                    body_text = (page.inner_text("body") or "")[:600]
                    gate_words = ("滑动拼图", "安全验证", "请完成验证", "登录查看", "captcha")
                    if any(g in body_text.lower() for g in gate_words) and not result.main_image_urls and not result.video_url:
                        result.hit_login_wall = True
                finally:
                    ctx.close()
                    if browser is not None:
                        browser.close()
        except Exception as exc:
            logger.warning("Playwright browser fetch failed for %s: %s", url, exc)
            result.error = str(exc)

    return result


def extract_keyframes_from_video_file(
    video_path: str,
    dest_dir: str,
    prefix: str = "frame",
    count: int = 4,
) -> List[str]:
    """Extract evenly spaced product keyframes from a local MP4 video using FFmpeg."""
    ffmpeg_bin = resolve_ffmpeg_executable()
    if not ffmpeg_bin or not os.path.isfile(video_path):
        return []

    os.makedirs(dest_dir, exist_ok=True)
    # Probe duration via ffmpeg -i
    duration = 10.0
    try:
        probe = subprocess.run([ffmpeg_bin, "-i", video_path], capture_output=True, text=True, timeout=10)
        m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", probe.stderr or "")
        if m:
            d = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
            if d > 0.5:
                duration = d
    except Exception:
        pass

    ratios = [0.15, 0.40, 0.65, 0.85][:count]
    saved: List[str] = []
    for idx, r in enumerate(ratios, start=1):
        ts = max(0.2, min(duration - 0.2, duration * r))
        out_path = os.path.join(dest_dir, f"{prefix}_{idx}.jpg")
        try:
            res = subprocess.run(
                [
                    ffmpeg_bin,
                    "-y",
                    "-ss", f"{ts:.2f}",
                    "-i", video_path,
                    "-vframes", "1",
                    "-q:v", "2",
                    out_path,
                ],
                capture_output=True,
                timeout=20,
            )
            if res.returncode == 0 and os.path.isfile(out_path) and os.path.getsize(out_path) > 2048:
                saved.append(out_path)
        except Exception as exc:
            logger.debug("Keyframe extraction failed at %.2fs: %s", ts, exc)
    return saved


def download_and_extract_video_keyframes(
    video_url: str,
    dest_dir: str,
    referer: Optional[str] = None,
    count: int = 3,
) -> List[str]:
    """Download a short video stream locally and extract crisp product keyframes via FFmpeg."""
    if not video_url or not video_url.startswith(("http://", "https://")):
        return []

    os.makedirs(dest_dir, exist_ok=True)
    tmp_video = os.path.join(dest_dir, "source_ref_video.mp4")
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        ),
    }
    if referer:
        headers["Referer"] = referer
    else:
        parsed = urlparse(video_url)
        headers["Referer"] = f"{parsed.scheme}://{parsed.netloc}/"

    try:
        # Cap download at 30MB so huge videos never stall parsing
        with httpx.Client(headers=headers, follow_redirects=True, timeout=20.0) as client:
            with client.stream("GET", video_url) as resp:
                if resp.status_code >= 400:
                    return []
                total = 0
                max_bytes = 30 * 1024 * 1024
                with open(tmp_video, "wb") as f:
                    for chunk in resp.iter_bytes(chunk_size=65536):
                        if not chunk:
                            continue
                        total += len(chunk)
                        if total > max_bytes:
                            break
                        f.write(chunk)
        if not os.path.isfile(tmp_video) or os.path.getsize(tmp_video) < 20_000:
            return []
        frames = extract_keyframes_from_video_file(tmp_video, dest_dir, prefix="video_frame", count=count)
        try:
            os.remove(tmp_video)
        except OSError:
            pass
        return frames
    except Exception as exc:
        logger.warning("Failed to extract keyframes from video URL: %s", exc)
        return []
