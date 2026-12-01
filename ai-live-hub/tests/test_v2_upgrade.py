# -*- coding: utf-8 -*-
import asyncio
import json
import sqlite3
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

HUB_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = HUB_DIR.parent
sys.path.insert(0, str(HUB_DIR))
sys.path.insert(0, str(ROOT_DIR))

from core.asset_unifier import AssetUnifier
from core.viewer_memory import ViewerMemoryStore
from routers import v2_director


def _studio_app():
    app = FastAPI()
    v2_director.register_v2_routes(app)
    return app


def test_v2_action_adapts_to_existing_action_ids(monkeypatch):
    import server

    calls = []

    async def fake_broadcast(rule, user, gift_item, gift_num):
        calls.append(rule["id"])
        return {"label": rule["label"], "video_url": ""}

    async def quiet_log(*args, **kwargs):
        return None

    monkeypatch.setattr(server, "broadcast_play_action", fake_broadcast)
    monkeypatch.setattr(server.state, "add_log", quiet_log)
    with TestClient(_studio_app()) as client:
        for action_id in ("heart", "wave", "thumbsup"):
            response = client.post(
                "/api/v2/director/action",
                json={"action": f"act_{action_id}"},
            )
            assert response.status_code == 200
            assert response.json()["action_id"] == action_id
        invalid = client.post("/api/v2/director/action", json={"action": "act_not_real"})
        assert invalid.status_code == 400
    assert calls == ["heart", "wave", "thumbsup"]


def test_v2_chat_reuses_existing_danmaku_queue(monkeypatch, tmp_path):
    import server

    async def quiet(*args, **kwargs):
        return None

    store = ViewerMemoryStore(tmp_path / "memory.db")
    monkeypatch.setattr(v2_director, "_get_memory_store", lambda: store)
    monkeypatch.setattr(v2_director, "_purge_if_due", lambda _store: None)
    monkeypatch.setattr(server.state, "add_log", quiet)
    monkeypatch.setattr(server.state, "broadcast", quiet)
    monkeypatch.setattr(server.prof_mgr, "active_key", "douyin")
    server.state.normal_queue.clear()

    with TestClient(_studio_app()) as client:
        response = client.post(
            "/api/v2/director/chat",
            json={
                "platform": "douyin",
                "user_id": "test-user",
                "nickname": "测试观众",
                "event_type": "danmaku",
                "content": "AI 是怎么学习的？",
            },
        )
    assert response.status_code == 200
    assert response.json()["hub_result"]["msg"] == "queued"
    assert server.state.normal_queue[-1]["text"] == "AI 是怎么学习的？"
    assert store.get_viewer("douyin", "test-user").message_count == 1
    server.state.normal_queue.clear()


def test_obs_preset_maps_to_existing_manager_and_known_sources(monkeypatch, tmp_path):
    import profile_manager
    import server
    from core.obs_auto_sync import PLATFORM_PRESETS

    for preset in PLATFORM_PRESETS.values():
        assert profile_manager.OBS_SCENE_MAP[preset.obs_scene][0] == preset.obs_profile
        assert profile_manager.OBS_PROFILE_DIMS[preset.obs_profile] == (
            preset.width, preset.height,
        )

    calls = []

    def fake_sync(profile, scene):
        calls.append((profile, scene))
        return "OBS: profile unchanged while streaming; scene synchronized"

    async def quiet_log(*args, **kwargs):
        return None

    monkeypatch.setattr(server.prof_mgr, "sync_obs_blocking", fake_sync)
    monkeypatch.setattr(server.state, "add_log", quiet_log)
    with TestClient(_studio_app()) as client:
        response = client.post(
            "/api/v2/obs/apply_preset",
            json={"preset_key": "tiktok_landscape"},
        )
    assert response.status_code == 200
    assert calls == [("TikTok_1280x720", "TikTok横屏")]

    profiles = tmp_path / "profiles.json"
    profiles.write_text(json.dumps({
        "active_profile": "douyin",
        "obs_ws": {"enabled": True, "host": "127.0.0.1", "port": 4455, "password": ""},
        "profiles": {"douyin": {}},
    }), encoding="utf-8")
    manager = profile_manager.SinglePlatformManager(
        profiles, tmp_path / "state.json", tmp_path, tmp_path / "logs"
    )

    class FakeObs:
        profile_changes = []
        scene_changes = []
        input_settings = []

        def __init__(self, **kwargs):
            pass

        def get_stream_status(self):
            return SimpleNamespace(output_active=True)

        def get_scene_collection_list(self):
            return SimpleNamespace(
                scene_collections=["AI_Live_Hub_Ultralight"],
                current_scene_collection_name="AI_Live_Hub_Ultralight",
            )

        def get_profile_list(self):
            return SimpleNamespace(profiles=["TikTok_1280x720"], current_profile_name="Old")

        def set_current_profile(self, profile):
            self.profile_changes.append(profile)

        def get_scene_list(self):
            return SimpleNamespace(
                scenes=[{"sceneName": "TikTok横屏"}],
                current_program_scene_name="TikTok竖屏",
            )

        def set_current_program_scene(self, scene):
            self.scene_changes.append(scene)

        def get_input_list(self):
            return SimpleNamespace(inputs=[{"inputKind": "browser_source", "inputName": "数字人舞台"}])

        def set_input_audio_monitor_type(self, *args):
            pass

        def get_input_mute(self, *args):
            return SimpleNamespace(input_muted=False)

        def get_input_volume(self, *args):
            return SimpleNamespace(input_volume_mul=1.0)

        def set_input_settings(self, name, settings, overlay=True):
            self.input_settings.append((name, settings, overlay))

        def get_scene_item_id(self, *args):
            return SimpleNamespace(scene_item_id=7)

        def set_scene_item_transform(self, *args):
            pass

        def disconnect(self):
            pass

    monkeypatch.setattr(profile_manager.socket, "create_connection", lambda *a, **k: SimpleNamespace(close=lambda: None))
    monkeypatch.setitem(sys.modules, "obsws_python", SimpleNamespace(ReqClient=FakeObs))
    message = manager.sync_obs_blocking("TikTok_1280x720", "TikTok横屏")
    assert "正在推流，未切换配置文件" in message
    assert FakeObs.profile_changes == []
    assert FakeObs.scene_changes == ["TikTok横屏"]
    assert FakeObs.input_settings[0][0] == "数字人舞台"
    assert FakeObs.input_settings[0][1]["width"] == 1280
    assert FakeObs.input_settings[0][1]["height"] == 720


