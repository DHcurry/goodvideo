"""Product link parser for Douyin, Kuaishou, Xiaohongshu, Taobao, JD, and generic URLs.

Extracts URLs from pasted share copy, detects the platform, fetches public or
user-authenticated page metadata/images/video streams (using Playwright + user's
local login profile/cookies when available, without attempting to bypass CAPTCHAs),
and caches discovered images under ``output/ecommerce/{project_id}/images/``.
"""

from __future__ import annotations

import json
import os
import re
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import unquote, urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

from .browser_fetcher import fetch_page_with_browser, load_platform_cookies
from .models import PlatformType
from ...utils import get_logger

logger = get_logger(__name__)

URL_REGEX = re.compile(r"https?://[^\s<>\"'\]\)]+", re.IGNORECASE)
PRICE_REGEX = re.compile(r"(?:¥|￥|RMB\s*|价格[:：]\s*)(\d+(?:\.\d{1,2})?)")
HASHTAG_REGEX = re.compile(r"#\s*([^\s#，。,！!？?]{1,24})")

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}

LOGIN_WALL_TEXT_KEYWORDS = (
    "验证码",
    "安全验证",
    "请先登录",
    "登录后查看",
    "扫码登录",
    "立即登录",
    "滑动拼图",
    "人机验证",
    "访问受限",
    "请完成验证",
    "captcha",
    "verifycenter",
)

LOGIN_WALL_URL_KEYWORDS = (
    "passport.",
    "verifycenter",
    "login.taobao",
    "login.tmall",
    "login.m.taobao",
    "passport.jd.com",
    "/login",
    "/verify",
    "/captcha",
    "captcha.",
)

PLATFORM_DISPLAY_NAMES: Dict[PlatformType, str] = {
    PlatformType.DOUYIN: "抖音",
    PlatformType.KUAISHOU: "快手",
    PlatformType.XIAOHONGSHU: "小红书",
    PlatformType.TAOBAO: "淘宝/天猫",
    PlatformType.JD: "京东",
    PlatformType.GENERIC: "网页",
    PlatformType.MANUAL: "手动录入",
}


@dataclass
class ParsedLinkResult:
    platform: PlatformType = PlatformType.MANUAL
    source_url: Optional[str] = None
    title: str = ""
    price: Optional[str] = None
    raw_detail_text: str = ""
    main_image_urls: List[str] = field(default_factory=list)
    detail_image_urls: List[str] = field(default_factory=list)
    video_url: Optional[str] = None
    parse_warning: Optional[str] = None


def extract_url_from_text(text: str) -> Optional[str]:
    """Extract the first HTTP/HTTPS URL from pasted share text (Douyin/XHS/Kuaishou)."""
    if not text:
        return None
    match = URL_REGEX.search(text.strip())
    if not match:
        return None
    return match.group(0).rstrip(".,;!?，。；！？）】》")


def detect_platform(url: Optional[str], raw_text: str = "") -> PlatformType:
    """Identify the e-commerce / social platform from URL or share copy."""
    combined = f"{url or ''} {raw_text or ''}".lower()
    if any(k in combined for k in ("douyin.com", "iesdouyin.com", "jinritemai.com", "haohuo.jinritemai", "抖音", "dou音")):
        return PlatformType.DOUYIN
    if any(k in combined for k in ("kuaishou.com", "chenzhongtech.com", "kwaixiaodian.com", "快手")):
        return PlatformType.KUAISHOU
    if any(k in combined for k in ("xiaohongshu.com", "xhslink.com", "小红书")):
        return PlatformType.XIAOHONGSHU
    if any(k in combined for k in ("taobao.com", "tmall.com", "tb.cn", "淘宝", "天猫")):
        return PlatformType.TAOBAO
    if any(k in combined for k in ("jd.com", "3.cn", "京东")):
        return PlatformType.JD
    if url:
        return PlatformType.GENERIC
    return PlatformType.MANUAL


