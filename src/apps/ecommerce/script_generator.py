"""Flexible e-commerce story & storyboard script generator with Advertising Law compliance scanning.

Supports BOTH:
1. Blueprint-driven narrative scripts (custom beats, custom characters with multi-voice
   dialogue, custom scenes, separate keyframe_prompt for image-gen + visual_prompt for video-gen)
2. Quick template styles when no custom blueprint has been defined yet.
"""

from __future__ import annotations

import json
import re
from typing import Dict, List, Optional

from .env_utils import has_llm_key
from .models import (
    EcommerceProject,
    EcommerceShot,
    ProductSellingPoints,
    ScriptStyle,
    StoryBlueprint,
)
from ..comic_gen.llm_adapter import LLMAdapter
from ...utils import get_logger

logger = get_logger(__name__)

# Common Chinese Advertising Law & Douyin/Kuaishou/Xiaohongshu prohibited terms
PROHIBITED_TERMS: Dict[str, str] = {
    "第一": "建议替换为「热门之选 / 口碑优选」",
    "最便宜": "建议替换为「高性价比 / 实惠到手」",
    "全网最低": "建议替换为「超值福利价 / 诚意好价」",
    "最好": "建议替换为「体验出色 / 备受好评」",
    "最强": "建议替换为「表现亮眼 / 实力在线」",
    "顶级": "建议替换为「高品质 / 匠心工艺」",
    "极致": "建议替换为「细腻 / 出众」",
    "绝对": "建议替换为「稳定 / 安心」",
    "100%": "建议替换为「高比例 / 实测安心」",
    "根治": "涉及医疗宣称违禁词，请删除或改为日常护理描述",
    "特效": "涉及夸大功效违禁词，请改为温和体验描述",
    "国家级": "涉及绝对化背书违禁词，请删除",
    "永久": "建议替换为「长效耐用 / 持久陪伴」",
    "万能": "建议替换为「多场景适用 / 实用百搭」",
}

STYLE_GUIDES: Dict[ScriptStyle, str] = {
    ScriptStyle.STORY_DRAMA: (
        "剧情带货短剧模式：严格按用户策划的剧情大纲、节拍、角色人设与场景拆解分镜，"
        "突出真实生活冲突、人物情绪反差与自然商品植入，不要写成生硬硬广。"
    ),
    ScriptStyle.CUSTOM: (
        "完全自由定制模式：严格服从用户的剧情节拍与补充编导要求，自由把握节奏与镜头语言。"
    ),
    ScriptStyle.PAIN_POINT: (
        "痛点共鸣种草型（适合抖音/快手高转化）："
        "黄金3秒反差钩子 → 痛点场景共鸣 → 核心功能演示 → 优点对比 → 促单 CTA。"
    ),
    ScriptStyle.FEATURE_REVIEW: (
        "硬核功能测评型（适合数码/家电/实用好物）："
        "效果前置吸睛 → 外观三视角开箱 → 核心功能实测拆解 → 工艺细节特写 → 总结促单。"
    ),
    ScriptStyle.VIRAL_RECOMMEND: (
        "爆款好物安利型（适合小红书/闺蜜口吻种草）："
        "高颜值氛围开场 → 真实痛点切入 → 体验亮点演示 → 多场景实用优点 → 自然种草收尾。"
    ),
}

