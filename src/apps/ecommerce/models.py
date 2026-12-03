"""Pydantic models for the customizable story-driven e-commerce product-to-video pipeline."""

from __future__ import annotations

from enum import Enum
from typing import Dict, List, Literal, Optional
from pydantic import BaseModel, Field


class PlatformType(str, Enum):
    DOUYIN = "douyin"
    KUAISHOU = "kuaishou"
    XIAOHONGSHU = "xiaohongshu"
    TAOBAO = "taobao"
    JD = "jd"
    GENERIC = "generic"
    MANUAL = "manual"


class ScriptStyle(str, Enum):
    PAIN_POINT = "pain_point"
    FEATURE_REVIEW = "feature_review"
    VIRAL_RECOMMEND = "viral_recommend"
    STORY_DRAMA = "story_drama"
    CUSTOM = "custom"


class RenderStatus(str, Enum):
    IDLE = "idle"
    QUEUED = "queued"
    GENERATING_AUDIO = "generating_audio"
    GENERATING_VIDEOS = "generating_videos"
    COMPOSING = "composing"
    COMPLETED = "completed"
    FAILED = "failed"


class ProductSellingPoints(BaseModel):
    product_summary: str = ""
    core_functions: List[str] = Field(default_factory=list)
    advantages: List[str] = Field(default_factory=list)
    features: List[str] = Field(default_factory=list)
    target_audience: str = ""
    usage_scenarios: List[str] = Field(default_factory=list)
    pain_points: List[str] = Field(default_factory=list)
    suggested_hooks: List[str] = Field(default_factory=list)


class ThreeViewAsset(BaseModel):
    view_type: Literal["sheet", "front", "side", "back", "detail"]
    label: str
    image_path: str = ""
    prompt: str = ""
    model_id: str = "wan2.7-image"
    status: Literal["pending", "completed", "failed"] = "pending"
    error: Optional[str] = None


# ---------------------------------------------------------------------------
# Flexible Story Blueprint (User-definable + AI Co-Pilot at every stage)
# ---------------------------------------------------------------------------


class StoryBeat(BaseModel):
    id: str
    title: str
    goal: str = ""
    emotion: str = ""
    product_role: str = ""
    duration_sec: float = 4.5


class StoryCharacter(BaseModel):
    id: str
    name: str
    role: str = "主角"
    persona: str = ""
    appearance: str = ""
    voice_id: str = "longanhuan"
    ref_image_path: Optional[str] = None
    model_id: str = "wan2.7-image"
    status: Literal["pending", "completed", "failed"] = "pending"
    error: Optional[str] = None


class StoryScene(BaseModel):
    id: str
    name: str
    description: str = ""
    lighting_mood: str = ""
    ref_image_path: Optional[str] = None
    model_id: str = "wan2.7-image"
    status: Literal["pending", "completed", "failed"] = "pending"
    error: Optional[str] = None


class StoryBlueprint(BaseModel):
    genre: str = "生活反转剧情带货"
    tone: str = "真实生活感、轻松幽默、强共鸣"
    visual_style: str = "写实竖屏短视频电影感，自然光影，高质感商品细节"
    logline: str = ""
    product_integration: str = ""
    beats: List[StoryBeat] = Field(default_factory=list)
    characters: List[StoryCharacter] = Field(default_factory=list)
    scenes: List[StoryScene] = Field(default_factory=list)
    script_locked: bool = False


class EcommerceShot(BaseModel):
    index: int
    beat_id: Optional[str] = None
    stage: str = "story"
    stage_label: str = "剧情镜头"
    title: str = ""
    scene_id: Optional[str] = None
    character_ids: List[str] = Field(default_factory=list)
    speaker_id: Optional[str] = None
    dialogue_type: Literal["dialogue", "voiceover", "silent"] = "voiceover"
    narration: str = ""
    action_description: str = ""
    emotion: str = ""
    shot_size: str = "中景"
    visual_prompt: str = ""
    keyframe_prompt: str = ""
    camera_movement: str = "平稳推进展示主体与细节"
    overlay_headline: str = ""
    overlay_subtext: str = ""
    ref_image_paths: List[str] = Field(default_factory=list)
    keyframe_image_path: Optional[str] = None
    keyframe_status: Literal["pending", "generating", "completed", "failed"] = "pending"
    keyframe_error: Optional[str] = None
    duration_sec: float = 4.5
    compliance_warnings: List[str] = Field(default_factory=list)
    video_path: Optional[str] = None
    audio_path: Optional[str] = None
    status: Literal["pending", "generating", "completed", "failed"] = "pending"
    error: Optional[str] = None


