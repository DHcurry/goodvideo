"""Product Three-View (正视图 / 侧视图 / 背视图 / 三视图合图) reference generator.

Delegates real cloud image-to-image generation to LumenX's existing cloud adapters
(``WanxImageModel`` for DashScope wan2.7-image / qwen-image-2.0, and
``MuleRouterImageModel`` for gpt-image-2), and includes a clean Pillow studio
fallback for offline/mock testing.
"""

from __future__ import annotations

import os
from typing import Dict, List, Literal, Optional, Sequence

from PIL import Image, ImageDraw, ImageFont, ImageOps

from .env_utils import has_env_key
from .models import EcommerceProject, ThreeViewAsset
from ...utils import get_logger

logger = get_logger(__name__)

ViewType = Literal["sheet", "front", "side", "back"]

VIEW_SPECS: Dict[str, Dict[str, str]] = {
    "sheet": {
        "label": "商品三视图合图（正 / 侧 / 背）",
        "size": "1664*928",
        "gpt_size": "1536x1024",
        "prompt": (
            "专业电商产品三视图设计参考图（Product 3-View Orthographic Turnaround Sheet），"
            "画面水平并排展示同一件商品的三个标准正交视角：左侧为正面正视图、中间为90度侧面视图、右侧为背面视图。"
            "严格保持与参考商品图完全一致的外形比例、配色、材质纹理、按键结构与品牌标识，不得变形或更改细节。"
            "纯白无瑕商业影棚背景，均匀柔和无影棚拍布光，8K商业静物摄影质感，无多余文字、水印或装饰物。"
        ),
    },
    "front": {
        "label": "正视图（主视觉锁定）",
        "size": "1280*1280",
        "gpt_size": "1024x1024",
        "prompt": (
            "专业电商商品正面正视图（Front Orthographic Studio Shot），居中完整构图，"
            "严格保持与参考商品图完全一致的外观轮廓、颜色、材质细节和Logo文字，不产生任何形变。"
            "纯净浅灰白影棚无缝背景，柔和商业柔光箱打光，微弱自然底部接触阴影，超清商业产品摄影。"
        ),
    },
    "side": {
        "label": "侧视图（厚度与轮廓）",
        "size": "1280*1280",
        "gpt_size": "1024x1024",
        "prompt": (
            "专业电商商品90度侧面正视图（Side Profile Studio Shot），居中完整展示商品侧面线条、厚度、接口与人体工学结构，"
            "严格保持与参考商品图完全一致的配色、材质、比例与工艺细节。"
            "纯净浅灰白影棚无缝背景，商业影棚柔和布光，自然微弱底影，超清静物产品摄影。"
        ),
    },
    "back": {
        "label": "背视图（背面结构与细节）",
        "size": "1280*1280",
        "gpt_size": "1024x1024",
        "prompt": (
            "专业电商商品背面视图（Back Orthographic Studio Shot），居中完整展示商品背面结构、纹理、铭牌或接口细节，"
            "严格保持与参考商品图完全一致的设计语言、颜色与材质质感。"
            "纯净浅灰白影棚无缝背景，柔和均匀商业棚拍光线，自然底部接触阴影，超清商业产品摄影。"
        ),
    },
}

DEFAULT_NEGATIVE_PROMPT = (
    "变形, 扭曲, 错位, 模糊, 杂乱背景, 水印, 乱码文字, 多余物体, 手指, 人物遮挡, 低分辨率, 过曝"
)


def _find_chinese_font(size: int = 28) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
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


def _resolve_local_file(path: str) -> Optional[str]:
    if not path:
        return None
    if os.path.isfile(path):
        return path
    alt = os.path.join("output", path)
    if os.path.isfile(alt):
        return alt
    return None


