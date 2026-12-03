"""Orchestration service for the e-commerce product-to-video pipeline."""

from __future__ import annotations

import os
import shutil
import uuid
from datetime import datetime, timezone
from typing import List, Optional

from .browser_fetcher import (
    download_and_extract_video_keyframes,
    extract_keyframes_from_video_file,
    get_platform_auth_status,
    open_interactive_login_browser,
    save_platform_cookie,
)
from .env_utils import has_env_key, has_llm_key
from .feature_extractor import extract_selling_points
from .link_parser import download_remote_images, parse_product_link
from .models import (
    CapabilitiesResponse,
    CreateProjectFromLinkRequest,
    EcommerceProject,
    EcommerceShot,
    ExtractSellingPointsRequest,
    GenerateBlueprintRequest,
    GenerateScriptRequest,
    GenerateShotKeyframesRequest,
    GenerateStoryAssetsRequest,
    GenerateThreeViewsRequest,
    RenderStatus,
    RewriteShotRequest,
    StartRenderRequest,
    UpdateProductRequest,
)
from .script_generator import generate_ecommerce_script, scan_compliance_warnings
from .storage import EcommerceStorage
from .story_copilot import (
    generate_or_refine_blueprint,
    generate_shot_keyframes,
    generate_story_assets,
    rewrite_single_shot,
)
from .three_view_generator import generate_three_views
from .video_composer import compose_ecommerce_video, resolve_ffmpeg_executable
from ..comic_gen.llm_adapter import LLMAdapter
from ...utils import get_logger

logger = get_logger(__name__)