SCRIPT_SYSTEM_PROMPT = """你是一位精通抖音、快手、小红书「剧情带货短视频」的头部编导与分镜师。
请根据商品信息、卖点提炼，以及用户自定义的【剧情大纲、节拍列表、角色列表、场景列表】，生成一套可直接用于「云端生图首帧 → 云端生视频 + 多角色配音」的结构化分镜脚本。

核心要求：
1. 如果提供了 `beats`（用户自定义节拍列表），必须严格按每一个节拍逐一生成对应分镜（数量与顺序对齐用户节拍），不得擅自套用千篇一律的模板。
2. 每个镜头明确区分两类提示词：
   - `keyframe_prompt`（供云端生图模型生成 9:16 静态首帧图）：详细描述画面构图、人物外貌穿着与表情、场景陈设光线、商品本体外观（强调严格保持商品三视图一致性）。
   - `visual_prompt`（供云端视频模型 I2V/R2V 驱动画面运动）：详细描述人物表演动作、商品交互物理效果、镜头推拉摇移运镜与氛围光影变化。
3. 如果剧情中有多个角色，请为不同镜头合理指定 `character_ids` 和 `speaker_id`（说话角色 ID），使视频具有真实的剧情对白感；无对话时 `dialogue_type` 可为 `voiceover`（旁白）或 `silent`。
4. 严禁出现《广告法》极限词（如“第一”“最好”“全网最低”“绝对”“100%”“根治”“顶级”“永久”）。
5. 仅输出纯 JSON 对象，结构如下：
{
  "shots": [
    {
      "index": 1,
      "beat_id": "beat_1",
      "stage": "beat_1",
      "stage_label": "对应节拍名称",
      "title": "分镜简短标题",
      "scene_id": "scene_1",
      "character_ids": ["char_1"],
      "speaker_id": "char_1",
      "dialogue_type": "dialogue",
      "narration": "自然口语化台词或旁白（12~34字）",
      "action_description": "人物具体表演动作与商品交互",
      "emotion": "人物情绪",
      "shot_size": "特写/近景/中景/全景",
      "camera_movement": "运镜语言",
      "keyframe_prompt": "详细中文生图首帧提示词",
      "visual_prompt": "详细中文视频动态提示词",
      "overlay_headline": "画面顶部卖点/剧情花字（6~12字，可留空）",
      "overlay_subtext": "副标补充（可留空）",
      "preferred_view": "front | side | back | sheet",
      "duration_sec": 4.5
    }
  ]
}
"""


def scan_compliance_warnings(text: str) -> List[str]:
    """Scan narration and overlay copy for common Chinese Advertising Law prohibited terms."""
    warnings: List[str] = []
    combined = text or ""
    for term, suggestion in PROHIBITED_TERMS.items():
        if term in combined:
            warnings.append(f"包含敏感词「{term}」：{suggestion}")
    return warnings


def _pick_ref_images(
    project: EcommerceProject,
    preferred_view: str,
    character_ids: Optional[List[str]] = None,
    scene_id: Optional[str] = None,
) -> List[str]:
    """Bind the best matching product three-view + character + scene reference images to a shot."""
    refs: List[str] = []
    bp = project.story_blueprint
    if bp and character_ids:
        char_map = {c.id: c for c in bp.characters}
        for cid in character_ids:
            ch = char_map.get(cid)
            if ch and ch.ref_image_path and ch.ref_image_path not in refs:
                refs.append(ch.ref_image_path)
    if bp and scene_id:
        for sc in bp.scenes:
            if sc.id == scene_id and sc.ref_image_path and sc.ref_image_path not in refs:
                refs.append(sc.ref_image_path)

    view_map = {
        v.view_type: v.image_path
        for v in project.three_views
        if v.status == "completed" and v.image_path
    }
    if preferred_view in view_map and view_map[preferred_view] not in refs:
        refs.append(view_map[preferred_view])
    if "sheet" in view_map and view_map["sheet"] not in refs:
        refs.append(view_map["sheet"])
    for fallback_key in ("front", "side", "back"):
        if len(refs) >= 3:
            break
        if fallback_key in view_map and view_map[fallback_key] not in refs:
            refs.append(view_map[fallback_key])
    for main_img in project.main_images:
        if len(refs) >= 3:
            break
        if main_img and main_img not in refs:
            refs.append(main_img)
    return refs[:4]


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