def test_upload_path_size_overwrite_and_atomic_save(monkeypatch, tmp_path):
    import server

    asset_unifier = AssetUnifier(tmp_path)
    asset_unifier.kb_dir.mkdir(parents=True)
    monkeypatch.setattr(v2_director, "asset_unifier", asset_unifier)
    monkeypatch.setattr(server.kb_engine, "kb_dir", asset_unifier.kb_dir)
    imported = []

    async def fake_import(**kwargs):
        imported.append(kwargs["confirm_overwrite"])
        return {"code": 0, "docs": ["sample.md"]}

    monkeypatch.setattr(server, "api_kb_upload", fake_import)
    with TestClient(_studio_app()) as client:
        escaped = client.post(
            "/api/v2/assets/upload",
            files={"file": ("..\\outside.md", b"# x")},
        )
        assert escaped.status_code == 400

        too_large = client.post(
            "/api/v2/assets/upload",
            files={"file": ("large.md", b"x" * (server.MAX_IMPORT_BYTES + 1))},
        )
        assert too_large.status_code == 413

        (asset_unifier.kb_dir / "sample.md").write_text("old", encoding="utf-8")
        conflict = client.post(
            "/api/v2/assets/upload",
            files={"file": ("sample.md", b"# updated")},
        )
        assert conflict.status_code == 409
        assert (asset_unifier.kb_dir / "sample.md").read_text(encoding="utf-8") == "old"

        confirmed = client.post(
            "/api/v2/assets/upload",
            data={"confirm_overwrite": "true"},
            files={"file": ("sample.md", b"# updated")},
        )
        assert confirmed.status_code == 200
        assert confirmed.json()["saved_path"].endswith("sample.md")
    assert imported == [True]
    with pytest.raises(ValueError):
        asset_unifier.kb_target_path("escape.md", "..\\..\\outside")


def test_asset_helper_is_read_only_until_write_and_upload_is_atomic(tmp_path):
    assets = AssetUnifier(tmp_path)
    assets.kb_dir.mkdir(parents=True)
    assert assets.build_manifest() == {
        "kb_docs": [], "bg_videos": [], "avatar_actions": {},
    }
    assert not assets.manifest_path.exists()

    saved = assets.route_uploaded_file("lesson.md", b"first")
    target = tmp_path / saved["saved_path"]
    assert target.read_bytes() == b"first"
    with pytest.raises(FileExistsError):
        assets.route_uploaded_file("lesson.md", b"second")
    assets.route_uploaded_file("lesson.md", b"second", confirm_overwrite=True)
    assert target.read_bytes() == b"second"
    with pytest.raises(ValueError, match="超过"):
        assets.route_uploaded_file("large.md", b"12345", max_upload_bytes=4)
    with pytest.raises(ValueError, match="知识库"):
        assets.route_uploaded_file("bg.mp4", b"video", category="bg")

    written = assets.write_manifest()
    assert written.is_file()
    assert json.loads(written.read_text(encoding="utf-8"))["kb_docs"] == ["lesson.md"]


