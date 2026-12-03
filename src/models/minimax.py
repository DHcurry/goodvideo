"""MiniMax multimodal adapters (Image-01, Hailuo Video, Speech t2a_v2).

Environment variables:
  MINIMAX_API_KEY   - Required API key (Bearer token)
  MINIMAX_BASE_URL  - Optional base URL, defaults to https://api.minimaxi.com
                      (use https://api.minimax.io for international accounts)
  MINIMAX_LLM_MODEL - Optional LLM model override (default: MiniMax-M2.5 / MiniMax-Text-01)
"""

from __future__ import annotations

import base64
import mimetypes
import os
import time
from typing import Any, Dict, List, Optional, Tuple

import requests

from .base import VideoGenModel
from .image import ImageGenModel
from ..utils import get_logger
from ..utils.endpoints import get_provider_base_url

logger = get_logger(__name__)

DEFAULT_MINIMAX_BASE_URL = "https://api.minimaxi.com"


def get_minimax_base_url() -> str:
    return get_provider_base_url("MINIMAX", DEFAULT_MINIMAX_BASE_URL)


def _normalize_video_model_id(model: Optional[str]) -> str:
    """Normalize catalog/legacy model IDs (e.g. minimax-hailuo-2.3-i2v) to MiniMax API model names."""
    raw = (model or "").strip()
    if not raw:
        return "MiniMax-Hailuo-2.3"
    lower = raw.lower()
    if "hailuo-02" in lower:
        return "MiniMax-Hailuo-02"
    if "hailuo-2.3" in lower or "hailuo" in lower:
        return "MiniMax-Hailuo-2.3"
    return raw


def get_minimax_api_key(config: Optional[Dict[str, Any]] = None) -> str:
    key = (config or {}).get("api_key") or os.getenv("MINIMAX_API_KEY", "")
    key = (key or "").strip()
    if not key:
        raise RuntimeError("MINIMAX_API_KEY 未配置，请在 .env 或页面设置中填入 MiniMax API Key。")
    return key


