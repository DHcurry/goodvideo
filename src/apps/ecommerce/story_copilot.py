"""AI Story Co-Pilot: customizable story blueprint, character/scene image generation,
single-shot AI rewrite, and per-shot 9:16 keyframe image synthesis."""

from __future__ import annotations

import json
import os
import re
import uuid
from typing import Dict, List, Optional

from PIL import Image, ImageDraw, ImageFont

from .env_utils import has_env_key, has_llm_key
from .models import (
    EcommerceProject,
    EcommerceShot,
    GenerateBlueprintRequest,
    GenerateShotKeyframesRequest,
    GenerateStoryAssetsRequest,
    ProductSellingPoints,
    StoryBeat,
    StoryBlueprint,
    StoryCharacter,
    StoryScene,
)
from .script_generator import scan_compliance_warnings
from ..comic_gen.llm_adapter import LLMAdapter
from ...utils import get_logger

logger = get_logger(__name__)

BLUEPRINT_SYSTEM_PROMPT = """你是一位精通抖音、快手、小红书「剧情带货短视频」的金牌编剧与导演。
请根据商品信息、提炼的商品卖点以及用户的自定义创意方向，设计一套**不落俗套、有真实情节张力、且自然植入商品**的短视频剧情策划大纲（Blueprint）。

规则：
1. 严禁千篇一律的硬广口播套路，必须有具体人物关系、生活化冲突/反转、自然的产品救场或沉浸体验。
2. 必须严格遵循用户指定的题材（genre）、风格调性（tone）、节拍数量（beat_count）以及用户创意想法/修改指令。
3. 角色音色 voice_id 请从以下可用音色中合理分配（不同角色尽量使用不同音色以区分对白）：
   - 女声：longanhuan（活力甜美）、Cherry（阳光积极）、Serena（温柔小姐姐）、Vivian（率性犀利）
   - 男声：Ethan（阳光温暖男）、longanyang（阳光少年）、Moon（率性帅气男）
   - 免费云端备选：zh-CN-XiaoxiaoNeural（女）、zh-CN-YunxiNeural（男）
4. 仅输出纯 JSON 对象，结构如下：
{
  "genre": "题材类型",
  "tone": "整体情绪与风格调性",
  "visual_style": "画面美学与布光风格",
  "logline": "一句话高概念剧情梗概",
  "product_integration": "商品如何自然切入剧情并制造记忆点",
  "beats": [
    {
      "id": "beat_1",
      "title": "节拍名称（自由命名）",
      "goal": "本节拍要完成的剧情推进与带货铺垫",
      "emotion": "情绪关键词",
      "product_role": "商品本节拍角色（未出场/铺垫/救场反转/细节高光/自然种草）",
      "duration_sec": 4.5
    }
  ],
  "characters": [
    {
      "id": "char_1",
      "name": "角色姓名",
      "role": "主角/配角",
      "persona": "性格特征",
      "appearance": "年龄、发型、面部特征、服装穿搭（供生图锁脸）",
      "voice_id": "longanhuan"
    }
  ],
  "scenes": [
    {
      "id": "scene_1",
      "name": "场景名称",
      "description": "空间布置、陈设道具、镜头氛围",
      "lighting_mood": "自然日光/暖色居家灯光/清爽窗光"
    }
  ]
}
"""

REWRITE_SHOT_SYSTEM_PROMPT = """你是一位短视频剧情带货编导助手。
请根据用户的单镜修改指令，在保持前后镜头剧情连贯和商品事实一致的前提下，只重写当前指定的单个分镜。
严禁使用《广告法》极限词（如“第一”“最”“绝对”“100%”“根治”“全网最低”）。

请仅输出纯 JSON 对象，包含需要更新的字段：
{
  "title": "分镜标题",
  "dialogue_type": "dialogue | voiceover | silent",
  "narration": "口播或人物台词（12~34字）",
  "action_description": "人物表演动作与商品交互细节",
  "emotion": "人物情绪表情",
  "shot_size": "特写/近景/中景/全景",
  "camera_movement": "运镜方式",
  "keyframe_prompt": "用于云端生图模型生成 9:16 首帧画面的详细中文提示词（包含人物外观、场景环境、商品外观一致性、构图光影）",
  "visual_prompt": "用于云端视频模型（I2V/R2V）驱动动态表演与运镜的详细中文提示词",
  "overlay_headline": "顶部短标题（可留空）",
  "overlay_subtext": "副标卖点（可留空）",
  "duration_sec": 4.5
}
"""


