"""Cloud video generation, TTS voiceover, Pillow Chinese overlay, FFmpeg assembly, and Jianying draft export."""

from __future__ import annotations

import asyncio
import json
import math
import os
import shutil
import subprocess
import time
import uuid
import wave
from typing import Callable, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont

from .env_utils import has_env_key
from .models import EcommerceProject, EcommerceShot
from ...utils import get_logger
from ...utils.system_check import get_ffmpeg_path

logger = get_logger(__name__)

TARGET_WIDTH = 1080
TARGET_HEIGHT = 1920
TARGET_FPS = 30

EDGE_TTS_VOICES = {
    "zh-CN-XiaoxiaoNeural",
    "zh-CN-YunxiNeural",
    "zh-CN-XiaoyiNeural",
    "zh-CN-YunjianNeural",
}


def resolve_ffmpeg_executable() -> Optional[str]:
    """Return a working ffmpeg binary (prefers system PATH, falls back to imageio-ffmpeg static binary)."""
    system_bin = get_ffmpeg_path()
    if system_bin:
        try:
            res = subprocess.run([system_bin, "-version"], capture_output=True, timeout=5)
            if res.returncode == 0:
                return system_bin
        except Exception:
            pass

    try:
        import imageio_ffmpeg

        bundled = imageio_ffmpeg.get_ffmpeg_exe()
        if bundled and os.path.exists(bundled):
            return bundled
    except Exception as exc:
        logger.warning("imageio-ffmpeg lookup failed: %s", exc)
    return None


def _resolve_local_file(path: Optional[str]) -> Optional[str]:
    if not path:
        return None
    if os.path.isfile(path):
        return path
    alt = os.path.join("output", path)
    if os.path.isfile(alt):
        return alt
    return None


def _probe_media_duration(ffmpeg_bin: str, media_path: str, default_sec: float = 4.0) -> float:
    """Read media duration cleanly via wave (for .wav) or ffmpeg -i stderr parsing."""
    if media_path.lower().endswith(".wav"):
        try:
            with wave.open(media_path, "rb") as wf:
                frames = wf.getnframes()
                rate = wf.getframerate()
                if rate > 0:
                    return max(1.0, frames / float(rate))
        except Exception:
            pass

    try:
        proc = subprocess.run(
            [ffmpeg_bin, "-i", media_path],
            capture_output=True,
            text=True,
            timeout=10,
        )
        stderr = proc.stderr or ""
        import re

        m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", stderr)
        if m:
            hrs, mins, secs = int(m.group(1)), int(m.group(2)), float(m.group(3))
            dur = hrs * 3600 + mins * 60 + secs
            if dur > 0.2:
                return dur
    except Exception:
        pass
    return default_sec