def extract_share_copy_details(raw_text: str, url: Optional[str]) -> Tuple[str, List[str]]:
    """Clean pasted Chinese share copy into (clean_title_hint, extracted_hashtags)."""
    cleaned = raw_text or ""
    if url:
        cleaned = cleaned.replace(url, " ")

    hashtags = [m.strip() for m in HASHTAG_REGEX.findall(cleaned) if m.strip()]
    hashtags = list(dict.fromkeys(hashtags))

    # Prefer bracketed product name like 【...】 if present in Douyin/Taobao share copy
    bracket_matches = [
        m.strip()
        for m in re.findall(r"【([^】]{4,80})】", cleaned)
        if not any(k in m for k in ("口令", "复制", "打开"))
    ]
    if bracket_matches:
        return bracket_matches[0][:80], hashtags

    # Strip boilerplate share prefixes & suffixes (e.g. "2.07 :2pm KJI:/ O@K.jc 07/09 ...")
    noise_patterns = [
        r"^\s*\d+\.\d+\s+(?:[A-Za-z0-9:@._/\-]+\s+){1,6}(?:\d{2}/\d{2}\s+)?",
        r"\d+\.\d+\s+复制打开(?:抖音|Dou音|快手|小红书)[，,\s]*(?:看看)?",
        r"复制此链接[，,\s]*打开(?:抖音|Dou音|快手|小红书|淘宝)[^，。\n！!]*[！!]?",
        r"复制打开(?:抖音|Dou音|快手|小红书)[^，。\n！!]*[！!]?",
        r"长按复制此条消息[^，。\n！!]*[！!]?",
        r"打开(?:抖音|Dou音|快手|小红书|淘宝|天猫|京东)[^，。\n！!]*[！!]?",
        r"【[^】]*(?:口令|复制|打开)[^】]*】",
        r"直接观看视频[！!]?",
        r"立即抢购",
    ]
    for pat in noise_patterns:
        cleaned = re.sub(pat, " ", cleaned, flags=re.IGNORECASE)

    title_only = HASHTAG_REGEX.sub(" ", cleaned)
    title_only = re.sub(r"\s+", " ", title_only).strip(" -|，。：:、")
    return (title_only[:80] if len(title_only) >= 4 else ""), hashtags


def extract_title_hint_from_share_text(raw_text: str, url: Optional[str]) -> str:
    """Pull a readable product title hint from pasted Chinese share copy."""
    title_hint, _ = extract_share_copy_details(raw_text, url)
    return title_hint


def _clean_image_url(raw_url: str, base_url: str) -> Optional[str]:
    if not raw_url:
        return None
    u = raw_url.strip()
    if u.startswith("data:") or u.startswith("javascript:") or u.startswith("blob:"):
        return None
    if u.startswith("//"):
        u = "https:" + u
    elif not u.startswith(("http://", "https://")):
        u = urljoin(base_url, u)
    lower = u.lower()
    if any(
        skip in lower
        for skip in (
            "avatar",
            "logo",
            "icon",
            "favicon",
            "qrcode",
            "sprite",
            "1x1",
            "blank.gif",
            "emoji",
            "badge",
            "placeholder",
        )
    ):
        return None
    return u


def _extract_from_json_ld(soup: BeautifulSoup, base_url: str) -> Tuple[str, Optional[str], str, List[str]]:
    title = ""
    price: Optional[str] = None
    desc = ""
    images: List[str] = []

    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        raw = script.string or script.get_text() or ""
        if not raw.strip():
            continue
        try:
            payload = json.loads(raw)
        except Exception:
            continue
        items = payload if isinstance(payload, list) else [payload]
        for item in items:
            if not isinstance(item, dict):
                continue
            item_type = str(item.get("@type", "")).lower()
            if "product" in item_type or "offer" in item_type or item.get("name"):
                if not title and isinstance(item.get("name"), str):
                    title = item["name"].strip()
                if not desc and isinstance(item.get("description"), str):
                    desc = item["description"].strip()
                img_field = item.get("image")
                if isinstance(img_field, str):
                    c = _clean_image_url(img_field, base_url)
                    if c:
                        images.append(c)
                elif isinstance(img_field, list):
                    for entry in img_field:
                        url_candidate = entry.get("url") if isinstance(entry, dict) else entry
                        if isinstance(url_candidate, str):
                            c = _clean_image_url(url_candidate, base_url)
                            if c:
                                images.append(c)
                offers = item.get("offers")
                if isinstance(offers, dict) and offers.get("price") and not price:
                    price = str(offers["price"])
                elif (
                    isinstance(offers, list)
                    and offers
                    and isinstance(offers[0], dict)
                    and offers[0].get("price")
                    and not price
                ):
                    price = str(offers[0]["price"])

    return title, price, desc, images