def _strip_json(raw: str) -> str:
    text = (raw or "").strip()
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.DOTALL)
    if m:
        return m.group(1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return text[start : end + 1]
    return text


def _can_use_cloud_image_model(model_id: str) -> bool:
    lower = (model_id or "").lower()
    if lower in ("mock", ""):
        return False
    if lower.startswith("gpt-image"):
        return has_env_key("MULEROUTER_API_KEY")
    return has_env_key("DASHSCOPE_API_KEY")


def _resolve_local_file(path: Optional[str]) -> Optional[str]:
    if not path:
        return None
    if os.path.isfile(path):
        return path
    alt = os.path.join("output", path)
    if os.path.isfile(alt):
        return alt
    return None


def _load_cjk_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "/System/Library/Fonts/PingFang.ttc",
        "/System/Library/Fonts/STHeiti Medium.ttc",
        "/System/Library/Fonts/Hiragino Sans GB.ttc",
        "/Library/Fonts/Arial Unicode.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def _call_cloud_image_model(
    model_id: str,
    prompt: str,
    output_path: str,
    size: str = "1024*1024",
    gpt_size: str = "1024x1024",
    ref_images: Optional[List[str]] = None,
) -> None:
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    resolved_refs: List[str] = []
    for r in ref_images or []:
        if r.startswith(("http://", "https://")):
            resolved_refs.append(r)
        else:
            loc = _resolve_local_file(r)
            if loc:
                resolved_refs.append(loc)

    if model_id.lower().startswith("gpt-image"):
        from ...models.mulerouter import MuleRouterImageModel

        adapter = MuleRouterImageModel({})
        kwargs = {"size": gpt_size, "quality": "high", "n": 1}
        if resolved_refs:
            kwargs["ref_image_paths"] = resolved_refs
        adapter.generate(prompt=prompt, output_path=output_path, **kwargs)
    elif model_id.lower().startswith(("image-01", "minimax")):
        from ...models.minimax import MiniMaxImageModel

        adapter = MiniMaxImageModel({})
        adapter.generate(
            prompt=prompt,
            output_path=output_path,
            model_name=model_id,
            size=size,
            ref_image_paths=resolved_refs or None,
        )
    else:
        from ...models.image import WanxImageModel

        adapter = WanxImageModel({})
        kwargs = {
            "model_name": model_id,
            "size": size,
            "n": 1,
            "negative_prompt": "变形, 模糊, 多余手指, 乱码文字, 水印, 画面割裂, 低画质",
            "prompt_extend": True,
            "watermark": False,
        }
        if resolved_refs:
            kwargs["ref_image_paths"] = resolved_refs
        adapter.generate(prompt=prompt, output_path=output_path, **kwargs)