def _generate_silent_wav(output_path: str, duration_sec: float) -> Tuple[str, float]:
    """Generate a valid silent PCM WAV file (offline/mock fallback so audio track is always valid)."""
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    sample_rate = 24000
    n_frames = max(sample_rate, int(sample_rate * max(1.5, duration_sec)))
    with wave.open(output_path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(b"\x00\x00" * n_frames)
    return output_path, round(n_frames / float(sample_rate), 2)


def synthesize_shot_audio(
    shot: EcommerceShot,
    output_dir: str,
    voice: str,
    use_mock: bool = False,
) -> Tuple[str, float]:
    """Synthesize narration audio via DashScope TTS -> Edge-TTS -> silent WAV fallback."""
    os.makedirs(output_dir, exist_ok=True)
    text = (shot.narration or "").strip()
    est_duration = max(2.8, min(7.0, round(len(text) / 4.8 + 0.6, 2))) if text else shot.duration_sec

    if use_mock or not text:
        wav_path = os.path.join(output_dir, f"shot_{shot.index:02d}.wav")
        return _generate_silent_wav(wav_path, est_duration)

    # 0) MiniMax Speech t2a_v2 when minimax voice is chosen (or MiniMax key configured without DashScope)
    if has_env_key("MINIMAX_API_KEY") and (
        voice.startswith("minimax:") or (not has_env_key("DASHSCOPE_API_KEY") and voice not in EDGE_TTS_VOICES)
    ):
        try:
            from ...models.minimax import MiniMaxTTSModel

            mp3_path = os.path.join(output_dir, f"shot_{shot.index:02d}.mp3")
            mm_tts = MiniMaxTTSModel({})
            mm_voice = voice if voice.startswith("minimax:") else "minimax:female-shaonv"
            audio_path, dur = mm_tts.synthesize(text=text, output_path=mp3_path, voice_id=mm_voice)
            if os.path.isfile(audio_path) and os.path.getsize(audio_path) > 512:
                ffmpeg_bin = resolve_ffmpeg_executable()
                real_dur = _probe_media_duration(ffmpeg_bin, audio_path, dur or est_duration) if ffmpeg_bin else (dur or est_duration)
                return audio_path, round(real_dur, 2)
        except Exception as exc:
            logger.warning("MiniMax TTS failed for shot %d (%s); trying next TTS provider", shot.index, exc)

    # 1) DashScope CosyVoice / Qwen3-TTS via LumenX's built-in TTSProcessor
    if has_env_key("DASHSCOPE_API_KEY") and voice not in EDGE_TTS_VOICES:
        try:
            from ...audio.tts import TTSProcessor

            mp3_path = os.path.join(output_dir, f"shot_{shot.index:02d}.mp3")
            tts = TTSProcessor(voice=voice)
            audio_path, dur, _ = tts.synthesize(text=text, output_path=mp3_path, voice=voice)
            if os.path.isfile(audio_path) and os.path.getsize(audio_path) > 512:
                ffmpeg_bin = resolve_ffmpeg_executable()
                real_dur = _probe_media_duration(ffmpeg_bin, audio_path, dur or est_duration) if ffmpeg_bin else (dur or est_duration)
                return audio_path, round(real_dur, 2)
        except Exception as exc:
            logger.warning("DashScope TTS failed for shot %d (%s); trying edge-tts", shot.index, exc)

    # 2) Free cloud Edge-TTS fallback
    try:
        import edge_tts

        edge_voice = voice if voice in EDGE_TTS_VOICES else "zh-CN-XiaoxiaoNeural"
        mp3_path = os.path.join(output_dir, f"shot_{shot.index:02d}.mp3")

        async def _run_edge() -> None:
            communicate = edge_tts.Communicate(text, voice=edge_voice)
            await communicate.save(mp3_path)

        asyncio.run(_run_edge())
        if os.path.isfile(mp3_path) and os.path.getsize(mp3_path) > 512:
            ffmpeg_bin = resolve_ffmpeg_executable()
            real_dur = _probe_media_duration(ffmpeg_bin, mp3_path, est_duration) if ffmpeg_bin else est_duration
            return mp3_path, round(real_dur, 2)
    except Exception as exc:
        logger.warning("Edge-TTS failed for shot %d (%s); falling back to silent wav", shot.index, exc)

    wav_path = os.path.join(output_dir, f"shot_{shot.index:02d}.wav")
    return _generate_silent_wav(wav_path, est_duration)


def _can_use_cloud_video_model(model_id: str) -> bool:
    lower = (model_id or "").lower()
    if lower in ("mock", "image_motion", ""):
        return False
    if lower.startswith(("minimax", "hailuo")):
        return has_env_key("MINIMAX_API_KEY")
    if lower.startswith("seedance"):
        return has_env_key("MULEROUTER_API_KEY")
    if lower.startswith("kling"):
        return (has_env_key("KLING_ACCESS_KEY") and has_env_key("KLING_SECRET_KEY")) or has_env_key("DASHSCOPE_API_KEY")
    if lower.startswith("vidu"):
        return has_env_key("VIDU_API_KEY") or has_env_key("DASHSCOPE_API_KEY")
    return has_env_key("DASHSCOPE_API_KEY")


def _generate_cloud_shot_video(
    shot: EcommerceShot,
    output_path: str,
    video_model: str,
    aspect_ratio: str,
) -> str:
    """Delegate shot generation to LumenX's cloud video adapters (keyframe I2V + product three-view R2V)."""
    model_lower = video_model.lower()
    duration = int(max(4, min(10, round(shot.duration_sec))))
    refs: List[str] = []

    # Prefer the approved 9:16 keyframe image as the first frame if generated
    if shot.keyframe_image_path:
        kf_loc = _resolve_local_file(shot.keyframe_image_path)
        if kf_loc:
            refs.append(kf_loc)

    for p in shot.ref_image_paths:
        if p.startswith(("http://", "https://")):
            if p not in refs:
                refs.append(p)
        else:
            loc = _resolve_local_file(p)
            if loc and loc not in refs:
                refs.append(loc)

    first_img_path = refs[0] if refs and not refs[0].startswith(("http://", "https://")) else None
    first_img_url = refs[0] if refs and refs[0].startswith(("http://", "https://")) else None

    if model_lower.startswith(("minimax", "hailuo")):
        from ...models.minimax import MiniMaxVideoModel

        adapter = MiniMaxVideoModel({})
        adapter.generate(
            prompt=shot.visual_prompt,
            output_path=output_path,
            img_path=first_img_path,
            img_url=first_img_url,
            model=video_model,
            duration=duration,
            resolution="768P",
        )
        return output_path

    if model_lower.startswith("seedance"):
        from ...models.mulerouter import MuleRouterVideoModel

        adapter = MuleRouterVideoModel({})
        kwargs = {
            "duration": duration,
            "resolution": "1080p",
            "aspect_ratio": aspect_ratio,
            "watermark": False,
        }
        if len(refs) >= 1:
            kwargs["generation_mode"] = "r2v"
            kwargs["ref_image_urls"] = refs
        adapter.generate(
            prompt=shot.visual_prompt,
            output_path=output_path,
            img_path=first_img_path,
            img_url=first_img_url,
            **kwargs,
        )
        return output_path

    if model_lower.startswith("kling") and os.getenv("KLING_ACCESS_KEY"):
        from ...models.kling import KlingModel

        adapter = KlingModel({})
        adapter.generate(
            prompt=shot.visual_prompt,
            output_path=output_path,
            img_path=first_img_path,
            img_url=first_img_url,
            duration=5 if duration <= 5 else 10,
            model=video_model,
            aspect_ratio=aspect_ratio,
        )
        return output_path

    if model_lower.startswith("vidu") and os.getenv("VIDU_API_KEY"):
        from ...models.vidu import ViduModel

        adapter = ViduModel({})
        adapter.generate(
            prompt=shot.visual_prompt,
            output_path=output_path,
            img_path=first_img_path,
            img_url=first_img_url,
            duration=duration,
            model=video_model,
            aspect_ratio=aspect_ratio,
        )
        return output_path

    from ...models.wanx import WanxModel

    adapter = WanxModel({})
    kwargs = {
        "model": video_model,
        "duration": duration,
        "resolution": "720P",
        "prompt_extend": True,
        "watermark": False,
        "ratio": aspect_ratio,
    }
    if len(refs) > 1:
        kwargs["ref_image_urls"] = refs
    adapter.generate(
        prompt=shot.visual_prompt,
        output_path=output_path,
        img_path=first_img_path,
        img_url=first_img_url,
        **kwargs,
    )
    return output_path


def _load_cjk_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/STHeiti Medium.ttc",
        "/System/Library/Fonts/Hiragino Sans GB.ttc",
        "/Library/Fonts/Arial Unicode.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def _wrap_cjk_lines(text: str, max_chars: int = 16) -> List[str]:
    clean = (text or "").strip()
    if not clean:
        return []
    lines: List[str] = []
    buf = ""
    for ch in clean:
        buf += ch
        if len(buf) >= max_chars or ch in "。！？；":
            lines.append(buf.strip())
            buf = ""
    if buf.strip():
        lines.append(buf.strip())
    return lines[:3]


def _render_overlay_png(shot: EcommerceShot, output_path: str, width: int = TARGET_WIDTH, height: int = TARGET_HEIGHT) -> str:
    """Render crisp Chinese headline badge + lower-third subtitle onto a transparent RGBA PNG."""
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    badge_font = _load_cjk_font(28)
    head_font = _load_cjk_font(54)
    sub_font = _load_cjk_font(34)
    cap_font = _load_cjk_font(42)

    # Top selling-point header card
    if shot.overlay_headline or shot.stage_label:
        card_top = 135
        draw.rounded_rectangle(
            [64, card_top, width - 64, card_top + 215],
            radius=28,
            fill=(15, 23, 42, 185),
            outline=(255, 255, 255, 70),
            width=2,
        )
        # Stage pill
        pill_text = f" {shot.stage_label} "
        draw.rounded_rectangle([92, card_top + 22, 340, card_top + 68], radius=16, fill=(249, 115, 22, 235))
        draw.text((108, card_top + 28), pill_text, fill=(255, 255, 255, 255), font=badge_font)

        headline = (shot.overlay_headline or shot.title)[:16]
        draw.text((92, card_top + 82), headline, fill=(255, 255, 255, 255), font=head_font)

        if shot.overlay_subtext:
            draw.text((92, card_top + 154), shot.overlay_subtext[:22], fill=(253, 224, 71, 255), font=sub_font)

    # Lower-third narration subtitle card
    cap_lines = _wrap_cjk_lines(shot.narration, max_chars=17)
    if cap_lines:
        line_h = 56
        box_h = 44 + len(cap_lines) * line_h
        box_top = height - 290 - box_h
        draw.rounded_rectangle(
            [56, box_top, width - 56, box_top + box_h],
            radius=24,
            fill=(10, 14, 24, 195),
            outline=(255, 255, 255, 45),
            width=2,
        )
        y = box_top + 22
        for line in cap_lines:
            bbox = draw.textbbox((0, 0), line, font=cap_font)
            tw = bbox[2] - bbox[0]
            tx = (width - tw) // 2
            # Subtle text shadow
            draw.text((tx + 2, y + 2), line, fill=(0, 0, 0, 220), font=cap_font)
            draw.text((tx, y), line, fill=(255, 255, 255, 255), font=cap_font)
            y += line_h

    overlay.save(output_path, format="PNG")
    return output_path


def _prepare_portrait_still(image_path: Optional[str], fallback_title: str, out_path: str) -> str:
    """Create a sleek 1080x1920 vertical studio frame from a product/three-view image."""
    canvas = Image.new("RGB", (TARGET_WIDTH, TARGET_HEIGHT), (24, 28, 38))
    draw = ImageDraw.Draw(canvas)

    # Soft studio card background in center
    draw.rounded_rectangle([54, 380, TARGET_WIDTH - 54, 1420], radius=36, fill=(248, 250, 252))

    resolved = _resolve_local_file(image_path)
    if resolved:
        try:
            img = Image.open(resolved).convert("RGBA")
            img.thumbnail((TARGET_WIDTH - 148, 960), Image.Resampling.LANCZOS)
            px = (TARGET_WIDTH - img.width) // 2
            py = 380 + (1040 - img.height) // 2
            canvas.paste(img, (px, py), img)
        except Exception as exc:
            logger.warning("Failed to paste still image %s: %s", resolved, exc)
    else:
        font = _load_cjk_font(44)
        draw.text((140, 860), fallback_title[:20], fill=(30, 41, 59), font=font)

    canvas.save(out_path, format="PNG")
    return out_path


def _render_motion_clip_from_image(
    ffmpeg_bin: str,
    image_path: str,
    audio_path: str,
    overlay_path: str,
    output_path: str,
    duration_sec: float,
    shot_index: int,
) -> str:
    """Turn a 1080x1920 product image + overlay + audio into a smooth Ken Burns MP4 clip."""
    frames = max(TARGET_FPS, int(math.ceil(duration_sec * TARGET_FPS)))
    # Alternate subtle zoom-in and gentle zoom-out across shots
    if shot_index % 2 == 1:
        zoom_expr = "min(zoom+0.0008,1.12)"
    else:
        zoom_expr = "if(lte(on,1),1.10,max(zoom-0.0007,1.0))"

    filter_complex = (
        f"[0:v]scale={TARGET_WIDTH}:{TARGET_HEIGHT},"
        f"zoompan=z='{zoom_expr}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
        f"d={frames}:s={TARGET_WIDTH}x{TARGET_HEIGHT}:fps={TARGET_FPS},format=rgba[bg];"
        f"[bg][1:v]overlay=0:0:format=auto,format=yuv420p[vout]"
    )
    cmd = [
        ffmpeg_bin,
        "-y",
        "-loop", "1",
        "-i", image_path,
        "-loop", "1",
        "-i", overlay_path,
        "-i", audio_path,
        "-filter_complex", filter_complex,
        "-map", "[vout]",
        "-map", "2:a",
        "-t", f"{duration_sec:.2f}",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-pix_fmt", "yuv420p",
        "-r", str(TARGET_FPS),
        "-c:a", "aac",
        "-ar", "44100",
        "-ac", "2",
        "-b:a", "128k",
        "-shortest",
        output_path,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if res.returncode != 0:
        raise RuntimeError(f"FFmpeg image-motion render failed: {res.stderr[-600:]}")
    return output_path


def _normalize_cloud_clip_with_overlay(
    ffmpeg_bin: str,
    raw_video_path: str,
    audio_path: str,
    overlay_path: str,
    output_path: str,
    duration_sec: float,
) -> str:
    """Scale/crop cloud video to 1080x1920, composite Chinese overlay, and sync narration audio."""
    filter_complex = (
        f"[0:v]scale={TARGET_WIDTH}:{TARGET_HEIGHT}:force_original_aspect_ratio=increase,"
        f"crop={TARGET_WIDTH}:{TARGET_HEIGHT},fps={TARGET_FPS},format=rgba[bg];"
        f"[bg][1:v]overlay=0:0:format=auto,format=yuv420p[vout]"
    )
    cmd = [
        ffmpeg_bin,
        "-y",
        "-stream_loop", "-1",
        "-i", raw_video_path,
        "-loop", "1",
        "-i", overlay_path,
        "-i", audio_path,
        "-filter_complex", filter_complex,
        "-map", "[vout]",
        "-map", "2:a",
        "-t", f"{duration_sec:.2f}",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-pix_fmt", "yuv420p",
        "-r", str(TARGET_FPS),
        "-c:a", "aac",
        "-ar", "44100",
        "-ac", "2",
        "-b:a", "128k",
        output_path,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if res.returncode != 0:
        raise RuntimeError(f"FFmpeg cloud clip normalization failed: {res.stderr[-600:]}")
    return output_path


def _export_jianying_draft(
    project: EcommerceProject,
    shot_clips: List[Tuple[EcommerceShot, str, str, float]],
    draft_dir: str,
) -> str:
    """Export a Jianying / CapCut-compatible multi-track draft directory (video + audio + text tracks)."""
    os.makedirs(draft_dir, exist_ok=True)
    media_dir = os.path.join(draft_dir, "media")
    os.makedirs(media_dir, exist_ok=True)

    video_materials = []
    audio_materials = []
    text_materials = []
    video_segments = []
    audio_segments = []
    text_segments = []

    cursor_us = 0
    for shot, clip_path, audio_path, dur_sec in shot_clips:
        dur_us = int(round(dur_sec * 1_000_000))
        v_id = uuid.uuid4().hex.upper()
        a_id = uuid.uuid4().hex.upper()
        t_id = uuid.uuid4().hex.upper()

        copied_clip = os.path.join(media_dir, os.path.basename(clip_path))
        copied_audio = os.path.join(media_dir, os.path.basename(audio_path))
        if os.path.isfile(clip_path):
            shutil.copy2(clip_path, copied_clip)
        if os.path.isfile(audio_path):
            shutil.copy2(audio_path, copied_audio)

        video_materials.append({
            "id": v_id,
            "type": "video",
            "path": os.path.abspath(copied_clip),
            "width": TARGET_WIDTH,
            "height": TARGET_HEIGHT,
            "duration": dur_us,
            "material_name": f"shot_{shot.index:02d}_{shot.title}",
        })
        audio_materials.append({
            "id": a_id,
            "type": "extract_music",
            "path": os.path.abspath(copied_audio),
            "duration": dur_us,
            "name": f"tts_{shot.index:02d}",
        })
        text_materials.append({
            "id": t_id,
            "type": "subtitle",
            "content": json.dumps({"text": shot.narration}, ensure_ascii=False),
        })

        timerange = {"start": cursor_us, "duration": dur_us}
        video_segments.append({
            "id": uuid.uuid4().hex.upper(),
            "material_id": v_id,
            "source_timerange": {"start": 0, "duration": dur_us},
            "target_timerange": timerange,
        })
        audio_segments.append({
            "id": uuid.uuid4().hex.upper(),
            "material_id": a_id,
            "source_timerange": {"start": 0, "duration": dur_us},
            "target_timerange": timerange,
        })
        text_segments.append({
            "id": uuid.uuid4().hex.upper(),
            "material_id": t_id,
            "target_timerange": timerange,
        })
        cursor_us += dur_us

    draft_content = {
        "id": uuid.uuid4().hex.upper(),
        "canvas_config": {"width": TARGET_WIDTH, "height": TARGET_HEIGHT, "ratio": project.aspect_ratio},
        "duration": cursor_us,
        "fps": float(TARGET_FPS),
        "materials": {
            "videos": video_materials,
            "audios": audio_materials,
            "texts": text_materials,
        },
        "tracks": [
            {"id": uuid.uuid4().hex.upper(), "type": "video", "segments": video_segments},
            {"id": uuid.uuid4().hex.upper(), "type": "audio", "segments": audio_segments},
            {"id": uuid.uuid4().hex.upper(), "type": "text", "segments": text_segments},
        ],
    }

    now_us = int(time.time() * 1_000_000)
    draft_meta = {
        "draft_id": draft_content["id"],
        "draft_name": f"带货视频_{project.title[:24]}",
        "tm_draft_create": now_us,
        "tm_draft_modified": now_us,
        "tm_duration": cursor_us,
        "draft_root_path": os.path.abspath(draft_dir),
    }

    with open(os.path.join(draft_dir, "draft_content.json"), "w", encoding="utf-8") as f:
        json.dump(draft_content, f, ensure_ascii=False, indent=2)
    with open(os.path.join(draft_dir, "draft_meta_info.json"), "w", encoding="utf-8") as f:
        json.dump(draft_meta, f, ensure_ascii=False, indent=2)

    return draft_dir


def compose_ecommerce_video(
    project: EcommerceProject,
    video_model: Optional[str] = None,
    tts_voice: Optional[str] = None,
    aspect_ratio: Optional[str] = None,
    export_jianying_draft: bool = True,
    use_mock: bool = False,
    progress_callback: Optional[Callable[[str, int, str], None]] = None,
) -> Tuple[str, Optional[str]]:
    """Run full shot audio -> shot video -> FFmpeg concat -> optional Jianying draft export."""
    ffmpeg_bin = resolve_ffmpeg_executable()
    if not ffmpeg_bin:
        raise RuntimeError("未找到可用的 FFmpeg 可执行文件，请检查运行环境。")

    if not project.shots:
        raise ValueError("当前项目尚无分镜脚本，请先生成带货脚本。")

    chosen_video_model = video_model or project.video_model or "wan2.7-video"
    chosen_voice = tts_voice or project.tts_voice or "longanhuan"
    chosen_ratio = aspect_ratio or project.aspect_ratio or "9:16"
    effective_mock = bool(use_mock or project.use_mock)
    cloud_video_ready = (not effective_mock) and _can_use_cloud_video_model(chosen_video_model)

    work_dir = os.path.join("output", "ecommerce", project.id, "render")
    audio_dir = os.path.join(work_dir, "audio")
    clips_dir = os.path.join(work_dir, "clips")
    overlays_dir = os.path.join(work_dir, "overlays")
    stills_dir = os.path.join(work_dir, "stills")
    for d in (work_dir, audio_dir, clips_dir, overlays_dir, stills_dir):
        os.makedirs(d, exist_ok=True)

    def _report(status: str, pct: int, msg: str) -> None:
        if progress_callback:
            progress_callback(status, pct, msg)

    total_shots = len(project.shots)
    char_map = {
        c.id: c for c in (project.story_blueprint.characters if project.story_blueprint else [])
    }

    # 1. Generate narration/dialogue audio for all shots (per-character multi-voice support!)
    _report("generating_audio", 10, f"正在按脚本生成 {total_shots} 个分镜的多角色配音...")
    for idx, shot in enumerate(project.shots):
        shot.status = "generating"
        shot_voice = chosen_voice
        if shot.speaker_id and shot.speaker_id in char_map and char_map[shot.speaker_id].voice_id:
            shot_voice = char_map[shot.speaker_id].voice_id
        is_silent_shot = shot.dialogue_type == "silent" or not (shot.narration or "").strip()
        audio_path, audio_dur = synthesize_shot_audio(
            shot=shot,
            output_dir=audio_dir,
            voice=shot_voice,
            use_mock=effective_mock or is_silent_shot,
        )
        shot.audio_path = audio_path
        shot.duration_sec = max(2.5, round(audio_dur + 0.3, 2))
        pct = 10 + int(((idx + 1) / total_shots) * 20)
        _report("generating_audio", pct, f"已完成第 {idx + 1}/{total_shots} 镜配音")

    # 2. Generate / normalize each shot video clip
    _report("generating_videos", 35, "正在按脚本与分镜首帧生成带货视频片段...")
    shot_clips: List[Tuple[EcommerceShot, str, str, float]] = []

    for idx, shot in enumerate(project.shots):
        overlay_path = _render_overlay_png(shot, os.path.join(overlays_dir, f"overlay_{shot.index:02d}.png"))
        normalized_clip = os.path.join(clips_dir, f"shot_{shot.index:02d}.mp4")

        used_cloud = False
        if cloud_video_ready:
            try:
                raw_cloud_path = os.path.join(clips_dir, f"raw_cloud_{shot.index:02d}.mp4")
                _generate_cloud_shot_video(
                    shot=shot,
                    output_path=raw_cloud_path,
                    video_model=chosen_video_model,
                    aspect_ratio=chosen_ratio,
                )
                _normalize_cloud_clip_with_overlay(
                    ffmpeg_bin=ffmpeg_bin,
                    raw_video_path=raw_cloud_path,
                    audio_path=shot.audio_path or "",
                    overlay_path=overlay_path,
                    output_path=normalized_clip,
                    duration_sec=shot.duration_sec,
                )
                used_cloud = True
            except Exception as exc:
                logger.warning("Cloud video generation failed for shot %d (%s); falling back to motion render", shot.index, exc)

        if not used_cloud:
            # Prefer generated 9:16 keyframe image if available, else bound three-view / product image
            ref_img = (
                shot.keyframe_image_path
                or (shot.ref_image_paths[0] if shot.ref_image_paths else None)
                or (project.main_images[0] if project.main_images else None)
            )
            still_path = _prepare_portrait_still(
                image_path=ref_img,
                fallback_title=project.title,
                out_path=os.path.join(stills_dir, f"still_{shot.index:02d}.png"),
            )
            _render_motion_clip_from_image(
                ffmpeg_bin=ffmpeg_bin,
                image_path=still_path,
                audio_path=shot.audio_path or "",
                overlay_path=overlay_path,
                output_path=normalized_clip,
                duration_sec=shot.duration_sec,
                shot_index=shot.index,
            )

        shot.video_path = normalized_clip
        shot.status = "completed"
        shot.error = None
        shot_clips.append((shot, normalized_clip, shot.audio_path or "", shot.duration_sec))
        pct = 35 + int(((idx + 1) / total_shots) * 45)
        _report("generating_videos", pct, f"已完成第 {idx + 1}/{total_shots} 镜视频渲染")

    # 3. Concatenate all normalized shots via FFmpeg concat demuxer
    _report("composing", 85, "正在通过 FFmpeg 拼接成片...")
    concat_list_path = os.path.join(work_dir, "concat_list.txt")
    with open(concat_list_path, "w", encoding="utf-8") as f:
        for _, clip_path, _, _ in shot_clips:
            abs_clip = os.path.abspath(clip_path).replace("'", "'\\''")
            f.write(f"file '{abs_clip}'\n")

    final_video_path = os.path.join("output", "ecommerce", project.id, f"final_{int(time.time())}.mp4")
    concat_cmd = [
        ffmpeg_bin,
        "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", concat_list_path,
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-pix_fmt", "yuv420p",
        "-c:a", "aac",
        "-b:a", "128k",
        "-movflags", "+faststart",
        final_video_path,
    ]
    res = subprocess.run(concat_cmd, capture_output=True, text=True, timeout=180)
    if res.returncode != 0:
        raise RuntimeError(f"FFmpeg 最终合成失败: {res.stderr[-600:]}")

    draft_path: Optional[str] = None
    if export_jianying_draft:
        _report("composing", 94, "正在导出剪映工程草稿...")
        draft_dir = os.path.join("output", "ecommerce", project.id, "jianying_draft")
        draft_path = _export_jianying_draft(project, shot_clips, draft_dir)

    _report("completed", 100, "带货视频成片已生成")
    return final_video_path, draft_path