def _build_mock_blueprint_shots(project: EcommerceProject, bp: StoryBlueprint) -> List[EcommerceShot]:
    """Build deterministic story-driven shots aligned 1-to-1 with the user's custom StoryBlueprint beats."""
    short_title = (project.title or "这款好物")[:18]
    chars = bp.characters
    scenes = bp.scenes
    default_scene = scenes[0] if scenes else None
    pref_views = ["front", "side", "sheet", "back", "front", "side"]

    shots: List[EcommerceShot] = []
    for idx, beat in enumerate(bp.beats, start=1):
        speaker = chars[(idx - 1) % len(chars)] if chars else None
        active_chars = [c.id for c in chars[:2]] if chars else []
        scene_id = default_scene.id if default_scene else None
        scene_desc = default_scene.description if default_scene else "真实自然居家生活场景"
        char_desc = "、".join(f"{c.name}（{c.appearance[:26]}）" for c in chars[:2]) if chars else "年轻生活达人"

        pref_view = pref_views[(idx - 1) % len(pref_views)]
        narration = (
            f"{beat.goal[:30]}。"
            if len(beat.goal) >= 12
            else f"快看这步「{beat.title}」，{short_title}真的把体验拉满了！"
        )
        action = f"{char_desc}在{default_scene.name if default_scene else '室内'}演绎「{beat.title}」，情绪为{beat.emotion or '自然生动'}，商品角色：{beat.product_role or '核心出镜'}。"
        kf_prompt = (
            f"竖屏9:16剧情短视频首帧画面，{bp.visual_style}。场景：{scene_desc}。"
            f"画面人物：{char_desc}，表情呈现{beat.emotion or '自然真实'}状态。"
            f"画面中出现商品「{short_title}」（严格保持参考商品三视图外形、材质与颜色一致），构图具备电影叙事感。"
        )
        vid_prompt = (
            f"竖屏9:16剧情动态镜头，延续首帧人物与场景，{action}"
            f"自然微手持跟拍配合平稳推进，光影真实流畅，商品外观全程稳定不变形。"
        )
        headline = beat.title[:12]
        subtext = (beat.product_role or beat.emotion)[:14]
        warnings = scan_compliance_warnings(f"{narration} {headline} {subtext}")

        shots.append(
            EcommerceShot(
                index=idx,
                beat_id=beat.id,
                stage=beat.id,
                stage_label=beat.title,
                title=f"{beat.title}",
                scene_id=scene_id,
                character_ids=active_chars,
                speaker_id=speaker.id if speaker else None,
                dialogue_type="dialogue" if speaker else "voiceover",
                narration=narration,
                action_description=action,
                emotion=beat.emotion or "自然生动",
                shot_size="特写" if idx == len(bp.beats) - 1 else ("近景" if idx % 2 == 1 else "中景"),
                camera_movement="微手持推进" if idx % 2 == 1 else "缓慢环绕特写",
                keyframe_prompt=kf_prompt,
                visual_prompt=vid_prompt,
                overlay_headline=headline,
                overlay_subtext=subtext,
                ref_image_paths=_pick_ref_images(project, pref_view, active_chars, scene_id),
                duration_sec=beat.duration_sec or 4.5,
                compliance_warnings=warnings,
            )
        )
    return shots