def _render_mock_asset_card(
    title: str,
    subtitle: str,
    body_text: str,
    output_path: str,
    width: int = 1024,
    height: int = 1024,
    accent: tuple[int, int, int] = (99, 102, 241),
    embed_images: Optional[List[str]] = None,
) -> None:
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    canvas = Image.new("RGB", (width, height), (22, 27, 38))
    draw = ImageDraw.Draw(canvas)

    # Header bar
    draw.rounded_rectangle([36, 36, width - 36, 152], radius=24, fill=(32, 40, 56), outline=accent, width=3)
    draw.text((64, 54), title[:26], fill=(248, 250, 252), font=_load_cjk_font(38))
    draw.text((64, 106), subtitle[:38], fill=(148, 163, 184), font=_load_cjk_font(24))

    # Main visual area: embed reference product/character images cleanly if available
    valid_imgs: List[Image.Image] = []
    for p in (embed_images or [])[:2]:
        loc = _resolve_local_file(p)
        if loc:
            try:
                valid_imgs.append(Image.open(loc).convert("RGBA"))
            except Exception:
                pass

    stage_top = 180
    stage_bottom = height - 220
    draw.rounded_rectangle([36, stage_top, width - 36, stage_bottom], radius=28, fill=(244, 246, 250))

    if valid_imgs:
        if len(valid_imgs) == 1:
            im = valid_imgs[0]
            im.thumbnail((width - 140, stage_bottom - stage_top - 80), Image.Resampling.LANCZOS)
            px = (width - im.width) // 2
            py = stage_top + (stage_bottom - stage_top - im.height) // 2
            canvas.paste(im, (px, py), im)
        else:
            slot_h = (stage_bottom - stage_top - 72) // 2
            for idx, im in enumerate(valid_imgs):
                im.thumbnail((width - 140, slot_h - 16), Image.Resampling.LANCZOS)
                px = (width - im.width) // 2
                py = stage_top + 24 + idx * (slot_h + 16) + (slot_h - im.height) // 2
                canvas.paste(im, (px, py), im)
    else:
        cx, cy = width // 2, (stage_top + stage_bottom) // 2
        draw.ellipse([cx - 140, cy - 140, cx + 140, cy + 140], fill=accent)
        draw.text((cx - 88, cy - 22), "概念参考预览", fill=(255, 255, 255), font=_load_cjk_font(30))

    # Footer prompt preview
    draw.rounded_rectangle([36, stage_bottom + 24, width - 36, height - 36], radius=22, fill=(32, 40, 56))
    clean_body = (body_text or "").replace("\n", " ")
    line1 = clean_body[:34]
    line2 = clean_body[34:68]
    draw.text((60, stage_bottom + 48), line1, fill=(226, 232, 240), font=_load_cjk_font(26))
    if line2:
        draw.text((60, stage_bottom + 92), line2, fill=(148, 163, 184), font=_load_cjk_font(24))
    draw.text((60, height - 76), "MOCK 预览 · 配置云端生图 Key 后自动替换为真实 AI 剧情定帧图", fill=(251, 191, 36), font=_load_cjk_font(20))

    canvas.save(output_path, format="PNG")


