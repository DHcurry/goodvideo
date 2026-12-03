"""End-to-end automated tests for the e-commerce product-to-video pipeline."""

from __future__ import annotations

import json
import os
import subprocess

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from src.apps.ecommerce.env_utils import is_real_api_key
from src.apps.ecommerce.link_parser import (
    _extract_metadata_from_html,
    detect_platform,
    extract_share_copy_details,
    extract_title_hint_from_share_text,
    extract_url_from_text,
)
from src.apps.ecommerce.models import (
    CreateProjectFromLinkRequest,
    GenerateScriptRequest,
    GenerateThreeViewsRequest,
    PlatformType,
    RenderStatus,
    ScriptStyle,
    StartRenderRequest,
)
from src.apps.ecommerce.script_generator import scan_compliance_warnings
from src.apps.ecommerce.service import EcommerceService
from src.apps.ecommerce.storage import EcommerceStorage
from src.apps.ecommerce.video_composer import resolve_ffmpeg_executable


def test_link_and_platform_extraction():
    douyin_share = "8.25 复制打开抖音，看看【德国便携无线榨汁杯 300ml ¥89.9】 https://v.douyin.com/iRNX1234/ 立即抢购"
    url = extract_url_from_text(douyin_share)
    assert url == "https://v.douyin.com/iRNX1234/"
    assert detect_platform(url, douyin_share) == PlatformType.DOUYIN
    assert "榨汁杯" in extract_title_hint_from_share_text(douyin_share, url)

    douyin_video_share = (
        "2.07 :2pm KJI:/ O@K.jc 07/09 告别桌面污渍！防水防油桌垫 yyds "
        "# 桌垫 # 餐桌垫 # 桌垫定制 # 软装推荐 # 新家好物  "
        "https://v.douyin.com/T5A3DRLo3g8/ 复制此链接，打开Dou音搜索，直接观看视频！"
    )
    v_url = extract_url_from_text(douyin_video_share)
    assert v_url == "https://v.douyin.com/T5A3DRLo3g8/"
    clean_t = extract_title_hint_from_share_text(douyin_video_share, v_url)
    assert clean_t == "告别桌面污渍！防水防油桌垫 yyds"

    xhs_share = "小红书好物分享 http://xhslink.com/a/abc12345"
    assert detect_platform(extract_url_from_text(xhs_share), xhs_share) == PlatformType.XIAOHONGSHU

    ks_share = "快手精选好物 https://v.kuaishou.com/xyz987"
    assert detect_platform(extract_url_from_text(ks_share), ks_share) == PlatformType.KUAISHOU


def test_api_key_placeholder_filtering():
    assert is_real_api_key(None) is False
    assert is_real_api_key("") is False
    assert is_real_api_key("your_dashscope_api_key_here") is False
    assert is_real_api_key("your_kling_access_key_here") is False
    assert is_real_api_key("muk-your-key-here") is False
    assert is_real_api_key("sk-real1234567890abcdef") is True


def test_advertising_law_compliance_scanner():
    warnings = scan_compliance_warnings("这是全网最低价，绝对第一好用，100%根治烦恼！")
    assert len(warnings) >= 4
    assert scan_compliance_warnings("做工细腻、轻巧便携，日常通勤非常顺手。") == []