def test_viewer_memory_retention_delete_and_clear(tmp_path):
    store = ViewerMemoryStore(tmp_path / "memory.db", retention_days=1)
    profile = store.upsert_viewer(
        "douyin", "u1", "观众A", is_enter=True, is_message=True, topic="AI"
    )
    assert profile.message_count == 1
    store.log_interaction("s1", "douyin", "u1", "观众A", "danmaku", content="问题")
    with sqlite3.connect(store.db_path) as conn:
        old = time.time() - 3 * 24 * 60 * 60
        conn.execute("UPDATE viewers SET last_seen = ?", (old,))
        conn.execute("UPDATE interactions SET created_at = ?", (old,))
    purged = store.purge_expired()
    assert purged == {"interactions_deleted": 1, "viewers_deleted": 1}
    assert store.get_viewer("douyin", "u1") is None

    store.upsert_viewer("bilibili", "u2", "观众B", is_message=True)
    store.log_interaction("s2", "bilibili", "u2", "观众B", "danmaku")
    assert store.delete_viewer("bilibili", "u2") == {
        "interactions_deleted": 1, "viewers_deleted": 1,
    }
    store.upsert_viewer("youtube", "u3", "观众C")
    store.log_interaction("s3", "youtube", "u3", "观众C", "enter")
    assert store.clear() == {"interactions_deleted": 1, "viewers_deleted": 1}


def test_viewer_memory_routes_offload_database_calls(monkeypatch):
    class SlowStore:
        def list_top_viewers(self, limit):
            time.sleep(0.15)
            return []

    monkeypatch.setattr(v2_director, "_get_memory_store", lambda: SlowStore())
    monkeypatch.setattr(v2_director, "_purge_if_due", lambda _store: None)

    async def run():
        ticked = False

        async def tick():
            nonlocal ticked
            await asyncio.sleep(0.02)
            ticked = True

        await asyncio.gather(v2_director._store_call("list_top_viewers", limit=1), tick())
        return ticked

    assert asyncio.run(run()) is True


def test_viewer_memory_delete_and_purge_routes(monkeypatch, tmp_path):
    store = ViewerMemoryStore(tmp_path / "memory.db")
    store.upsert_viewer("douyin", "u1", "观众A")
    monkeypatch.setattr(v2_director, "_get_memory_store", lambda: store)
    monkeypatch.setattr(v2_director, "_purge_if_due", lambda _store: None)
    with TestClient(_studio_app()) as client:
        assert len(client.get("/api/v2/memory/viewers").json()["viewers"]) == 1
        deleted = client.delete(
            "/api/v2/memory/viewers",
            params={"platform": "douyin", "user_id": "u1"},
        )
        assert deleted.status_code == 200 and deleted.json()["viewers_deleted"] == 1
        store.upsert_viewer("bilibili", "u2", "观众B")
        cleared = client.delete("/api/v2/memory")
        assert cleared.status_code == 200 and cleared.json()["viewers_deleted"] == 1
        assert client.post("/api/v2/memory/purge").status_code == 200


def test_migration_script_is_read_only_by_default_and_explicit_for_writes(monkeypatch, tmp_path):
    import importlib.util

    script = ROOT_DIR / "scripts" / "migrate_v2.py"
    spec = importlib.util.spec_from_file_location("migrate_v2_test", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    project = tmp_path / "project"
    (project / "ai-live-hub").mkdir(parents=True)
    env_local = project / "env.local.bat"
    env_local.write_text("@echo off\r\n", encoding="utf-8")
    monkeypatch.setattr(module, "PROJECT_ROOT", project)
    monkeypatch.setattr(module, "HUB_DIR", project / "ai-live-hub")
    monkeypatch.setattr(module, "ENV_LOCAL", env_local)

    monkeypatch.setattr(sys, "argv", ["migrate_v2.py"])
    assert module.main() == 0
    manifest_path = project / "ai-live-hub" / "assets_manifest.json"
    assert not manifest_path.exists()

    monkeypatch.setattr(sys, "argv", ["migrate_v2.py", "--build-manifest"])
    assert module.main() == 0
    assert manifest_path.is_file()
    (module.HUB_DIR / "static").mkdir()
    (module.HUB_DIR / "static" / "studio_v2.html").write_text("studio", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["migrate_v2.py", "--mount-studio"])
    assert module.main() == 0
    assert 'set "UL_ENABLE_STUDIO_V2=1"' in env_local.read_text(encoding="utf-8")


def test_studio_mount_is_opt_in_for_server_process():
    code = (
        "import server; "
        "paths=[getattr(route,'path','') for route in server.app.routes]; "
        "assert ('/studio' in paths) == ( __import__('os').environ.get('UL_ENABLE_STUDIO_V2') == '1' )"
    )
    env = dict(__import__("os").environ)
    env.pop("UL_ENABLE_STUDIO_V2", None)
    subprocess.run([sys.executable, "-c", code], cwd=HUB_DIR, env=env, check=True, capture_output=True, text=True)
    env["UL_ENABLE_STUDIO_V2"] = "1"
    subprocess.run([sys.executable, "-c", code], cwd=HUB_DIR, env=env, check=True, capture_output=True, text=True)


def test_studio_mount_and_explicit_failure(monkeypatch, tmp_path):
    app = _studio_app()
    with TestClient(app) as client:
        page = client.get("/studio")
        assert page.status_code == 200
        assert "V2 Studio" in page.text
        assert "/api/v2/director/action" in app.openapi()["paths"]

    broken = FastAPI()
    monkeypatch.setattr(v2_director, "STATIC_DIR", tmp_path)
    with pytest.raises(FileNotFoundError, match="V2 Studio page not found"):
        v2_director.register_v2_routes(broken)
    assert "/studio" not in broken.openapi()["paths"]