def _walk_embedded_json(
    node: Any,
    base_url: str,
    titles: List[str],
    descs: List[str],
    prices: List[str],
    images: List[str],
    depth: int = 0,
) -> None:
    if depth > 7 or len(images) >= 16:
        return
    if isinstance(node, dict):
        for k, v in node.items():
            kl = str(k).lower()
            if isinstance(v, str):
                vs = v.strip()
                if not vs:
                    continue
                if kl in ("title", "itemtitle", "product_name", "productname", "goodstitle", "name") and 4 <= len(vs) <= 140:
                    if vs not in titles:
                        titles.append(vs)
                elif kl in ("desc", "description", "caption", "content", "share_desc") and 6 <= len(vs) <= 1200:
                    if vs not in descs:
                        descs.append(vs)
                elif kl in ("price", "min_price", "minprice", "saleprice", "market_price"):
                    m = re.search(r"\d+(?:\.\d{1,2})?", vs)
                    if m and m.group(0) not in prices:
                        prices.append(m.group(0))
                elif kl in ("url", "src", "picurl", "imgurl", "coverurl", "url_default", "urldefault") and vs.startswith(("http", "//")):
                    if any(ext in vs.lower() for ext in (".jpg", ".jpeg", ".png", ".webp", "image", "img", "pic", "tos-cn", "xhscdn", "alicdn")):
                        cleaned = _clean_image_url(vs, base_url)
                        if cleaned and cleaned not in images:
                            images.append(cleaned)
            elif isinstance(v, (int, float)) and kl in ("price", "min_price", "minprice", "saleprice"):
                if v > 0:
                    prices.append(str(v))
            elif isinstance(v, list):
                if kl in ("url_list", "urllist", "images", "imagelist", "infolist", "pics", "cover"):
                    for item in v[:8]:
                        if isinstance(item, str):
                            cleaned = _clean_image_url(item, base_url)
                            if cleaned and cleaned not in images:
                                images.append(cleaned)
                        else:
                            _walk_embedded_json(item, base_url, titles, descs, prices, images, depth + 1)
                else:
                    for item in v[:12]:
                        _walk_embedded_json(item, base_url, titles, descs, prices, images, depth + 1)
            elif isinstance(v, dict):
                _walk_embedded_json(v, base_url, titles, descs, prices, images, depth + 1)
    elif isinstance(node, list):
        for item in node[:12]:
            _walk_embedded_json(item, base_url, titles, descs, prices, images, depth + 1)