def _build_mock_blueprint(project: EcommerceProject, req: GenerateBlueprintRequest) -> StoryBlueprint:
    short_title = (project.title or "这款好物")[:18]
    sp = project.selling_points or ProductSellingPoints()
    func = sp.core_functions[0] if sp.core_functions else f"{short_title}核心实用功能"
    adv = sp.advantages[0] if sp.advantages else "省心又高效"
    pain = sp.pain_points[0] if sp.pain_points else "日常小状况频发让人崩溃"
    idea_hint = f"（融合创意：{req.user_idea.strip()[:36]}）" if req.user_idea else ""

    beat_count = max(3, min(8, req.beat_count or 5))
    all_beats = [
        StoryBeat(
            id="beat_1",
            title="突发生活翻车",
            goal=f"用 3 秒高冲突生活画面抓住注意力，引出「{pain[:20]}」的尴尬瞬间",
            emotion="崩溃 / 抓狂",
            product_role="尚未亮相，先制造问题张力",
            duration_sec=4.0,
        ),
        StoryBeat(
            id="beat_2",
            title="旧方案雪上加霜",
            goal="主角手忙脚乱补救反而更糟，配角在一旁吐槽引发观众强烈共鸣",
            emotion="无奈 / 搞笑",
            product_role="旁观者准备引出转折",
            duration_sec=4.0,
        ),
        StoryBeat(
            id="beat_3",
            title="主角掏出神器神反转",
            goal=f"自然拿出「{short_title}」，现场演示核心功能：{func[:24]}，瞬间化解尴尬",
            emotion="惊讶 / 反转爽感",
            product_role="救场主角首次全景亮相",
            duration_sec=5.0,
        ),
        StoryBeat(
            id="beat_4",
            title="微距细节与体验高光",
            goal=f"给商品质感与细节特写，通过角色真实赞叹呈现优点：{adv[:22]}",
            emotion="惊喜 / 认可",
            product_role="多视角特写高光展示",
            duration_sec=5.0,
        ),
        StoryBeat(
            id="beat_5",
            title="闺蜜/家人抢着要链接收尾",
            goal="配角追问在哪买的、顺手被种草，以轻松对话自然过渡到左下角购买引导",
            emotion="轻松 / 种草心动",
            product_role="自然收尾促单",
            duration_sec=4.5,
        ),
        StoryBeat(
            id="beat_6",
            title="片尾彩蛋二次反转",
            goal="配角趁主角不注意偷偷拿走商品，幽默加深观众记忆与完播率",
            emotion="幽默 / 记忆点",
            product_role="趣味返场强化印象",
            duration_sec=3.5,
        ),
    ]

    # Respect refine_instruction in mock mode by reflecting it in logline/product_integration
    refine_note = f"｜已按指令微调：{req.refine_instruction.strip()[:40]}" if req.refine_instruction else ""

    return StoryBlueprint(
        genre=req.genre or "生活反转剧情带货",
        tone=req.tone or "真实生活感、轻松幽默、强共鸣",
        visual_style=req.visual_style or "写实竖屏短视频电影感，自然光影",
        logline=f"周末家中突发尴尬翻车现场，主角原本手足无措，却靠「{short_title}」三秒丝滑救场，连毒舌室友都当场被种草追着要链接{idea_hint}{refine_note}。",
        product_integration=f"不生硬念广告，而是让「{short_title}」作为化解生活尴尬的关键道具自然登场，借角色前后反差表情放大「{adv[:18]}」的真实体验。",
        beats=all_beats[:beat_count],
        characters=[
            StoryCharacter(
                id="char_1",
                name="林小满",
                role="主角",
                persona="真实接地气的精致打工人，爱分享实用好物",
                appearance="26岁年轻中国女性，齐肩微卷黑发，身穿米白色休闲针织衫，自然清透日常妆容，表情生动",
                voice_id="longanhuan",
            ),
            StoryCharacter(
                id="char_2",
                name="阿哲",
                role="配角/室友",
                persona="嘴硬心软的毒舌搭档，一开始不信邪最后真香打脸",
                appearance="27岁年轻中国男性，清爽短发，身穿浅灰色卫衣，表情夸张幽默",
                voice_id="Ethan",
            ),
        ],
        scenes=[
            StoryScene(
                id="scene_1",
                name="现代原木风居家餐桌/生活空间",
                description="明亮温馨的现代公寓室内，原木桌面摆放咖啡杯与日常物品，背景柔和虚化绿植与窗帘",
                lighting_mood="温暖自然窗光，柔和商业电影布光",
            ),
        ],
        script_locked=False,
    )


