"""FastAPI router for the e-commerce product-to-video pipeline (/ecommerce)."""

from __future__ import annotations

from typing import Literal, Optional

from fastapi import APIRouter, BackgroundTasks, File, Form, HTTPException, UploadFile
from pydantic import BaseModel

from .models import (
    CreateProjectFromLinkRequest,
    ExtractSellingPointsRequest,
    GenerateBlueprintRequest,
    GenerateScriptRequest,
    GenerateShotKeyframesRequest,
    GenerateStoryAssetsRequest,
    GenerateThreeViewsRequest,
    RewriteShotRequest,
    StartRenderRequest,
    UpdateProductRequest,
    UpdateShotsRequest,
)
from .service import EcommerceService
from .storage import EcommerceStorage

router = APIRouter(tags=["ecommerce"])

_storage = EcommerceStorage()
_service = EcommerceService(_storage)


def get_capabilities():
    return _service.get_capabilities()


def list_projects():
    return _storage.list_projects()


def get_project(project_id: str):
    proj = _storage.get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Ecommerce project not found")
    return proj


def create_project_from_link(request: CreateProjectFromLinkRequest):
    return _service.create_project_from_link(request)


def update_project(project_id: str, request: UpdateProductRequest):
    try:
        return _service.update_project(project_id, request)
    except KeyError:
        raise HTTPException(status_code=404, detail="Ecommerce project not found")


async def upload_product_image(
    project_id: str,
    file: UploadFile = File(...),
    kind: str = Form("main"),
):
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Empty file uploaded")
    try:
        return _service.add_uploaded_image(
            project_id=project_id,
            image_kind="detail" if kind == "detail" else "main",
            filename=file.filename or "product.png",
            content=content,
        )
    except KeyError:
        raise HTTPException(status_code=404, detail="Ecommerce project not found")


def extract_selling_points(
    project_id: str,
    request: Optional[ExtractSellingPointsRequest] = None,
):
    try:
        return _service.extract_selling_points(project_id, request)
    except KeyError:
        raise HTTPException(status_code=404, detail="Ecommerce project not found")


def generate_three_views(
    project_id: str,
    request: Optional[GenerateThreeViewsRequest] = None,
):
    try:
        return _service.generate_three_views(project_id, request)
    except KeyError:
        raise HTTPException(status_code=404, detail="Ecommerce project not found")


def generate_script(
    project_id: str,
    request: Optional[GenerateScriptRequest] = None,
):
    try:
        return _service.generate_script(project_id, request)
    except KeyError:
        raise HTTPException(status_code=404, detail="Ecommerce project not found")


def generate_blueprint(
    project_id: str,
    request: Optional[GenerateBlueprintRequest] = None,
):
    try:
        return _service.generate_blueprint(project_id, request)
    except KeyError:
        raise HTTPException(status_code=404, detail="Ecommerce project not found")


def generate_story_assets(
    project_id: str,
    request: Optional[GenerateStoryAssetsRequest] = None,
):
    try:
        return _service.generate_story_assets(project_id, request)
    except KeyError:
        raise HTTPException(status_code=404, detail="Ecommerce project not found")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


def rewrite_shot(
    project_id: str,
    shot_index: int,
    request: RewriteShotRequest,
):
    try:
        return _service.rewrite_shot(project_id, shot_index, request)
    except KeyError:
        raise HTTPException(status_code=404, detail="Ecommerce project or shot not found")


def generate_shot_keyframes(
    project_id: str,
    request: Optional[GenerateShotKeyframesRequest] = None,
):
    try:
        return _service.generate_shot_keyframes(project_id, request)
    except KeyError:
        raise HTTPException(status_code=404, detail="Ecommerce project not found")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


def update_shots(project_id: str, request: UpdateShotsRequest):
    try:
        return _service.update_shots(project_id, request.shots, script_locked=request.script_locked)
    except KeyError:
        raise HTTPException(status_code=404, detail="Ecommerce project not found")


def start_render(
    project_id: str,
    background_tasks: BackgroundTasks,
    request: Optional[StartRenderRequest] = None,
):
    try:
        proj = _service.queue_render(project_id, request)
    except KeyError:
        raise HTTPException(status_code=404, detail="Ecommerce project not found")
    background_tasks.add_task(_service.process_render, project_id, request)
    return proj


def get_render_status(project_id: str):
    proj = _storage.get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Ecommerce project not found")
    return {
        "id": proj.id,
        "render_status": proj.render_status,
        "render_progress": proj.render_progress,
        "render_message": proj.render_message,
        "render_error": proj.render_error,
        "final_video_path": proj.final_video_path,
        "jianying_draft_path": proj.jianying_draft_path,
        "shots": proj.shots,
    }


class PlatformLoginRequest(BaseModel):
    platform: Literal["douyin", "xiaohongshu", "kuaishou"] = "douyin"


class PlatformCookieRequest(BaseModel):
    platform: Literal["douyin", "xiaohongshu", "kuaishou"] = "douyin"
    cookie: str = ""


def get_platform_auth():
    return _service.get_platform_auth_status()


def open_platform_login(request: PlatformLoginRequest):
    try:
        return _service.open_platform_login(request.platform)
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


def save_platform_cookie(request: PlatformCookieRequest):
    return _service.set_platform_cookie(request.platform, request.cookie)


def reparse_project(project_id: str):
    try:
        return _service.reparse_project(project_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Ecommerce project not found")


def delete_project(project_id: str):
    if not _service.delete_project(project_id):
        raise HTTPException(status_code=404, detail="Ecommerce project not found")
    return {"ok": True}


router.add_api_route("/capabilities", get_capabilities, methods=["GET"])
router.add_api_route("/platform-auth/status", get_platform_auth, methods=["GET"])
router.add_api_route("/platform-auth/open-login", open_platform_login, methods=["POST"])
router.add_api_route("/platform-auth/cookies", save_platform_cookie, methods=["POST"])
router.add_api_route("/projects", list_projects, methods=["GET"])
router.add_api_route("/projects/from-link", create_project_from_link, methods=["POST"])
router.add_api_route("/projects/{project_id}", get_project, methods=["GET"])
router.add_api_route("/projects/{project_id}", update_project, methods=["PATCH"])
router.add_api_route("/projects/{project_id}/reparse", reparse_project, methods=["POST"])
router.add_api_route("/projects/{project_id}", delete_project, methods=["DELETE"])
router.add_api_route("/projects/{project_id}/images", upload_product_image, methods=["POST"])
router.add_api_route("/projects/{project_id}/extract", extract_selling_points, methods=["POST"])
router.add_api_route("/projects/{project_id}/three-views", generate_three_views, methods=["POST"])
router.add_api_route("/projects/{project_id}/blueprint/ai-generate", generate_blueprint, methods=["POST"])
router.add_api_route("/projects/{project_id}/blueprint/assets/generate", generate_story_assets, methods=["POST"])
router.add_api_route("/projects/{project_id}/script", generate_script, methods=["POST"])
router.add_api_route("/projects/{project_id}/shots", update_shots, methods=["PUT"])
router.add_api_route("/projects/{project_id}/shots/{shot_index}/ai-rewrite", rewrite_shot, methods=["POST"])
router.add_api_route("/projects/{project_id}/shots/keyframes", generate_shot_keyframes, methods=["POST"])
router.add_api_route("/projects/{project_id}/render", start_render, methods=["POST"])
router.add_api_route("/projects/{project_id}/render-status", get_render_status, methods=["GET"])