def _image_to_data_url(path_or_url: str) -> str:
    """Convert a local image file to a base64 data URL; pass HTTP(S) URLs through as-is."""
    if path_or_url.startswith(("http://", "https://", "data:")):
        return path_or_url
    mime, _ = mimetypes.guess_type(path_or_url)
    mime = mime or "image/png"
    with open(path_or_url, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("ascii")
    return f"data:{mime};base64,{b64}"


def _size_to_aspect_ratio(size: Optional[str]) -> str:
    """Map pixel size strings like '1664*928', '768*1344', '1024x1024' to MiniMax aspect_ratio."""
    if not size:
        return "1:1"
    s = size.strip().lower()
    if ":" in s:
        return s
    sep = "*" if "*" in s else ("x" if "x" in s else None)
    if not sep:
        return "1:1"
    try:
        w, h = [int(p) for p in s.split(sep)[:2]]
        if w <= 0 or h <= 0:
            return "1:1"
        ratio = w / float(h)
        if ratio >= 1.55:
            return "16:9"
        if ratio >= 1.2:
            return "4:3"
        if ratio <= 0.65:
            return "9:16"
        if ratio <= 0.85:
            return "3:4"
        return "1:1"
    except Exception:
        return "1:1"


def _check_minimax_resp(data: Dict[str, Any], action: str) -> None:
    base_resp = data.get("base_resp")
    if isinstance(base_resp, dict):
        code = base_resp.get("status_code", 0)
        if code not in (0, None):
            msg = base_resp.get("status_msg") or str(base_resp)
            raise RuntimeError(f"MiniMax {action} 调用失败 (code={code}): {msg}")


class MiniMaxImageModel(ImageGenModel):
    """MiniMax Image Generation adapter (`POST /v1/image_generation`, model `image-01`)."""

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__(config or {})

    def generate(
        self,
        prompt: str,
        output_path: str,
        model_name: str = "image-01",
        aspect_ratio: Optional[str] = None,
        size: Optional[str] = None,
        ref_image_paths: Optional[List[str]] = None,
        **_: Any,
    ) -> str:
        api_key = get_minimax_api_key(self.config)
        base_url = get_minimax_base_url()
        url = f"{base_url}/v1/image_generation"

        ratio = aspect_ratio or _size_to_aspect_ratio(size)
        payload: Dict[str, Any] = {
            "model": model_name or "image-01",
            "prompt": prompt,
            "aspect_ratio": ratio,
            "response_format": "base64",
            "n": 1,
            "prompt_optimizer": True,
        }

        # Pass first reference image via subject_reference if provided
        if ref_image_paths:
            first_ref = ref_image_paths[0]
            try:
                payload["subject_reference"] = [
                    {
                        "type": "character",
                        "image_file": _image_to_data_url(first_ref),
                    }
                ]
            except Exception as exc:
                logger.warning("MiniMax image subject_reference skipped (%s)", exc)

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        logger.info("MiniMax image_generation request: model=%s ratio=%s", payload["model"], ratio)
        resp = requests.post(url, headers=headers, json=payload, timeout=120)
        if resp.status_code >= 400:
            raise RuntimeError(f"MiniMax image_generation HTTP {resp.status_code}: {resp.text[:400]}")

        data = resp.json()
        _check_minimax_resp(data, "image_generation")

        os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
        body = data.get("data") or {}
        b64_list = body.get("image_base64") or []
        url_list = body.get("image_urls") or []

        if b64_list:
            img_bytes = base64.b64decode(b64_list[0])
            with open(output_path, "wb") as f:
                f.write(img_bytes)
            return output_path

        if url_list:
            dl = requests.get(url_list[0], timeout=90)
            dl.raise_for_status()
            with open(output_path, "wb") as f:
                f.write(dl.content)
            return output_path

        raise RuntimeError(f"MiniMax image_generation 未返回图片数据: {str(data)[:300]}")


class MiniMaxVideoModel(VideoGenModel):
    """MiniMax Hailuo Video Generation adapter (`POST /v1/video_generation` + poll + `files/retrieve`)."""

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        super().__init__(config or {})

    def generate(
        self,
        prompt: str,
        output_path: str,
        img_path: Optional[str] = None,
        img_url: Optional[str] = None,
        model: str = "MiniMax-Hailuo-2.3",
        duration: int = 6,
        resolution: str = "768P",
        poll_interval: float = 5.0,
        max_wait_sec: int = 420,
        **_: Any,
    ) -> Tuple[str, float]:
        api_key = get_minimax_api_key(self.config)
        base_url = get_minimax_base_url()
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        start_ts = time.time()

        # Hailuo-2.3 / Hailuo-02 support 6s (768P/1080P) and 10s (768P)
        safe_duration = 10 if duration and int(duration) >= 8 else 6
        safe_res = "768P" if safe_duration == 10 else ((resolution or "768P").upper())
        if safe_res not in ("768P", "1080P"):
            safe_res = "768P"

        api_model = _normalize_video_model_id(model)
        payload: Dict[str, Any] = {
            "model": api_model,
            "prompt": prompt,
            "duration": safe_duration,
            "resolution": safe_res,
            "prompt_optimizer": True,
        }

        ref_src = img_path or img_url
        if ref_src:
            payload["first_frame_image"] = _image_to_data_url(ref_src)

        submit_url = f"{base_url}/v1/video_generation"
        logger.info("MiniMax video_generation submit: model=%s duration=%ss res=%s", payload["model"], safe_duration, safe_res)
        resp = requests.post(submit_url, headers=headers, json=payload, timeout=90)
        if resp.status_code >= 400:
            raise RuntimeError(f"MiniMax video_generation HTTP {resp.status_code}: {resp.text[:400]}")

        submit_data = resp.json()
        _check_minimax_resp(submit_data, "video_generation")
        task_id = submit_data.get("task_id")
        if not task_id:
            raise RuntimeError(f"MiniMax video_generation 未返回 task_id: {str(submit_data)[:300]}")

        # Poll task status
        query_url = f"{base_url}/v1/query/video_generation"
        deadline = time.time() + max_wait_sec
        file_id: Optional[str] = None
        direct_url: Optional[str] = None

        while time.time() < deadline:
            time.sleep(poll_interval)
            q_resp = requests.get(query_url, headers=headers, params={"task_id": task_id}, timeout=45)
            if q_resp.status_code >= 400:
                raise RuntimeError(f"MiniMax query/video_generation HTTP {q_resp.status_code}: {q_resp.text[:300]}")
            q_data = q_resp.json()
            _check_minimax_resp(q_data, "query/video_generation")
            status = (q_data.get("status") or "").strip()
            logger.info("MiniMax video task %s status=%s", task_id, status)

            if status.lower() in ("success", "succeeded", "completed"):
                file_id = q_data.get("file_id")
                direct_url = q_data.get("video_url") or q_data.get("download_url")
                break
            if status.lower() in ("fail", "failed", "error"):
                raise RuntimeError(f"MiniMax 视频生成失败 (task_id={task_id}): {q_data}")

        if not file_id and not direct_url:
            raise RuntimeError(f"MiniMax 视频生成超时 ({max_wait_sec}s, task_id={task_id})")

        download_url = direct_url
        if not download_url and file_id:
            ret_url = f"{base_url}/v1/files/retrieve"
            r_resp = requests.get(ret_url, headers=headers, params={"file_id": file_id}, timeout=45)
            if r_resp.status_code >= 400:
                raise RuntimeError(f"MiniMax files/retrieve HTTP {r_resp.status_code}: {r_resp.text[:300]}")
            r_data = r_resp.json()
            _check_minimax_resp(r_data, "files/retrieve")
            download_url = (r_data.get("file") or {}).get("download_url") or r_data.get("download_url")

        if not download_url:
            raise RuntimeError(f"MiniMax files/retrieve 未返回 download_url (file_id={file_id})")

        elapsed = round(time.time() - start_ts, 2)
        os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
        dl = requests.get(download_url, timeout=180)
        dl.raise_for_status()
        with open(output_path, "wb") as f:
            f.write(dl.content)
        return output_path, elapsed


class MiniMaxTTSModel:
    """MiniMax Text-to-Audio adapter (`POST /v1/t2a_v2`, model `speech-2.8-hd`)."""

    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or {}

    def synthesize(
        self,
        text: str,
        output_path: str,
        voice_id: str = "female-shaonv",
        model: str = "speech-2.8-hd",
        speed: float = 1.0,
    ) -> Tuple[str, Optional[float]]:
        api_key = get_minimax_api_key(self.config)
        base_url = get_minimax_base_url()
        url = f"{base_url}/v1/t2a_v2"

        clean_voice = voice_id[len("minimax:"):] if voice_id.startswith("minimax:") else voice_id
        payload: Dict[str, Any] = {
            "model": model or "speech-2.8-hd",
            "text": text,
            "stream": False,
            "voice_setting": {
                "voice_id": clean_voice or "female-shaonv",
                "speed": speed,
                "vol": 1.0,
                "pitch": 0,
            },
            "audio_setting": {
                "sample_rate": 32000,
                "bitrate": 128000,
                "format": "mp3",
                "channel": 1,
            },
            "output_format": "hex",
        }
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        resp = requests.post(url, headers=headers, json=payload, timeout=90)
        if resp.status_code >= 400:
            raise RuntimeError(f"MiniMax t2a_v2 HTTP {resp.status_code}: {resp.text[:400]}")

        data = resp.json()
        _check_minimax_resp(data, "t2a_v2")
        audio_hex = (data.get("data") or {}).get("audio")
        if not audio_hex:
            raise RuntimeError(f"MiniMax t2a_v2 未返回音频数据: {str(data)[:300]}")

        os.makedirs(os.path.dirname(output_path) or ".", exist_ok=True)
        with open(output_path, "wb") as f:
            f.write(bytes.fromhex(audio_hex))

        extra = data.get("extra_info") or {}
        dur_ms = extra.get("audio_length")
        dur_sec = round(float(dur_ms) / 1000.0, 2) if dur_ms else None
        return output_path, dur_sec