class EcommerceProject(BaseModel):
    id: str
    created_at: str
    updated_at: str
    platform: PlatformType = PlatformType.MANUAL
    source_url: Optional[str] = None
    raw_share_text: str = ""
    title: str = "未命名带货商品"
    price: Optional[str] = None
    original_price: Optional[str] = None
    brand: Optional[str] = None
    category: Optional[str] = None
    raw_detail_text: str = ""
    main_images: List[str] = Field(default_factory=list)
    detail_images: List[str] = Field(default_factory=list)
    parse_warning: Optional[str] = None

    selling_points: Optional[ProductSellingPoints] = None
    three_views: List[ThreeViewAsset] = Field(default_factory=list)
    story_blueprint: Optional[StoryBlueprint] = None
    script_style: ScriptStyle = ScriptStyle.STORY_DRAMA
    shots: List[EcommerceShot] = Field(default_factory=list)

    image_model: str = "wan2.7-image"
    video_model: str = "wan2.7-video"
    tts_voice: str = "longanhuan"
    aspect_ratio: str = "9:16"
    use_mock: bool = False

    render_status: RenderStatus = RenderStatus.IDLE
    render_progress: int = 0
    render_message: str = ""
    render_error: Optional[str] = None
    final_video_path: Optional[str] = None
    jianying_draft_path: Optional[str] = None


# ---------------------------------------------------------------------------
# Request / Response Schemas
# ---------------------------------------------------------------------------


class CreateProjectFromLinkRequest(BaseModel):
    link_or_text: str = ""
    title: Optional[str] = None
    price: Optional[str] = None
    raw_detail_text: Optional[str] = None
    main_image_urls: List[str] = Field(default_factory=list)
    detail_image_urls: List[str] = Field(default_factory=list)
    use_mock: bool = False


class UpdateProductRequest(BaseModel):
    title: Optional[str] = None
    price: Optional[str] = None
    original_price: Optional[str] = None
    brand: Optional[str] = None
    category: Optional[str] = None
    raw_detail_text: Optional[str] = None
    selling_points: Optional[ProductSellingPoints] = None
    story_blueprint: Optional[StoryBlueprint] = None
    image_model: Optional[str] = None
    video_model: Optional[str] = None
    tts_voice: Optional[str] = None
    aspect_ratio: Optional[str] = None
    use_mock: Optional[bool] = None


class ExtractSellingPointsRequest(BaseModel):
    use_mock: Optional[bool] = None


class GenerateThreeViewsRequest(BaseModel):
    image_model: Optional[str] = None
    views: Optional[List[Literal["sheet", "front", "side", "back"]]] = None
    custom_instruction: Optional[str] = None
    use_mock: Optional[bool] = None


class GenerateBlueprintRequest(BaseModel):
    genre: str = "生活反转剧情带货"
    tone: str = "真实生活感、轻松幽默、强共鸣"
    visual_style: str = "写实竖屏短视频电影感，自然光影"
    user_idea: Optional[str] = None
    beat_count: int = 5
    refine_instruction: Optional[str] = None
    use_mock: Optional[bool] = None


class GenerateStoryAssetsRequest(BaseModel):
    image_model: Optional[str] = None
    character_ids: Optional[List[str]] = None
    scene_ids: Optional[List[str]] = None
    use_mock: Optional[bool] = None


class GenerateScriptRequest(BaseModel):
    script_style: ScriptStyle = ScriptStyle.STORY_DRAMA
    target_duration_sec: int = 25
    extra_requirements: Optional[str] = None
    use_mock: Optional[bool] = None


class RewriteShotRequest(BaseModel):
    instruction: str
    use_mock: Optional[bool] = None


class GenerateShotKeyframesRequest(BaseModel):
    image_model: Optional[str] = None
    shot_indices: Optional[List[int]] = None
    use_mock: Optional[bool] = None


class UpdateShotsRequest(BaseModel):
    shots: List[EcommerceShot]
    script_locked: Optional[bool] = None


class StartRenderRequest(BaseModel):
    video_model: Optional[str] = None
    tts_voice: Optional[str] = None
    aspect_ratio: Optional[str] = None
    export_jianying_draft: bool = True
    use_mock: Optional[bool] = None


class CapabilitiesResponse(BaseModel):
    llm_configured: bool
    llm_provider: str
    dashscope_configured: bool
    minimax_configured: bool = False
    mulerouter_configured: bool
    kling_configured: bool
    vidu_configured: bool
    ffmpeg_available: bool
    ffmpeg_path: Optional[str] = None
    recommended_image_model: str
    recommended_video_model: str
    recommended_tts_voice: str
    available_image_models: List[Dict[str, str]]
    available_video_models: List[Dict[str, str]]
    available_tts_voices: List[Dict[str, str]]