def generate_or_refine_blueprint(
    project: EcommerceProject,
    req: GenerateBlueprintRequest,
    use_mock: bool = False,
) -> StoryBlueprint:
    """Use cloud LLM to create a new StoryBlueprint or refine the user's current blueprint."""
    adapter = LLMAdapter()
    if use_mock or project.use_mock or not has_llm_key():
        if req.refine_instruction and project.story_blueprint:
            bp = project.story_blueprint.model_copy(deep=True)
            bp.logline = f"{bp.logline}（已结合要求优化：{req.refine_instruction.strip()[:40]}）"
            return bp
        return _build_mock_blueprint(project, req)

    sp = project.selling_points or ProductSellingPoints()
    parts = [
        f"商品标题：{project.title}",
        f"售价：{f'¥{project.price}' if project.price else '未指定'}",
        f"核心功能：{'；'.join(sp.core_functions) or '见商品标题'}",
        f"商品优点：{'；'.join(sp.advantages) or '实用高质感'}",
        f"商品特色：{'；'.join(sp.features) or '细节考究'}",
        f"用户痛点：{'；'.join(sp.pain_points) or '日常痛点'}",
        f"期望剧情题材：{req.genre}",
        f"期望风格调性：{req.tone}",
        f"期望视觉美学：{req.visual_style}",
        f"期望节拍数量：{req.beat_count} 个",
    ]
    if req.user_idea:
        parts.append(f"用户的核心创意想法：{req.user_idea}")
    if req.refine_instruction and project.story_blueprint:
        parts.append("以下是用户当前已有的剧情大纲 JSON，请在其基础上严格按照修改指令优化保留已有优点：")
        parts.append(json.dumps(project.story_blueprint.model_dump(mode="json"), ensure_ascii=False))
        parts.append(f"本次 AI 润色/修改指令：{req.refine_instruction}")

    try:
        raw = adapter.chat(
            messages=[
                {"role": "system", "content": BLUEPRINT_SYSTEM_PROMPT},
                {"role": "user", "content": "\n".join(parts)},
            ],
            response_format={"type": "json_object"},
        )
        data = json.loads(_strip_json(raw))
        # Preserve existing generated asset paths if refining an existing blueprint
        old_chars = {c.id: c for c in (project.story_blueprint.characters if project.story_blueprint else [])}
        old_scenes = {s.id: s for s in (project.story_blueprint.scenes if project.story_blueprint else [])}

        bp = StoryBlueprint.model_validate(data)
        for ch in bp.characters:
            if not ch.id:
                ch.id = f"char_{uuid.uuid4().hex[:6]}"
            if ch.id in old_chars and old_chars[ch.id].ref_image_path and not ch.ref_image_path:
                ch.ref_image_path = old_chars[ch.id].ref_image_path
                ch.status = old_chars[ch.id].status
        for sc in bp.scenes:
            if not sc.id:
                sc.id = f"scene_{uuid.uuid4().hex[:6]}"
            if sc.id in old_scenes and old_scenes[sc.id].ref_image_path and not sc.ref_image_path:
                sc.ref_image_path = old_scenes[sc.id].ref_image_path
                sc.status = old_scenes[sc.id].status
        for idx, b in enumerate(bp.beats, start=1):
            if not b.id:
                b.id = f"beat_{idx}"
        return bp
    except Exception as exc:
        logger.warning("Cloud LLM blueprint generation failed (%s); falling back to mock blueprint", exc)
        return _build_mock_blueprint(project, req)


def generate_story_assets(
    project: EcommerceProject,
    req: GenerateStoryAssetsRequest,
    use_mock: bool = False,
) -> StoryBlueprint:
    """Generate character portraits and scene environment reference images via cloud image model."""
    if not project.story_blueprint:
        raise ValueError("当前项目尚无剧情大纲，请先策划或生成剧情大纲。")

    bp = project.story_blueprint.model_copy(deep=True)
    selected_model = req.image_model or project.image_model or "wan2.7-image"
    cloud_ready = (not use_mock) and (not project.use_mock) and _can_use_cloud_image_model(selected_model)

    asset_dir = os.path.join("output", "ecommerce", project.id, "story_assets")
    os.makedirs(asset_dir, exist_ok=True)

    target_chars = set(req.character_ids) if req.character_ids is not None else None
    target_scenes = set(req.scene_ids) if req.scene_ids is not None else None

    for ch in bp.characters:
        if target_chars is not None and ch.id not in target_chars:
            continue
        out_path = os.path.join(asset_dir, f"char_{ch.id}.png")
        prompt = (
            f"写实短视频人物定妆照（Character Portrait Sheet），{ch.name}，{ch.role}，{ch.appearance}。"
            f"性格气质：{ch.persona}。画面风格：{bp.visual_style}。"
            "半身清晰正面定妆构图，面部五官清晰稳定，服装细节明确，柔和自然棚拍光线，无文字水印。"
        )
        if not cloud_ready:
            _render_mock_asset_card(
                title=f"角色定妆 · {ch.name}",
                subtitle=f"{ch.role} · 音色 {ch.voice_id}",
                body_text=ch.appearance or ch.persona,
                output_path=out_path,
                accent=(236, 72, 153),
            )
            ch.ref_image_path = out_path
            ch.model_id = "mock"
            ch.status = "completed"
            ch.error = None
        else:
            try:
                _call_cloud_image_model(selected_model, prompt, out_path, size="1024*1024", gpt_size="1024x1024")
                ch.ref_image_path = out_path
                ch.model_id = selected_model
                ch.status = "completed"
                ch.error = None
            except Exception as exc:
                logger.exception("Character image generation failed for %s", ch.id)
                ch.status = "failed"
                ch.error = str(exc)

    for sc in bp.scenes:
        if target_scenes is not None and sc.id not in target_scenes:
            continue
        out_path = os.path.join(asset_dir, f"scene_{sc.id}.png")
        prompt = (
            f"竖屏9:16商业短视频场景定调空镜参考图，场景：{sc.name}。环境细节：{sc.description}。"
            f"光影氛围：{sc.lighting_mood or bp.visual_style}。真实摄影质感，构图留白适合人物与商品入镜，无文字水印。"
        )
        if not cloud_ready:
            _render_mock_asset_card(
                title=f"场景定调 · {sc.name}",
                subtitle=sc.lighting_mood or bp.visual_style[:24],
                body_text=sc.description,
                output_path=out_path,
                width=900,
                height=1600,
                accent=(14, 165, 233),
            )
            sc.ref_image_path = out_path
            sc.model_id = "mock"
            sc.status = "completed"
            sc.error = None
        else:
            try:
                _call_cloud_image_model(selected_model, prompt, out_path, size="768*1344", gpt_size="1024x1536")
                sc.ref_image_path = out_path
                sc.model_id = selected_model
                sc.status = "completed"
                sc.error = None
            except Exception as exc:
                logger.exception("Scene image generation failed for %s", sc.id)
                sc.status = "failed"
                sc.error = str(exc)

    return bp