def _extract_from_embedded_json(soup: BeautifulSoup, html: str, base_url: str) -> Tuple[str, Optional[str], str, List[str]]:
    """Extract standard SSR metadata from RENDER_DATA / __INITIAL_STATE__ / _ROUTER_DATA / __NEXT_DATA__."""
    payloads: List[Any] = []

    render_script = soup.find("script", attrs={"id": "RENDER_DATA"})
    if render_script and (render_script.string or render_script.get_text()):
        raw = (render_script.string or render_script.get_text() or "").strip()
        try:
            payloads.append(json.loads(unquote(raw)))
        except Exception:
            pass

    next_script = soup.find("script", attrs={"id": "__NEXT_DATA__"})
    if next_script and (next_script.string or next_script.get_text()):
        raw = (next_script.string or next_script.get_text() or "").strip()
        try:
            payloads.append(json.loads(raw))
        except Exception:
            pass

    for pattern in (
        r"window\._ROUTER_DATA\s*=\s*(\{.*?\})\s*;?\s*</script>",
        r"window\.__INITIAL_STATE__\s*=\s*(\{.*?\})\s*;?\s*</script>",
    ):
        m = re.search(pattern, html, flags=re.DOTALL)
        if m:
            raw_json = m.group(1).replace(":undefined", ":null")
            try:
                payloads.append(json.loads(raw_json))
            except Exception:
                pass

    titles: List[str] = []
    descs: List[str] = []
    prices: List[str] = []
    images: List[str] = []

    for payload in payloads:
        _walk_embedded_json(payload, base_url, titles, descs, prices, images)

    best_title = titles[0] if titles else ""
    best_desc = descs[0] if descs else ""
    best_price = prices[0] if prices else None
    return best_title, best_price, best_desc, images


def _is_login_or_verify_wall(final_url: str, page_title: str, body_text_sample: str) -> bool:
    url_lower = (final_url or "").lower()
    if any(k in url_lower for k in LOGIN_WALL_URL_KEYWORDS):
        return True
    check_text = f"{page_title} {body_text_sample[:320]}".lower()
    if any(k in check_text for k in LOGIN_WALL_TEXT_KEYWORDS):
        return True
    return False


def _extract_metadata_from_html(
    html: str,
    final_url: str,
) -> Tuple[str, Optional[str], str, List[str], bool]:
    soup = BeautifulSoup(html or "", "html.parser")
    page_title = (soup.title.string or "").strip() if soup.title and soup.title.string else ""
    body_text_sample = soup.get_text(" ", strip=True)[:1000]

    hit_gate = _is_login_or_verify_wall(final_url, page_title, body_text_sample)

    ld_title, ld_price, ld_desc, ld_images = _extract_from_json_ld(soup, final_url)
    ssr_title, ssr_price, ssr_desc, ssr_images = _extract_from_embedded_json(soup, html or "", final_url)

    def _meta(attr_name: str, attr_val: str) -> str:
        tag = soup.find("meta", attrs={attr_name: attr_val})
        return (tag.get("content") or "").strip() if tag else ""

    og_title = _meta("property", "og:title") or _meta("name", "twitter:title")
    og_desc = _meta("property", "og:description") or _meta("name", "description")
    og_image = _meta("property", "og:image") or _meta("name", "twitter:image")

    chosen_title = ld_title or ssr_title or og_title or ("" if hit_gate else page_title)

    chosen_price = ld_price or ssr_price
    if not chosen_price:
        m = PRICE_REGEX.search(f"{og_desc} {ssr_desc} {body_text_sample}")
        if m:
            chosen_price = m.group(1)

    detail_chunks = [c for c in (ld_desc, ssr_desc, og_desc) if c]
    if not hit_gate and len(body_text_sample) > 40 and not detail_chunks:
        detail_chunks.append(body_text_sample[:700])
    detail_text = "\n".join(dict.fromkeys(detail_chunks))

    discovered_images: List[str] = []
    for img_u in [*ld_images, *ssr_images]:
        cleaned = _clean_image_url(img_u, final_url)
        if cleaned and cleaned not in discovered_images:
            discovered_images.append(cleaned)
    if og_image:
        cleaned = _clean_image_url(og_image, final_url)
        if cleaned and cleaned not in discovered_images:
            discovered_images.append(cleaned)

    if not hit_gate:
        for img_tag in soup.find_all("img"):
            cand = img_tag.get("src") or img_tag.get("data-src") or img_tag.get("data-original")
            cleaned = _clean_image_url(cand or "", final_url)
            if cleaned and cleaned not in discovered_images:
                discovered_images.append(cleaned)
            if len(discovered_images) >= 12:
                break

    if hit_gate and discovered_images and (ld_title or ssr_title or og_title) and detail_text:
        hit_gate = False

    return chosen_title, chosen_price, detail_text, discovered_images, hit_gate