def _build_mock_shots(
    project: EcommerceProject,
    style: ScriptStyle,
    target_duration_sec: int,
) -> List[EcommerceShot]:
    """Structured fallback storyboard: uses custom StoryBlueprint if present, else standard 5-shot flow."""
    if project.story_blueprint and project.story_blueprint.beats:
        return _build_mock_blueprint_shots(project, project.story_blueprint)

    sp = project.selling_points or ProductSellingPoints()
    short_title = (project.title or "这款宝藏好物")[:18]
    hook_line = (
        sp.suggested_hooks[0]
        if sp.suggested_hooks
        else f"刷到别划走！这款{short_title}用过真的会直接种草！"
    )
    pain = sp.pain_points[0] if sp.pain_points else "平时用普通同类产品总是费时费力、体验打折"
    func = sp.core_functions[0] if sp.core_functions else f"{short_title}核心实用功能非常顺手"
    adv = sp.advantages[0] if sp.advantages else "省心耐用、细节质感远超同价位"
    feat = sp.features[0] if sp.features else "细节工艺精致，颜值与实力兼备"
    price_tag = f"现在到手仅 ¥{project.price}" if project.price else "今天直播间同款好价直接安排"

    per_shot = round(max(3.5, min(6.0, target_duration_sec / 5.0)), 1)

    templates = [
        (
            "hook",
            "黄金3秒钩子",
            "吸睛开场亮相",
            hook_line,
            f"竖屏9:16商业静物首帧，{short_title}居中置于明亮现代桌面，严格保持商品三视图正视图外形与配色，自然光影质感。",
            f"竖屏9:16商业广告特写，{short_title}居中置放在自然光洁的现代桌面中央，严格保持商品三视图正视图外形与配色，镜头快速平滑推进并伴随柔和光影流转。",
            "快速平滑推进",
            f"一眼心动的{short_title[:10]}",
            "今天一定要看这3个亮点",
            "front",
        ),
        (
            "pain_point",
            "痛点切入",
            "侧面轮廓与结构对比",
            f"还在烦恼{pain[:22]}？换上它，日常体验一下子就顺手多了。",
            f"竖屏9:16居家实景首帧，以45度侧面展示{short_title}轻薄轮廓与细节线条，温暖居家背景虚化。",
            f"竖屏9:16生活化真实场景，镜头以45度至侧面角度缓慢平移展示{short_title}的轻薄侧面结构与细节线条，严格参考商品侧视图比例。",
            "侧面缓慢平移",
            "告别繁琐低效体验",
            "上手轻松无负担",
            "side",
        ),
        (
            "feature_demo",
            "核心功能演示",
            "功能实景展示",
            f"重点看它的核心功能：{func[:26]}，一用就知道有多省事。",
            f"竖屏9:16功能演示首帧，自然光影下近景展示{short_title}处于工作使用状态，严格锁定商品三视图外观与材质细节。",
            f"竖屏9:16商业产品功能展示镜头，真实自然光影下近景展示{short_title}流畅工作的状态，镜头缓慢环绕微距拍摄。",
            "环绕微距展示",
            "核心功能实力在线",
            func[:14],
            "sheet",
        ),
        (
            "advantage_proof",
            "优点与特色特写",
            "背面工艺与细节质感",
            f"而且它还有个大优点，{adv[:20]}，细节上更是做到了{feat[:14]}。",
            f"竖屏9:16微距特写首帧，展示{short_title}背面结构、材质纹理与精细做工，柔光箱商业级打光。",
            f"竖屏9:16超清微距特写镜头，缓慢扫过{short_title}的背面结构、材质纹理与精细做工，严格对照商品背视图还原细节。",
            "细节慢速横摇",
            "细节做工经得起放大",
            feat[:14],
            "back",
        ),
        (
            "cta",
            "促单收尾 CTA",
            "全景定格促单",
            f"自用送人都体面，{price_tag}，喜欢的直接点击左下角带回家！",
            f"竖屏9:16高级静物定格首帧，{short_title}置于精致陈列台上，暖色轮廓光点亮完整正面全貌。",
            f"竖屏9:16高级静物定格镜头，{short_title}置于精致陈列台上，暖色氛围轮廓光缓缓点亮，镜头微微拉远呈现完整商品正面全貌。",
            "缓慢拉远定格",
            price_tag[:14],
            "点击下方链接立即拥有",
            "front",
        ),
    ]

    shots: List[EcommerceShot] = []
    for idx, item in enumerate(templates, start=1):
        stage, stage_label, title, narration, kf_prompt, visual_prompt, cam, headline, subtext, pref_view = item
        warnings = scan_compliance_warnings(f"{narration} {headline} {subtext}")
        shots.append(
            EcommerceShot(
                index=idx,
                stage=stage,
                stage_label=stage_label,
                title=title,
                narration=narration,
                action_description=f"围绕「{title}」展示商品细节与使用体验",
                keyframe_prompt=kf_prompt,
                visual_prompt=visual_prompt,
                camera_movement=cam,
                overlay_headline=headline,
                overlay_subtext=subtext,
                ref_image_paths=_pick_ref_images(project, pref_view),
                duration_sec=per_shot,
                compliance_warnings=warnings,
            )
        )
    return shots