class EcommerceService:
    """High-level coordinator for link parsing, three-view assets, scripts, and video rendering."""

    def __init__(self, storage: EcommerceStorage):
        self.storage = storage

    def get_capabilities(self) -> CapabilitiesResponse:
        llm = LLMAdapter()
        llm_ok = has_llm_key()
        dashscope_ok = has_env_key("DASHSCOPE_API_KEY")
        minimax_ok = has_env_key("MINIMAX_API_KEY")
        mulerouter_ok = has_env_key("MULEROUTER_API_KEY")
        kling_ok = has_env_key("KLING_ACCESS_KEY") and has_env_key("KLING_SECRET_KEY")
        vidu_ok = has_env_key("VIDU_API_KEY")
        ffmpeg_path = resolve_ffmpeg_executable()

        image_models = [
            {"id": "image-01", "label": "MiniMax Image-01 (MiniMax)", "provider": "minimax"},
            {"id": "wan2.7-image", "label": "通义万相 Wan 2.7 Image (DashScope)", "provider": "dashscope"},
            {"id": "qwen-image-2.0", "label": "通义千问图像 Qwen Image 2.0 (DashScope)", "provider": "dashscope"},
            {"id": "gpt-image-2", "label": "GPT-Image-2 (MuleRouter)", "provider": "mulerouter"},
            {"id": "mock", "label": "Mock 演示模式 (免 API 费用联调)", "provider": "mock"},
        ]
        video_models = [
            {"id": "MiniMax-Hailuo-2.3", "label": "海螺 MiniMax-Hailuo-2.3 (I2V/T2V)", "provider": "minimax"},
            {"id": "MiniMax-Hailuo-02", "label": "海螺 MiniMax-Hailuo-02 (I2V/T2V)", "provider": "minimax"},
            {"id": "wan2.7-video", "label": "通义万相 Wan 2.7 Video (DashScope R2V/I2V)", "provider": "dashscope"},
            {"id": "seedance-2.0", "label": "Seedance 2.0 (MuleRouter R2V/I2V)", "provider": "mulerouter"},
            {"id": "kling-v3", "label": "可灵 Kling V3 (I2V/R2V)", "provider": "kling"},
            {"id": "viduq3-pro", "label": "Vidu Q3 Pro (I2V/R2V)", "provider": "vidu"},
            {"id": "mock", "label": "快速图文动效模式 (FFmpeg 免视频API费用)", "provider": "mock"},
        ]
        tts_voices = [
            {"id": "minimax:female-shaonv", "label": "MiniMax 活力少女 · 带货女声 (Speech 2.8)", "provider": "minimax"},
            {"id": "minimax:female-yujie", "label": "MiniMax 质感御姐 · 品牌种草 (Speech 2.8)", "provider": "minimax"},
            {"id": "minimax:male-qn-qingse", "label": "MiniMax 阳光青年 · 测评男声 (Speech 2.8)", "provider": "minimax"},
            {"id": "longanhuan", "label": "龙安欢 · 活力带货女声 (CosyVoice)", "provider": "dashscope"},
            {"id": "Cherry", "label": "Cherry 芊悦 · 阳光种草女声 (Qwen3-TTS)", "provider": "dashscope"},
            {"id": "Ethan", "label": "Ethan 晨煦 · 阳光测评男声 (Qwen3-TTS)", "provider": "dashscope"},
            {"id": "zh-CN-XiaoxiaoNeural", "label": "晓晓 · 免费云端中文女声 (Edge-TTS)", "provider": "edge"},
            {"id": "zh-CN-YunxiNeural", "label": "云希 · 免费云端中文男声 (Edge-TTS)", "provider": "edge"},
        ]

        rec_image = (
            "image-01"
            if (minimax_ok and not dashscope_ok)
            else ("wan2.7-image" if dashscope_ok else ("gpt-image-2" if mulerouter_ok else "mock"))
        )
        rec_video = (
            "MiniMax-Hailuo-2.3"
            if (minimax_ok and not dashscope_ok)
            else (
                "wan2.7-video"
                if dashscope_ok
                else ("seedance-2.0" if mulerouter_ok else ("kling-v3" if kling_ok else ("viduq3-pro" if vidu_ok else "mock")))
            )
        )
        rec_voice = (
            "minimax:female-shaonv"
            if (minimax_ok and not dashscope_ok)
            else ("longanhuan" if dashscope_ok else "zh-CN-XiaoxiaoNeural")
        )

        return CapabilitiesResponse(
            llm_configured=llm_ok,
            llm_provider=llm.provider,
            dashscope_configured=dashscope_ok,
            minimax_configured=minimax_ok,
            mulerouter_configured=mulerouter_ok,
            kling_configured=kling_ok,
            vidu_configured=vidu_ok,
            ffmpeg_available=bool(ffmpeg_path),
            ffmpeg_path=ffmpeg_path,
            recommended_image_model=rec_image,
            recommended_video_model=rec_video,
            recommended_tts_voice=rec_voice,
            available_image_models=image_models,
            available_video_models=video_models,
            available_tts_voices=tts_voices,
        )

    def create_project_from_link(self, req: CreateProjectFromLinkRequest) -> EcommerceProject:
        project_id = uuid.uuid4().hex[:12]
        now = datetime.now(timezone.utc).isoformat()
        caps = self.get_capabilities()

        parsed = parse_product_link(req.link_or_text, use_browser=not req.use_mock)
        img_dir = os.path.join("output", "ecommerce", project_id, "images")
        os.makedirs(img_dir, exist_ok=True)

        candidate_main_urls = list(dict.fromkeys([*req.main_image_urls, *parsed.main_image_urls]))
        candidate_detail_urls = list(dict.fromkeys([*req.detail_image_urls, *parsed.detail_image_urls]))

        main_images = download_remote_images(
            candidate_main_urls[:6], img_dir, prefix="main", referer=parsed.source_url
        )
        detail_images = download_remote_images(
            candidate_detail_urls[:8], img_dir, prefix="detail", referer=parsed.source_url
        )

        # If link is a product video (e.g. Douyin showcase video) and we captured the video stream,
        # automatically extract crisp multi-angle product keyframes so the user immediately has
        # reference product images for three-view generation and VLM analysis.
        if parsed.video_url and len(main_images) < 4 and not req.use_mock:
            keyframes = download_and_extract_video_keyframes(
                parsed.video_url,
                img_dir,
                referer=parsed.source_url,
                count=3,
            )
            for kf in keyframes:
                if len(main_images) < 4:
                    main_images.append(kf)
                else:
                    detail_images.append(kf)

        title = (req.title or "").strip() or parsed.title or "未命名带货商品"
        price = (req.price or "").strip() or parsed.price
        raw_detail_text = (req.raw_detail_text or "").strip() or parsed.raw_detail_text
        parse_warning = None if main_images else parsed.parse_warning

        project = EcommerceProject(
            id=project_id,
            created_at=now,
            updated_at=now,
            platform=parsed.platform,
            source_url=parsed.source_url,
            raw_share_text=req.link_or_text,
            title=title,
            price=price,
            raw_detail_text=raw_detail_text,
            main_images=main_images,
            detail_images=detail_images,
            parse_warning=parse_warning,
            image_model=caps.recommended_image_model,
            video_model=caps.recommended_video_model,
            tts_voice=caps.recommended_tts_voice,
            use_mock=req.use_mock,
        )
        return self.storage.save_project(project)

    def reparse_project(self, project_id: str) -> EcommerceProject:
        project = self.storage.get_project(project_id)
        if not project:
            raise KeyError(project_id)

        source_input = project.raw_share_text or project.source_url or ""
        if not source_input.strip():
            return project

        parsed = parse_product_link(source_input, use_browser=not project.use_mock)
        img_dir = os.path.join("output", "ecommerce", project.id, "images")
        os.makedirs(img_dir, exist_ok=True)

        new_main = download_remote_images(
            parsed.main_image_urls[:6], img_dir, prefix="main", referer=parsed.source_url
        )
        new_detail = download_remote_images(
            parsed.detail_image_urls[:8], img_dir, prefix="detail", referer=parsed.source_url
        )

        if parsed.video_url and not project.use_mock:
            keyframes = download_and_extract_video_keyframes(
                parsed.video_url, img_dir, referer=parsed.source_url, count=3
            )
            for kf in keyframes:
                if len(new_main) < 4:
                    new_main.append(kf)
                else:
                    new_detail.append(kf)

        project.platform = parsed.platform
        if parsed.source_url:
            project.source_url = parsed.source_url
        if parsed.title:
            project.title = parsed.title
        if parsed.price and not project.price:
            project.price = parsed.price
        if parsed.raw_detail_text and (not project.raw_detail_text or len(parsed.raw_detail_text) > len(project.raw_detail_text)):
            project.raw_detail_text = parsed.raw_detail_text
        if new_main:
            project.main_images = list(dict.fromkeys([*new_main, *project.main_images]))[:8]
        if new_detail:
            project.detail_images = list(dict.fromkeys([*new_detail, *project.detail_images]))[:10]
        project.parse_warning = None if project.main_images else parsed.parse_warning
        return self.storage.save_project(project)

    def get_platform_auth_status(self):
        return get_platform_auth_status()

    def open_platform_login(self, platform: str):
        return open_interactive_login_browser(platform)

    def set_platform_cookie(self, platform: str, cookie: str):
        save_platform_cookie(platform, cookie)
        return get_platform_auth_status()

    def update_project(self, project_id: str, req: UpdateProductRequest) -> EcommerceProject:
        project = self.storage.get_project(project_id)
        if not project:
            raise KeyError(project_id)

        for field_name in req.model_fields_set:
            value = getattr(req, field_name)
            if value is not None:
                setattr(project, field_name, value)
        return self.storage.save_project(project)

    def add_uploaded_image(self, project_id: str, image_kind: str, filename: str, content: bytes) -> EcommerceProject:
        project = self.storage.get_project(project_id)
        if not project:
            raise KeyError(project_id)

        ext = os.path.splitext(filename or "")[1].lower()
        img_dir = os.path.join("output", "ecommerce", project_id, "images")
        os.makedirs(img_dir, exist_ok=True)

        # Support uploading a reference product video (.mp4/.mov/.webm) to extract keyframes automatically
        if ext in (".mp4", ".mov", ".webm", ".mkv"):
            tmp_vid = os.path.join(img_dir, f"upload_{uuid.uuid4().hex[:8]}{ext}")
            with open(tmp_vid, "wb") as f:
                f.write(content)
            frames = extract_keyframes_from_video_file(tmp_vid, img_dir, prefix=f"ref_{uuid.uuid4().hex[:6]}", count=4)
            try:
                os.remove(tmp_vid)
            except OSError:
                pass
            target_list = project.detail_images if image_kind == "detail" else project.main_images
            target_list.extend(frames)
        else:
            if ext not in (".png", ".jpg", ".jpeg", ".webp"):
                ext = ".png"
            out_path = os.path.join(img_dir, f"{image_kind}_{uuid.uuid4().hex[:8]}{ext}")
            with open(out_path, "wb") as f:
                f.write(content)
            if image_kind == "detail":
                project.detail_images.append(out_path)
            else:
                project.main_images.append(out_path)

        if project.main_images and project.parse_warning:
            project.parse_warning = None
        return self.storage.save_project(project)

    def extract_selling_points(
        self,
        project_id: str,
        req: Optional[ExtractSellingPointsRequest] = None,
    ) -> EcommerceProject:
        project = self.storage.get_project(project_id)
        if not project:
            raise KeyError(project_id)

        use_mock = req.use_mock if (req and req.use_mock is not None) else project.use_mock
        project.selling_points = extract_selling_points(project, use_mock=use_mock)
        return self.storage.save_project(project)

    def generate_three_views(
        self,
        project_id: str,
        req: Optional[GenerateThreeViewsRequest] = None,
    ) -> EcommerceProject:
        project = self.storage.get_project(project_id)
        if not project:
            raise KeyError(project_id)

        req = req or GenerateThreeViewsRequest()
        if req.image_model:
            project.image_model = req.image_model
        use_mock = req.use_mock if req.use_mock is not None else project.use_mock

        project.three_views = generate_three_views(
            project=project,
            image_model=req.image_model or project.image_model,
            views=req.views,
            custom_instruction=req.custom_instruction,
            use_mock=use_mock,
        )
        return self.storage.save_project(project)

    def generate_script(
        self,
        project_id: str,
        req: Optional[GenerateScriptRequest] = None,
    ) -> EcommerceProject:
        project = self.storage.get_project(project_id)
        if not project:
            raise KeyError(project_id)

        req = req or GenerateScriptRequest()
        use_mock = req.use_mock if req.use_mock is not None else project.use_mock

        # Auto-extract selling points first if user skipped straight to script generation
        if project.selling_points is None:
            project.selling_points = extract_selling_points(project, use_mock=use_mock)

        project.script_style = req.script_style
        project.shots = generate_ecommerce_script(
            project=project,
            style=req.script_style,
            target_duration_sec=req.target_duration_sec,
            extra_requirements=req.extra_requirements,
            use_mock=use_mock,
        )
        return self.storage.save_project(project)

    def generate_blueprint(
        self,
        project_id: str,
        req: Optional[GenerateBlueprintRequest] = None,
    ) -> EcommerceProject:
        project = self.storage.get_project(project_id)
        if not project:
            raise KeyError(project_id)

        req = req or GenerateBlueprintRequest()
        use_mock = req.use_mock if req.use_mock is not None else project.use_mock
        if project.selling_points is None:
            project.selling_points = extract_selling_points(project, use_mock=use_mock)

        project.story_blueprint = generate_or_refine_blueprint(project, req, use_mock=use_mock)
        return self.storage.save_project(project)

    def generate_story_assets(
        self,
        project_id: str,
        req: Optional[GenerateStoryAssetsRequest] = None,
    ) -> EcommerceProject:
        project = self.storage.get_project(project_id)
        if not project:
            raise KeyError(project_id)

        req = req or GenerateStoryAssetsRequest()
        if req.image_model:
            project.image_model = req.image_model
        use_mock = req.use_mock if req.use_mock is not None else project.use_mock
        project.story_blueprint = generate_story_assets(project, req, use_mock=use_mock)
        return self.storage.save_project(project)

    def rewrite_shot(
        self,
        project_id: str,
        shot_index: int,
        req: RewriteShotRequest,
    ) -> EcommerceProject:
        project = self.storage.get_project(project_id)
        if not project:
            raise KeyError(project_id)

        use_mock = req.use_mock if req.use_mock is not None else project.use_mock
        updated_shot = rewrite_single_shot(project, shot_index, req.instruction, use_mock=use_mock)
        project.shots = [updated_shot if s.index == shot_index else s for s in project.shots]
        return self.storage.save_project(project)

    def generate_shot_keyframes(
        self,
        project_id: str,
        req: Optional[GenerateShotKeyframesRequest] = None,
    ) -> EcommerceProject:
        project = self.storage.get_project(project_id)
        if not project:
            raise KeyError(project_id)

        req = req or GenerateShotKeyframesRequest()
        if req.image_model:
            project.image_model = req.image_model
        use_mock = req.use_mock if req.use_mock is not None else project.use_mock
        project.shots = generate_shot_keyframes(project, req, use_mock=use_mock)
        return self.storage.save_project(project)

    def update_shots(
        self,
        project_id: str,
        shots: List[EcommerceShot],
        script_locked: Optional[bool] = None,
    ) -> EcommerceProject:
        project = self.storage.get_project(project_id)
        if not project:
            raise KeyError(project_id)

        for idx, shot in enumerate(shots, start=1):
            shot.index = idx
            shot.compliance_warnings = scan_compliance_warnings(
                f"{shot.narration} {shot.overlay_headline} {shot.overlay_subtext}"
            )
        project.shots = shots
        if script_locked is not None and project.story_blueprint is not None:
            project.story_blueprint.script_locked = script_locked
        return self.storage.save_project(project)

    def queue_render(self, project_id: str, req: Optional[StartRenderRequest] = None) -> EcommerceProject:
        project = self.storage.get_project(project_id)
        if not project:
            raise KeyError(project_id)

        req = req or StartRenderRequest()
        if req.video_model:
            project.video_model = req.video_model
        if req.tts_voice:
            project.tts_voice = req.tts_voice
        if req.aspect_ratio:
            project.aspect_ratio = req.aspect_ratio

        project.render_status = RenderStatus.QUEUED
        project.render_progress = 2
        project.render_message = "任务已入队，准备开始生成带货视频..."
        project.render_error = None
        return self.storage.save_project(project)

    def process_render(self, project_id: str, req: Optional[StartRenderRequest] = None) -> EcommerceProject:
        """Execute full video rendering synchronously (called from FastAPI BackgroundTasks or tests)."""
        project = self.storage.get_project(project_id)
        if not project:
            raise KeyError(project_id)

        req = req or StartRenderRequest()
        use_mock = req.use_mock if req.use_mock is not None else project.use_mock

        def _on_progress(status_str: str, pct: int, msg: str) -> None:
            try:
                project.render_status = RenderStatus(status_str)
            except ValueError:
                project.render_status = RenderStatus.COMPOSING
            project.render_progress = pct
            project.render_message = msg
            self.storage.save_project(project)

        try:
            final_video, draft_dir = compose_ecommerce_video(
                project=project,
                video_model=req.video_model or project.video_model,
                tts_voice=req.tts_voice or project.tts_voice,
                aspect_ratio=req.aspect_ratio or project.aspect_ratio,
                export_jianying_draft=req.export_jianying_draft,
                use_mock=use_mock,
                progress_callback=_on_progress,
            )
            project.final_video_path = final_video
            project.jianying_draft_path = draft_dir
            project.render_status = RenderStatus.COMPLETED
            project.render_progress = 100
            project.render_message = "带货视频成片生成完成！"
            project.render_error = None
        except Exception as exc:
            logger.exception("Ecommerce video render failed for project %s", project_id)
            project.render_status = RenderStatus.FAILED
            project.render_error = str(exc)
            project.render_message = f"生成失败：{exc}"

        return self.storage.save_project(project)

    def delete_project(self, project_id: str) -> bool:
        deleted = self.storage.delete_project(project_id)
        if deleted:
            proj_dir = os.path.join("output", "ecommerce", project_id)
            if os.path.isdir(proj_dir):
                shutil.rmtree(proj_dir, ignore_errors=True)
        return deleted