def _get_saved_cookie(platform: PlatformType) -> Optional[str]:
    cookies_map = load_platform_cookies()
    key = platform.value
    env_map = {
        "douyin": "DOUYIN_COOKIE",
        "xiaohongshu": "XHS_COOKIE",
        "kuaishou": "KUAISHOU_COOKIE",
    }
    return (cookies_map.get(key) or os.getenv(env_map.get(key, ""), "") or "").strip() or None


def parse_product_link(
    link_or_text: str,
    timeout: float = 12.0,
    use_browser: bool = True,
) -> ParsedLinkResult:
    """Parse a pasted product URL or share copy into structured metadata.

    First tries fast HTTP fetch (attaching user's saved platform Cookie if configured).
    If the page is a JS-rendered SPA or hits a login wall and ``use_browser=True``,
    falls back to Playwright using the user's local browser profile/cookies.
    Never attempts to solve or bypass CAPTCHAs.
    """
    url = extract_url_from_text(link_or_text)
    platform = detect_platform(url, link_or_text)
    share_title_hint, share_hashtags = extract_share_copy_details(link_or_text, url)

    price_match = PRICE_REGEX.search(link_or_text or "")
    share_price = price_match.group(1) if price_match else None

    fallback_share_detail = ""
    if share_title_hint or share_hashtags:
        parts: List[str] = []
        if share_title_hint:
            parts.append(share_title_hint)
        if share_hashtags:
            parts.append("相关标签：" + " / ".join(share_hashtags))
        fallback_share_detail = "\n".join(parts)

    result = ParsedLinkResult(
        platform=platform,
        source_url=url,
        title=share_title_hint,
        price=share_price,
    )

    if not url:
        result.raw_detail_text = (link_or_text or "").strip()
        if not result.title:
            result.title = result.raw_detail_text[:40] or "未命名带货商品"
        return result

    saved_cookie = _get_saved_cookie(platform)
    req_headers = dict(DEFAULT_HEADERS)
    if saved_cookie:
        req_headers["Cookie"] = saved_cookie

    html = ""
    final_url = url
    http_status_error: Optional[int] = None
    fetch_exception: Optional[Exception] = None

    try:
        with httpx.Client(headers=req_headers, follow_redirects=True, timeout=timeout) as client:
            resp = client.get(url)
            final_url = str(resp.url)
            result.source_url = final_url
            result.platform = detect_platform(final_url, link_or_text)
            if resp.status_code >= 400:
                http_status_error = resp.status_code
            else:
                html = resp.text or ""
    except Exception as exc:
        logger.warning("Failed to fetch product URL %s: %s", url, exc)
        fetch_exception = exc

    chosen_title = ""
    chosen_price: Optional[str] = None
    detail_text = ""
    discovered_images: List[str] = []
    hit_gate = False

    if html:
        chosen_title, chosen_price, detail_text, discovered_images, hit_gate = _extract_metadata_from_html(
            html, final_url
        )

    # For JS-rendered SPAs (Douyin/XHS/Kuaishou) or when plain HTTP hit a gate / returned no images,
    # passively render with the user's Playwright browser profile & saved cookies.
    need_browser = bool(
        use_browser
        and (
            http_status_error is not None
            or fetch_exception is not None
            or hit_gate
            or not discovered_images
        )
    )
    if need_browser:
        b_res = fetch_page_with_browser(final_url, result.platform)
        if b_res.final_url:
            final_url = b_res.final_url
            result.source_url = final_url
            result.platform = detect_platform(final_url, link_or_text)
        if b_res.title and not b_res.title.startswith("#"):
            chosen_title = b_res.title
        elif share_title_hint:
            chosen_title = share_title_hint
        elif b_res.title:
            chosen_title = b_res.title
        if b_res.price and not chosen_price:
            chosen_price = b_res.price
        if b_res.description:
            desc_block = b_res.description
            if b_res.hashtags:
                desc_block += "\n相关标签：" + " / ".join(b_res.hashtags)
            detail_text = desc_block
        if b_res.main_image_urls:
            discovered_images = list(dict.fromkeys([*b_res.main_image_urls, *discovered_images]))
        if b_res.detail_image_urls:
            discovered_images = list(dict.fromkeys([*discovered_images, *b_res.detail_image_urls]))
        if b_res.video_url:
            result.video_url = b_res.video_url
        if b_res.main_image_urls or b_res.video_url:
            hit_gate = False
            http_status_error = None
            fetch_exception = None
        elif b_res.hit_login_wall:
            hit_gate = True

    if chosen_title:
        result.title = chosen_title[:120]
    elif not result.title:
        result.title = share_title_hint or "未命名带货商品"

    if chosen_price and not result.price:
        result.price = chosen_price

    if detail_text:
        result.raw_detail_text = detail_text
    elif fallback_share_detail:
        result.raw_detail_text = fallback_share_detail

    result.main_image_urls = discovered_images[:4]
    result.detail_image_urls = discovered_images[4:10]

    plat_label = PLATFORM_DISPLAY_NAMES.get(result.platform, result.platform.value)
    if fetch_exception is not None and not result.main_image_urls and not result.video_url:
        result.parse_warning = (
            f"自动抓取链接内容失败（{type(fetch_exception).__name__}），"
            "请检查网络或登录后点击「重新解析链接」，也可直接上传商品主图继续生成。"
        )
    elif http_status_error is not None and not result.main_image_urls and not result.video_url:
        result.parse_warning = (
            f"链接返回状态码 {http_status_error}（{plat_label} 平台限制匿名访问）。"
            f"请先点击「登录{plat_label}」完成一次扫码登录（或手动粘贴 Cookie），再点击「重新解析链接」；"
            "也可以直接上传商品主图继续生成。"
        )
    elif hit_gate or (not result.main_image_urls and not result.video_url):
        result.parse_warning = (
            f"检测到 {plat_label} 平台存在访问/登录限制，未能自动拉取完整商品图或详情。"
            f"请先点击「登录{plat_label}」完成一次扫码登录（或粘贴 Cookie），再点击「重新解析链接」；"
            "也可以直接上传商品主图和详情截图/文案继续生成。"
        )

    return result