def generate_ecommerce_script(
    project: EcommerceProject,
    style: ScriptStyle = ScriptStyle.STORY_DRAMA,
    target_duration_sec: int = 25,
    extra_requirements: Optional[str] = None,
    use_mock: bool = False,
) -> List[EcommerceShot]:
    """Generate a structured storyboard script using cloud LLM or deterministic mock fallback."""
    adapter = LLMAdapter()
    if use_mock or project.use_mock or not has_llm_key():
        logger.info("Using mock script generator for project %s", project.id)
        return _build_mock_shots(project, style, target_duration_sec)

    sp = project.selling_points or ProductSellingPoints()
    prompt_parts = [
        f"商品标题：{project.title}",
        f"目标平台：{project.platform.value}（9:16 竖屏带货短视频）",
        f"脚本模式：{STYLE_GUIDES.get(style, STYLE_GUIDES[ScriptStyle.STORY_DRAMA])}",
        f"目标总时长：约 {target_duration_sec} 秒",
    ]
    if project.price:
        prompt_parts.append(f"商品售价：¥{project.price}")
    if sp.product_summary:
        prompt_parts.append(f"商品概述：{sp.product_summary}")
    if sp.core_functions:
        prompt_parts.append("核心功能：" + "；".join(sp.core_functions))
    if sp.advantages:
        prompt_parts.append("商品优点：" + "；".join(sp.advantages))
    if sp.features:
        prompt_parts.append("商品特色：" + "；".join(sp.features))
    if sp.pain_points:
        prompt_parts.append("目标用户痛点：" + "；".join(sp.pain_points))

    if project.story_blueprint:
        bp = project.story_blueprint
        prompt_parts.append("\n【用户自定义的剧情大纲与资产，必须严格遵循】：")
        prompt_parts.append(json.dumps(bp.model_dump(mode="json"), ensure_ascii=False))
    if extra_requirements:
        prompt_parts.append(f"\n用户补充编导要求：{extra_requirements}")

    try:
        raw = adapter.chat(
            messages=[
                {"role": "system", "content": SCRIPT_SYSTEM_PROMPT},
                {"role": "user", "content": "\n".join(prompt_parts)},
            ],
            response_format={"type": "json_object"},
        )
        data = json.loads(_strip_json(raw))
        raw_shots = data.get("shots") if isinstance(data, dict) else None
        if not isinstance(raw_shots, list) or not raw_shots:
            raise ValueError("LLM did not return a non-empty 'shots' array")

        shots: List[EcommerceShot] = []
        for idx, entry in enumerate(raw_shots[:12], start=1):
            if not isinstance(entry, dict):
                continue
            narration = str(entry.get("narration") or "").strip()
            headline = str(entry.get("overlay_headline") or "").strip()
            subtext = str(entry.get("overlay_subtext") or "").strip()
            pref_view = str(entry.get("preferred_view") or "front").strip().lower()
            char_ids = [str(c) for c in (entry.get("character_ids") or []) if c]
            scene_id = str(entry.get("scene_id") or "") or None
            speaker_id = str(entry.get("speaker_id") or "") or None
            d_type = str(entry.get("dialogue_type") or ("dialogue" if speaker_id else "voiceover"))
            if d_type not in ("dialogue", "voiceover", "silent"):
                d_type = "voiceover"
            warnings = scan_compliance_warnings(f"{narration} {headline} {subtext}")
            vis_prompt = str(entry.get("visual_prompt") or f"竖屏9:16展示{project.title}")
            kf_prompt = str(entry.get("keyframe_prompt") or vis_prompt)
            shots.append(
                EcommerceShot(
                    index=idx,
                    beat_id=str(entry.get("beat_id") or "") or None,
                    stage=str(entry.get("stage") or f"shot_{idx}"),
                    stage_label=str(entry.get("stage_label") or f"镜头 {idx}"),
                    title=str(entry.get("title") or f"分镜 {idx}"),
                    scene_id=scene_id,
                    character_ids=char_ids,
                    speaker_id=speaker_id,
                    dialogue_type=d_type,  # type: ignore[arg-type]
                    narration=narration or f"看看{project.title[:16]}的真实表现。",
                    action_description=str(entry.get("action_description") or ""),
                    emotion=str(entry.get("emotion") or ""),
                    shot_size=str(entry.get("shot_size") or "中景"),
                    camera_movement=str(entry.get("camera_movement") or "平稳推进"),
                    keyframe_prompt=kf_prompt,
                    visual_prompt=vis_prompt,
                    overlay_headline=headline,
                    overlay_subtext=subtext,
                    ref_image_paths=_pick_ref_images(project, pref_view, char_ids, scene_id),
                    duration_sec=float(entry.get("duration_sec") or 4.5),
                    compliance_warnings=warnings,
                )
            )
        if not shots:
            raise ValueError("Parsed 0 valid shots from LLM output")
        return shots
    except Exception as exc:
        logger.warning("Cloud LLM script generation failed (%s); falling back to template shots", exc)
        return _build_mock_shots(project, style, target_duration_sec)