def generate_shot_keyframes(
    project: EcommerceProject,
    req: GenerateShotKeyframesRequest,
    use_mock: bool = False,
) -> List[EcommerceShot]:
    """Generate 9:16 storyboard keyframe images via cloud I2I using bound character + product three-view + scene refs."""
    if not project.shots:
        raise ValueError("当前项目尚无分镜脚本，请先生成或编写分镜。")

    selected_model = req.image_model or project.image_model or "wan2.7-image"
    cloud_ready = (not use_mock) and (not project.use_mock) and _can_use_cloud_image_model(selected_model)
    target_indices = set(req.shot_indices) if req.shot_indices else None

    kf_dir = os.path.join("output", "ecommerce", project.id, "keyframes")
    os.makedirs(kf_dir, exist_ok=True)

    bp = project.story_blueprint
    char_map: Dict[str, StoryCharacter] = {c.id: c for c in (bp.characters if bp else [])}
    scene_map: Dict[str, StoryScene] = {s.id: s for s in (bp.scenes if bp else [])}

    updated_shots: List[EcommerceShot] = []
    for shot in project.shots:
        s_copy = shot.model_copy(deep=True)
        if target_indices is not None and s_copy.index not in target_indices:
            updated_shots.append(s_copy)
            continue

        # Collect multi-reference images: character ref + scene ref + product three-view/main refs
        refs: List[str] = []
        for cid in s_copy.character_ids:
            ch = char_map.get(cid)
            if ch and ch.ref_image_path and ch.ref_image_path not in refs:
                refs.append(ch.ref_image_path)
        if s_copy.scene_id and s_copy.scene_id in scene_map:
            sc_ref = scene_map[s_copy.scene_id].ref_image_path
            if sc_ref and sc_ref not in refs:
                refs.append(sc_ref)
        for p in s_copy.ref_image_paths:
            if p and p not in refs:
                refs.append(p)
        if not refs and project.main_images:
            refs.append(project.main_images[0])

        out_path = os.path.join(kf_dir, f"shot_{s_copy.index:02d}_keyframe.png")
        prompt = s_copy.keyframe_prompt or s_copy.visual_prompt
        if bp and bp.visual_style and bp.visual_style not in prompt:
            prompt = f"{prompt}。整体画面风格：{bp.visual_style}。"

        if not cloud_ready:
            _render_mock_asset_card(
                title=f"镜头 #{s_copy.index} · {s_copy.stage_label or s_copy.title}",
                subtitle=f"{s_copy.shot_size} · {s_copy.camera_movement}",
                body_text=f"{s_copy.action_description or s_copy.narration} | {prompt}",
                output_path=out_path,
                width=900,
                height=1600,
                accent=(249, 115, 22),
                embed_images=refs[:2],
            )
            s_copy.keyframe_image_path = out_path
            s_copy.keyframe_status = "completed"
            s_copy.keyframe_error = None
        else:
            try:
                _call_cloud_image_model(
                    model_id=selected_model,
                    prompt=prompt,
                    output_path=out_path,
                    size="768*1344",
                    gpt_size="1024x1536",
                    ref_images=refs[:4],
                )
                s_copy.keyframe_image_path = out_path
                s_copy.keyframe_status = "completed"
                s_copy.keyframe_error = None
            except Exception as exc:
                logger.exception("Keyframe generation failed for shot %d", s_copy.index)
                s_copy.keyframe_status = "failed"
                s_copy.keyframe_error = str(exc)

        updated_shots.append(s_copy)

    return updated_shots