def _render_mock_three_view(
    project: EcommerceProject,
    view_type: ViewType,
    output_path: str,
    ref_images: List[str],
) -> None:
    """Create a clean studio-framed reference PNG for offline/mock testing."""
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    is_sheet = view_type == "sheet"
    width, height = (1500, 900) if is_sheet else (1080, 1080)

    canvas = Image.new("RGB", (width, height), (246, 247, 250))
    draw = ImageDraw.Draw(canvas)

    # Subtle studio grid border
    draw.rectangle([24, 24, width - 24, height - 24], outline=(222, 226, 234), width=3)

    source_img: Optional[Image.Image] = None
    for ref in ref_images:
        resolved = _resolve_local_file(ref)
        if resolved:
            try:
                source_img = Image.open(resolved).convert("RGBA")
                break
            except Exception:
                continue

    title_font = _find_chinese_font(34)
    label_font = _find_chinese_font(26)
    small_font = _find_chinese_font(22)

    def _draw_panel(box: tuple[int, int, int, int], tag: str, transform: str) -> None:
        x0, y0, x1, y1 = box
        draw.rounded_rectangle([x0, y0, x1, y1], radius=22, fill=(255, 255, 255), outline=(212, 218, 228), width=2)
        inner_w = (x1 - x0) - 64
        inner_h = (y1 - y0) - 120
        if source_img is not None:
            img_copy = source_img.copy()
            if transform == "side":
                # Simulate side profile framing with crisp perspective crop/scale
                w, h = img_copy.size
                img_copy = img_copy.resize((max(1, int(w * 0.72)), h), Image.Resampling.LANCZOS)
            elif transform == "back":
                img_copy = ImageOps.mirror(img_copy)
            img_copy.thumbnail((inner_w, inner_h), Image.Resampling.LANCZOS)
            paste_x = x0 + (x1 - x0 - img_copy.width) // 2
            paste_y = y0 + 28 + (inner_h - img_copy.height) // 2
            canvas.paste(img_copy, (paste_x, paste_y), img_copy)
        else:
            # Clean geometric studio product silhouette when no image uploaded yet
            cx = (x0 + x1) // 2
            cy = y0 + 28 + inner_h // 2
            rx = int(inner_w * (0.22 if transform == "side" else 0.30))
            ry = int(inner_h * 0.34)
            accent = (59, 130, 246) if transform == "front" else (99, 102, 241) if transform == "side" else (16, 185, 129)
            draw.rounded_rectangle([cx - rx, cy - ry, cx + rx, cy + ry], radius=28, fill=accent, outline=(30, 41, 59), width=4)
            draw.rounded_rectangle([cx - rx + 18, cy - ry + 26, cx + rx - 18, cy - ry + 78], radius=10, fill=(241, 245, 249))

        draw.rounded_rectangle([x0 + 20, y1 - 68, x1 - 20, y1 - 18], radius=12, fill=(241, 245, 249))
        draw.text((x0 + 36, y1 - 58), tag, fill=(30, 41, 59), font=label_font)

    header_title = f"商品三视图参考素材 · {(project.title or '带货商品')[:26]}"
    draw.text((44, 42), header_title, fill=(15, 23, 42), font=title_font)

    if is_sheet:
        panel_w = (width - 120) // 3
        top_y, bot_y = 112, height - 56
        _draw_panel((44, top_y, 44 + panel_w, bot_y), "正视图 · FRONT", "front")
        _draw_panel((60 + panel_w, top_y, 60 + 2 * panel_w, bot_y), "侧视图 · SIDE", "side")
        _draw_panel((76 + 2 * panel_w, top_y, 76 + 3 * panel_w, bot_y), "背视图 · BACK", "back")
    else:
        tag_map = {"front": "正视图 · FRONT", "side": "侧视图 · SIDE", "back": "背视图 · BACK"}
        _draw_panel((64, 118, width - 64, height - 88), tag_map[view_type], view_type)
        draw.text((64, height - 66), "MOCK 预览模式 · 配置云端 API Key 后自动切换真实 AI 三视图生成", fill=(100, 116, 139), font=small_font)

    canvas.save(output_path, format="PNG")


def _can_use_cloud_image_model(model_id: str) -> bool:
    lower = (model_id or "").lower()
    if lower == "mock":
        return False
    if lower.startswith("gpt-image"):
        return has_env_key("MULEROUTER_API_KEY")
    if lower.startswith(("image-01", "minimax")):
        return has_env_key("MINIMAX_API_KEY")
    return has_env_key("DASHSCOPE_API_KEY")