def download_remote_images(
    urls: List[str],
    dest_dir: str,
    prefix: str = "img",
    timeout: float = 10.0,
    referer: Optional[str] = None,
    cookie: Optional[str] = None,
) -> List[str]:
    """Download remote image URLs locally into dest_dir and return relative output paths."""
    if not urls:
        return []
    os.makedirs(dest_dir, exist_ok=True)
    saved_paths: List[str] = []

    headers = dict(DEFAULT_HEADERS)
    if referer:
        headers["Referer"] = referer
    if cookie:
        headers["Cookie"] = cookie

    with httpx.Client(headers=headers, follow_redirects=True, timeout=timeout) as client:
        for idx, img_url in enumerate(urls):
            if not img_url or not img_url.startswith(("http://", "https://")):
                continue
            try:
                resp = client.get(img_url)
                if resp.status_code != 200 or not resp.content:
                    continue
                ctype = resp.headers.get("content-type", "").lower()
                if "text/html" in ctype:
                    continue
                if "png" in ctype:
                    ext = ".png"
                elif "webp" in ctype:
                    ext = ".webp"
                else:
                    path_ext = os.path.splitext(urlparse(img_url).path)[1].lower()
                    ext = path_ext if path_ext in (".png", ".jpg", ".jpeg", ".webp") else ".jpg"
                filename = f"{prefix}_{idx}_{uuid.uuid4().hex[:8]}{ext}"
                full_path = os.path.join(dest_dir, filename)
                with open(full_path, "wb") as f:
                    f.write(resp.content)
                saved_paths.append(full_path)
            except Exception as exc:
                logger.debug("Skipping image download %s: %s", img_url, exc)
    return saved_paths