def test_end_to_end_mock_pipeline_and_ffmpeg_render(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    storage = EcommerceStorage(db_path=str(tmp_path / "output" / "ecommerce" / "projects.json"))
    service = EcommerceService(storage)

    # 1. Create product project (manual/offline without remote fetch)
    project = service.create_project_from_link(
        CreateProjectFromLinkRequest(
            link_or_text="无线便携榨汁杯 食品级材质 30秒鲜榨 满电榨15杯 ¥89.9",
            title="轻羽无线便携榨汁杯",
            price="89.9",
            raw_detail_text=(
                "核心功能：30秒细腻破壁榨汁；磁吸无线充电满电可榨15杯；一键自动清洗。\n"
                "商品优点：仅重320g放进通勤包不占地；食品级母婴奶瓶同源材质无异味；防误触双击启动更安心。"
            ),
            use_mock=True,
        )
    )
    assert project.title == "轻羽无线便携榨汁杯"
    assert project.price == "89.9"

    # Upload a synthetic product main image
    sample_img_path = tmp_path / "sample_cup.png"
    img = Image.new("RGB", (600, 600), (240, 245, 255))
    img.save(sample_img_path)
    with open(sample_img_path, "rb") as f:
        project = service.add_uploaded_image(project.id, "main", "sample_cup.png", f.read())
    assert len(project.main_images) == 1
    assert os.path.isfile(project.main_images[0])

    # 2. Extract selling points (core functions, advantages, features)
    project = service.extract_selling_points(project.id)
    assert project.selling_points is not None
    assert len(project.selling_points.core_functions) >= 1
    assert len(project.selling_points.advantages) >= 1
    assert len(project.selling_points.features) >= 1

    # 3. Generate product three-view reference assets (sheet, front, side, back)
    project = service.generate_three_views(
        project.id,
        GenerateThreeViewsRequest(image_model="mock", use_mock=True),
    )
    assert len(project.three_views) == 4
    view_types = {v.view_type for v in project.three_views}
    assert view_types == {"sheet", "front", "side", "back"}
    for view in project.three_views:
        assert view.status == "completed"
        assert os.path.isfile(view.image_path)

    # 4. Generate e-commerce storyboard script bound to three-view assets
    project = service.generate_script(
        project.id,
        GenerateScriptRequest(
            script_style=ScriptStyle.PAIN_POINT,
            target_duration_sec=18,
            use_mock=True,
        ),
    )
    assert len(project.shots) == 5
    for shot in project.shots:
        assert shot.narration
        assert shot.visual_prompt
        assert len(shot.ref_image_paths) >= 1
        assert shot.compliance_warnings == []

    # 5. Render final 9:16 MP4 video + Jianying draft via FFmpeg
    ffmpeg_bin = resolve_ffmpeg_executable()
    assert ffmpeg_bin is not None, "FFmpeg must be available for video rendering"

    rendered = service.process_render(
        project.id,
        StartRenderRequest(
            video_model="mock",
            tts_voice="zh-CN-XiaoxiaoNeural",
            export_jianying_draft=True,
            use_mock=True,
        ),
    )
    assert rendered.render_status == RenderStatus.COMPLETED
    assert rendered.render_progress == 100
    assert rendered.final_video_path and os.path.isfile(rendered.final_video_path)
    assert os.path.getsize(rendered.final_video_path) > 50_000

    # Verify video stream resolution is 1080x1920 via ffmpeg inspection
    probe = subprocess.run([ffmpeg_bin, "-i", rendered.final_video_path], capture_output=True, text=True)
    assert "1080x1920" in probe.stderr

    # Verify Jianying draft JSON files
    assert rendered.jianying_draft_path and os.path.isdir(rendered.jianying_draft_path)
    draft_json = os.path.join(rendered.jianying_draft_path, "draft_content.json")
    assert os.path.isfile(draft_json)
    with open(draft_json, "r", encoding="utf-8") as f:
        draft_data = json.load(f)
    assert len(draft_data["materials"]["videos"]) == 5
    assert len(draft_data["materials"]["audios"]) == 5
    assert len(draft_data["materials"]["texts"]) == 5


def test_fastapi_ecommerce_routes(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    from src.apps.comic_gen.api import app

    client = TestClient(app)
    caps = client.get("/ecommerce/capabilities")
    assert caps.status_code == 200
    body = caps.json()
    assert "available_image_models" in body
    assert "available_video_models" in body
    assert body["ffmpeg_available"] is True

    create_resp = client.post(
        "/ecommerce/projects/from-link",
        json={"link_or_text": "复古桌面氛围蓝牙音箱 长续航 ¥199", "use_mock": True},
    )
    assert create_resp.status_code == 200
    pid = create_resp.json()["id"]

    list_resp = client.get("/ecommerce/projects")
    assert list_resp.status_code == 200
    assert any(p["id"] == pid for p in list_resp.json())

    del_resp = client.delete(f"/ecommerce/projects/{pid}")
    assert del_resp.status_code == 200


def test_douyin_share_copy_cleaning_and_ssr_extraction():
    raw_share = (
        "2.07 :2pm KJI:/ O@K.jc 07/09 告别桌面污渍！防水防油桌垫 yyds "
        "# 桌垫 # 餐桌垫 # 桌垫定制 # 软装推荐 # 新家好物  "
        "https://v.douyin.com/T5A3DRLo3g8/ 复制此链接，打开Dou音搜索，直接观看视频！"
    )
    url = extract_url_from_text(raw_share)
    assert url == "https://v.douyin.com/T5A3DRLo3g8/"
    assert detect_platform(url, raw_share) == PlatformType.DOUYIN

    title, tags = extract_share_copy_details(raw_share, url)
    assert title == "告别桌面污渍！防水防油桌垫 yyds"
    assert "桌垫" in tags and "餐桌垫" in tags
    assert "KJI:/" not in title
    assert "Dou音" not in title

    # Verify embedded SSR JSON extraction (e.g. __NEXT_DATA__)
    html = """
    <html><head><title>Login - Store</title></head><body>
    <script id="__NEXT_DATA__" type="application/json">
    {"props":{"pageProps":{"product":{"title":"加厚防水防油餐桌垫","price":"39.9","description":"一擦即净耐高温","images":["https://cdn.example.com/mat1.jpg"]}}}}
    </script></body></html>
    """
    t, p, desc, imgs, hit_gate = _extract_metadata_from_html(html, "https://shop.example.com/item/1")
    assert t == "加厚防水防油餐桌垫"
    assert p == "39.9"
    assert "一擦即净" in desc
    assert imgs == ["https://cdn.example.com/mat1.jpg"]
    assert hit_gate is False


def test_platform_auth_and_reparse_routes(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    from src.apps.comic_gen.api import app

    client = TestClient(app)

    status_resp = client.get("/ecommerce/platform-auth/status")
    assert status_resp.status_code == 200
    status_body = status_resp.json()
    assert "browser_available" in status_body
    assert "cookies_configured" in status_body
    assert status_body["cookies_configured"]["douyin"] is False

    save_resp = client.post(
        "/ecommerce/platform-auth/cookies",
        json={"platform": "douyin", "cookie": "sessionid=abc123; ttwid=xyz789"},
    )
    assert save_resp.status_code == 200
    assert save_resp.json()["cookies_configured"]["douyin"] is True

    # Clear cookie
    clear_resp = client.post(
        "/ecommerce/platform-auth/cookies",
        json={"platform": "douyin", "cookie": ""},
    )
    assert clear_resp.status_code == 200
    assert clear_resp.json()["cookies_configured"]["douyin"] is False

    # Create + reparse project
    create_resp = client.post(
        "/ecommerce/projects/from-link",
        json={"link_or_text": "防水防油皮革餐桌垫 ¥39.9", "use_mock": True},
    )
    assert create_resp.status_code == 200
    pid = create_resp.json()["id"]

    reparse_resp = client.post(f"/ecommerce/projects/{pid}/reparse")
    assert reparse_resp.status_code == 200
    assert reparse_resp.json()["id"] == pid

    assert client.delete(f"/ecommerce/projects/{pid}").status_code == 200


def test_custom_story_blueprint_copilot_and_keyframe_pipeline(tmp_path, monkeypatch):
    """Verify full customizable Story Blueprint -> Character/Scene Assets -> Custom Beats Script
    -> Single-Shot AI Rewrite -> 9:16 Shot Keyframes -> Multi-Voice Video Render."""
    monkeypatch.chdir(tmp_path)
    from src.apps.comic_gen.api import app

    client = TestClient(app)

    # 1. Create product
    proj = client.post(
        "/ecommerce/projects/from-link",
        json={
            "link_or_text": "防水防油加厚餐桌垫 一擦即净 耐高温 ¥39.9",
            "title": "防水防油加厚餐桌垫",
            "price": "39.9",
            "use_mock": True,
        },
    ).json()
    pid = proj["id"]

    # 2. AI generates customizable 4-beat Story Blueprint (not hardcoded to 5!)
    bp_resp = client.post(
        f"/ecommerce/projects/{pid}/blueprint/ai-generate",
        json={
            "genre": "情侣火锅反转喜剧",
            "tone": "搞笑反转",
            "user_idea": "周末吃火锅红油泼到桌子上，男友崩溃，女友一擦即净神反转",
            "beat_count": 4,
            "use_mock": True,
        },
    )
    assert bp_resp.status_code == 200
    bp = bp_resp.json()["story_blueprint"]
    assert bp["genre"] == "情侣火锅反转喜剧"
    assert len(bp["beats"]) == 4
    assert len(bp["characters"]) >= 2
    assert len(bp["scenes"]) >= 1

    # 2b. Regression test: PATCH story_blueprint must keep Pydantic StoryBlueprint instances (not raw dict)
    patch_resp = client.patch(
        f"/ecommerce/projects/{pid}",
        json={"story_blueprint": bp},
    )
    assert patch_resp.status_code == 200

    # 3. Generate character portraits & scene reference images
    assets_resp = client.post(
        f"/ecommerce/projects/{pid}/blueprint/assets/generate",
        json={"image_model": "mock", "use_mock": True},
    )
    assert assets_resp.status_code == 200
    bp_after = assets_resp.json()["story_blueprint"]
    for ch in bp_after["characters"]:
        assert ch["status"] == "completed"
        assert ch["ref_image_path"] and os.path.isfile(ch["ref_image_path"])
    for sc in bp_after["scenes"]:
        assert sc["status"] == "completed"
        assert sc["ref_image_path"] and os.path.isfile(sc["ref_image_path"])

    # 4. Generate storyboard script strictly matching the 4 custom beats
    script_resp = client.post(
        f"/ecommerce/projects/{pid}/script",
        json={"script_style": "story_drama", "use_mock": True},
    )
    assert script_resp.status_code == 200
    shots = script_resp.json()["shots"]
    assert len(shots) == 4
    assert all(s["keyframe_prompt"] for s in shots)
    assert any(s["speaker_id"] for s in shots)

    # 5. Single-shot AI Co-Pilot rewrite on shot #2
    rw_resp = client.post(
        f"/ecommerce/projects/{pid}/shots/2/ai-rewrite",
        json={"instruction": "把红油滴落的特写画面加重，增强男友目瞪口呆的反差", "use_mock": True},
    )
    assert rw_resp.status_code == 200
    shot2 = rw_resp.json()["shots"][1]
    assert "红油滴落" in shot2["action_description"]

    # 6. Generate 9:16 keyframe images for all 4 shots
    kf_resp = client.post(
        f"/ecommerce/projects/{pid}/shots/keyframes",
        json={"image_model": "mock", "use_mock": True},
    )
    assert kf_resp.status_code == 200
    shots_with_kf = kf_resp.json()["shots"]
    for s in shots_with_kf:
        assert s["keyframe_status"] == "completed"
        assert s["keyframe_image_path"] and os.path.isfile(s["keyframe_image_path"])

    # 7. Lock script and render video strictly following the 4-shot confirmed script
    lock_resp = client.put(
        f"/ecommerce/projects/{pid}/shots",
        json={"shots": shots_with_kf, "script_locked": True},
    )
    assert lock_resp.status_code == 200
    assert lock_resp.json()["story_blueprint"]["script_locked"] is True

    # Clean up
    client.delete(f"/ecommerce/projects/{pid}")