def rewrite_single_shot(
    project: EcommerceProject,
    shot_index: int,
    instruction: str,
    use_mock: bool = False,
) -> EcommerceShot:
    """AI Co-Pilot rewrites a single shot based on user instruction while preserving surrounding story continuity."""
    target: Optional[EcommerceShot] = None
    prev_shot: Optional[EcommerceShot] = None
    next_shot: Optional[EcommerceShot] = None

    for i, s in enumerate(project.shots):
        if s.index == shot_index:
            target = s.model_copy(deep=True)
            if i > 0:
                prev_shot = project.shots[i - 1]
            if i + 1 < len(project.shots):
                next_shot = project.shots[i + 1]
            break

    if target is None:
        raise KeyError(f"Shot index {shot_index} not found")

    adapter = LLMAdapter()
    clean_instr = (instruction or "").strip()
    if use_mock or project.use_mock or not has_llm_key():
        if clean_instr:
            target.action_description = f"{clean_instr}；{target.action_description}".strip("；")
            target.narration = f"{target.narration}（按指令调整：{clean_instr[:14]}）"
            target.keyframe_prompt = f"竖屏9:16剧情画面，{clean_instr}。{target.keyframe_prompt or target.visual_prompt}"
            target.visual_prompt = f"竖屏9:16动态镜头，{clean_instr}。{target.visual_prompt}"
        target.compliance_warnings = scan_compliance_warnings(
            f"{target.narration} {target.overlay_headline} {target.overlay_subtext}"
        )
        return target

    context_parts = [
        f"商品标题：{project.title}",
        f"当前分镜（第 {target.index} 镜）JSON：{json.dumps(target.model_dump(mode='json'), ensure_ascii=False)}",
    ]
    if prev_shot:
        context_parts.append(f"上一镜台词与画面：{prev_shot.narration} / {prev_shot.action_description}")
    if next_shot:
        context_parts.append(f"下一镜台词与画面：{next_shot.narration} / {next_shot.action_description}")
    if project.story_blueprint:
        context_parts.append(f"整体剧情风格：{project.story_blueprint.genre} · {project.story_blueprint.tone}")
    context_parts.append(f"用户对本镜的修改指令：{clean_instr}")

    try:
        raw = adapter.chat(
            messages=[
                {"role": "system", "content": REWRITE_SHOT_SYSTEM_PROMPT},
                {"role": "user", "content": "\n".join(context_parts)},
            ],
            response_format={"type": "json_object"},
        )
        patch = json.loads(_strip_json(raw))
        for field in (
            "title",
            "dialogue_type",
            "narration",
            "action_description",
            "emotion",
            "shot_size",
            "camera_movement",
            "keyframe_prompt",
            "visual_prompt",
            "overlay_headline",
            "overlay_subtext",
            "duration_sec",
        ):
            if field in patch and patch[field] is not None:
                setattr(target, field, patch[field])
    except Exception as exc:
        logger.warning("AI single-shot rewrite failed (%s); applying mock adjustment", exc)
        if clean_instr:
            target.action_description = f"{clean_instr}；{target.action_description}".strip("；")

    target.compliance_warnings = scan_compliance_warnings(
        f"{target.narration} {target.overlay_headline} {target.overlay_subtext}"
    )
    return target