def _build_prompt(project: EcommerceProject, view_type: ViewType, custom_instruction: Optional[str]) -> str:
    spec = VIEW_SPECS[view_type]
    parts = [
        f"商品名称：{project.title}。",
        spec["prompt"],
    ]
    if project.selling_points and project.selling_points.features:
        parts.append("需突出保持的外观特征：" + "、".join(project.selling_points.features[:3]) + "。")
    if custom_instruction and custom_instruction.strip():
        parts.append(f"额外视觉要求：{custom_instruction.strip()}")
    return " ".join(parts)


def generate_three_views(
    project: EcommerceProject,
    image_model: Optional[str] = None,
    views: Optional[Sequence[ViewType]] = None,
    custom_instruction: Optional[str] = None,
    use_mock: bool = False,
) -> List[ThreeViewAsset]:
    """Generate product three-view reference sheets (sheet, front, side, back)."""
    selected_model = image_model or project.image_model or "wan2.7-image"
    requested_views: List[ViewType] = list(views) if views else ["sheet", "front", "side", "back"]

    out_dir = os.path.join("output", "ecommerce", project.id, "three_views")
    os.makedirs(out_dir, exist_ok=True)

    ref_images = [p for p in (project.main_images or [])[:3] if p]
    cloud_ready = (not use_mock) and (not project.use_mock) and _can_use_cloud_image_model(selected_model)

    existing_map: Dict[str, ThreeViewAsset] = {v.view_type: v for v in project.three_views}

    wanx_model = None
    mulerouter_model = None

    for view_type in requested_views:
        spec = VIEW_SPECS[view_type]
        prompt = _build_prompt(project, view_type, custom_instruction)
        out_path = os.path.join(out_dir, f"{view_type}.png")

        if not cloud_ready:
            logger.info("Generating mock three-view '%s' for project %s", view_type, project.id)
            _render_mock_three_view(project, view_type, out_path, ref_images)
            existing_map[view_type] = ThreeViewAsset(
                view_type=view_type,
                label=spec["label"],
                image_path=out_path,
                prompt=prompt,
                model_id="mock",
                status="completed",
            )
            continue

        try:
            # Resolve local/relative ref image paths for cloud uploaders
            resolved_refs: List[str] = []
            for r in ref_images:
                if r.startswith(("http://", "https://")):
                    resolved_refs.append(r)
                else:
                    loc = _resolve_local_file(r)
                    if loc:
                        resolved_refs.append(loc)

            if selected_model.lower().startswith("gpt-image"):
                from ...models.mulerouter import MuleRouterImageModel

                if mulerouter_model is None:
                    mulerouter_model = MuleRouterImageModel({})
                kwargs = {"size": spec["gpt_size"], "quality": "high", "n": 1}
                if resolved_refs:
                    kwargs["ref_image_paths"] = resolved_refs
                mulerouter_model.generate(prompt=prompt, output_path=out_path, **kwargs)
            elif selected_model.lower().startswith(("image-01", "minimax")):
                from ...models.minimax import MiniMaxImageModel

                mm_img = MiniMaxImageModel({})
                mm_img.generate(
                    prompt=prompt,
                    output_path=out_path,
                    model_name=selected_model,
                    size=spec["size"],
                    ref_image_paths=resolved_refs or None,
                )
            else:
                from ...models.image import WanxImageModel

                if wanx_model is None:
                    wanx_model = WanxImageModel({})
                kwargs = {
                    "model_name": selected_model,
                    "size": spec["size"],
                    "n": 1,
                    "negative_prompt": DEFAULT_NEGATIVE_PROMPT,
                    "prompt_extend": True,
                    "watermark": False,
                }
                if resolved_refs:
                    kwargs["ref_image_paths"] = resolved_refs
                wanx_model.generate(prompt=prompt, output_path=out_path, **kwargs)

            existing_map[view_type] = ThreeViewAsset(
                view_type=view_type,
                label=spec["label"],
                image_path=out_path,
                prompt=prompt,
                model_id=selected_model,
                status="completed",
            )
        except Exception as exc:
            logger.exception("Cloud three-view generation failed for %s (%s)", view_type, selected_model)
            existing_map[view_type] = ThreeViewAsset(
                view_type=view_type,
                label=spec["label"],
                image_path="",
                prompt=prompt,
                model_id=selected_model,
                status="failed",
                error=str(exc),
            )

    ordered: List[ThreeViewAsset] = []
    for key in ("sheet", "front", "side", "back"):
        if key in existing_map:
            ordered.append(existing_map[key])
    return ordered
