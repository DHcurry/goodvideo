"""Cloud VLM/LLM product selling-point & feature extractor."""

from __future__ import annotations

import base64
import json
import os
import re
from typing import Any, Dict, List, Optional

from .env_utils import has_llm_key
from .models import EcommerceProject, ProductSellingPoints
from ..comic_gen.llm_adapter import LLMAdapter
from ...utils import get_logger

logger = get_logger(__name__)

EXTRACT_SYSTEM_PROMPT = """你是一位资深抖音/快手/小红书电商带货选品与卖点策划专家。
请根据提供的商品标题、价格、商品详情文本以及商品图片（主图与详情图），精准提炼商品的核心卖点信息。

要求：
1. 严格基于提供的商品事实信息提炼，不得编造不存在的功效或夸大宣传。
2. 禁止使用《广告法》极限词（如“最”“第一”“绝对”“100%”“根治”“全网最低”）。
3. 必须以纯 JSON 对象格式输出，不要包含任何 Markdown 代码块以外的多余文字。

输出 JSON 结构：
{
  "product_summary": "一句话概括这款商品是什么、最适合谁",
  "core_functions": ["核心功能1", "核心功能2", "核心功能3"],
  "advantages": ["商品优点1（具体体验收益）", "商品优点2", "商品优点3"],
  "features": ["差异化特色/材质/工艺亮点1", "特色亮点2", "特色亮点3"],
  "target_audience": "核心目标购买人群画像",
  "usage_scenarios": ["高频使用场景1", "使用场景2", "使用场景3"],
  "pain_points": ["目标用户当前遇到的痛点1", "痛点2"],
  "suggested_hooks": ["抖音/小红书黄金3秒开头钩子1", "开头钩子2"]
}
"""


def _strip_json_fences(raw: str) -> str:
    text = (raw or "").strip()
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.DOTALL)
    if m:
        return m.group(1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return text[start : end + 1]
    return text


def _encode_image_data_url(image_path: str) -> Optional[str]:
    if not image_path:
        return None
    if image_path.startswith(("http://", "https://", "data:")):
        return image_path
    resolved = image_path if os.path.isfile(image_path) else os.path.join("output", image_path)
    if not os.path.isfile(resolved):
        return None
    try:
        with open(resolved, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("utf-8")
        ext = os.path.splitext(resolved)[1].lower()
        mime = "image/png" if ext == ".png" else "image/webp" if ext == ".webp" else "image/jpeg"
        return f"data:{mime};base64,{b64}"
    except Exception as exc:
        logger.warning("Failed to encode image %s for VLM: %s", image_path, exc)
        return None


def _build_mock_selling_points(project: EcommerceProject) -> ProductSellingPoints:
    """Deterministic fallback extractor when no cloud LLM key is configured or mock mode is enabled."""
    title = (project.title or "精选好物").strip()
    raw_lines = [
        line.strip(" -•·•\t")
        for line in re.split(r"[\n。；;！!]+", project.raw_detail_text or "")
        if len(line.strip()) >= 4
    ]

    core_functions = raw_lines[:3] if raw_lines else [
        f"{title}核心日常实用功能，开箱即用",
        "多档位/多场景稳定表现，满足高频需求",
        "人性化结构设计，上手零学习成本",
    ]
    advantages = raw_lines[3:6] if len(raw_lines) >= 4 else [
        "省时省心，明显提升日常使用效率与体验",
        f"做工扎实、细节耐看{f'，到手价约 ¥{project.price}' if project.price else '，性价比突出'}",
        "小巧易收纳/易打理，日常维护轻松无负担",
    ]
    features = [
        "精选优质材质与精细表面工艺，质感出众",
        "高颜值外观比例，摆在桌面/随身携带都很吸睛",
        "细节设计贴心，兼顾实用性与耐用度",
    ]

    return ProductSellingPoints(
        product_summary=f"专为注重品质与实用效率人群打造的「{title}」，兼顾颜值细节与日常高频实用体验。",
        core_functions=core_functions,
        advantages=advantages,
        features=features,
        target_audience="追求高颜值与高性价比的年轻上班族、居家生活品质党",
        usage_scenarios=["日常居家高频使用", "办公室/通勤随身使用", "送朋友或自用升级体验"],
        pain_points=[
            "市面上同类普通产品做工粗糙、用几天就闲置",
            "传统方案步骤繁琐、耗时又占地方",
        ],
        suggested_hooks=[
            f"用了这款{title[:16]}之后，我才发现以前真的白费劲了！",
            f"刷到别划走！这款{title[:16]}的细节设计真的太懂打工人了",
        ],
    )


def extract_selling_points(
    project: EcommerceProject,
    use_mock: bool = False,
) -> ProductSellingPoints:
    """Extract structured core functions, advantages, and features via cloud VLM/LLM."""
    adapter = LLMAdapter()
    if use_mock or project.use_mock or not has_llm_key():
        logger.info("Using mock/rule-based selling-point extraction for project %s", project.id)
        return _build_mock_selling_points(project)

    user_text_parts = [
        f"商品标题：{project.title}",
        f"平台来源：{project.platform.value}",
    ]
    if project.price:
        user_text_parts.append(f"商品价格：¥{project.price}")
    if project.brand:
        user_text_parts.append(f"品牌：{project.brand}")
    if project.category:
        user_text_parts.append(f"类目：{project.category}")
    if project.raw_detail_text:
        user_text_parts.append(f"商品详情与参数文案：\n{project.raw_detail_text[:4000]}")
    else:
        user_text_parts.append("（未提供详细文本，请结合商品标题与附带商品图片进行细致观察分析）")

    text_block = "\n".join(user_text_parts)

    # Attach up to 4 product/detail images if available for multimodal vision analysis
    image_candidates = (project.main_images[:2] + project.detail_images[:2])[:4]
    content_parts: List[Dict[str, Any]] = []
    for img in image_candidates:
        data_url = _encode_image_data_url(img)
        if data_url:
            content_parts.append({"type": "image_url", "image_url": {"url": data_url}})
    content_parts.append({"type": "text", "text": text_block})

    messages: List[Dict[str, Any]] = [
        {"role": "system", "content": EXTRACT_SYSTEM_PROMPT},
        {"role": "user", "content": content_parts if len(content_parts) > 1 else text_block},
    ]

    try:
        raw_response = adapter.chat(
            messages=messages,
            response_format={"type": "json_object"},
        )
        parsed = json.loads(_strip_json_fences(raw_response))
        return ProductSellingPoints.model_validate(parsed)
    except Exception as exc:
        logger.warning("Multimodal/LLM selling-point extraction failed (%s); falling back to text-only or mock", exc)
        # Retry text-only if image payload wasn't supported by configured text-only model (e.g. deepseek-chat)
        if len(content_parts) > 1:
            try:
                raw_response = adapter.chat(
                    messages=[
                        {"role": "system", "content": EXTRACT_SYSTEM_PROMPT},
                        {"role": "user", "content": text_block},
                    ],
                    response_format={"type": "json_object"},
                )
                parsed = json.loads(_strip_json_fences(raw_response))
                return ProductSellingPoints.model_validate(parsed)
            except Exception as inner_exc:
                logger.warning("Text-only selling-point extraction also failed: %s", inner_exc)
        return _build_mock_selling_points(project)
