# -*- coding: utf-8 -*-
"""Optional V2 Studio routes that adapt to the existing Hub APIs."""
from __future__ import annotations

import asyncio
import json
import os
import threading
import time
import uuid
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from fastapi import APIRouter, FastAPI, File, Form, HTTPException, Query, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from starlette.datastructures import UploadFile as StarletteUploadFile

from core.asset_unifier import AssetUnifier
from core.obs_auto_sync import PLATFORM_PRESETS, preset_payload
from core.platform_plugins import LiveEvent, MockPlatformAdapter, PlatformHub
from core.viewer_memory import ViewerMemoryStore

HUB_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = HUB_DIR.parent
STATIC_DIR = HUB_DIR / "static"
SESSION_ID = f"live_{time.strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
RETENTION_DAYS = max(1, int(os.environ.get("UL_VIEWER_MEMORY_RETENTION_DAYS", "180")))

asset_unifier = AssetUnifier(PROJECT_ROOT)
platform_hub = PlatformHub()
_memory_store: Optional[ViewerMemoryStore] = None
_memory_store_lock = threading.Lock()
_last_memory_purge = 0.0
_memory_purge_lock = threading.Lock()


def _get_memory_store() -> ViewerMemoryStore:
    global _memory_store
    with _memory_store_lock:
        if _memory_store is None:
            _memory_store = ViewerMemoryStore(
                HUB_DIR / "data" / "viewer_memory.db",
                retention_days=RETENTION_DAYS,
            )
        return _memory_store


async def _store_call(method: str, *args: Any, **kwargs: Any) -> Any:
    store = await asyncio.to_thread(_get_memory_store)
    if method != "purge_expired":
        await asyncio.to_thread(_purge_if_due, store)
    return await asyncio.to_thread(getattr(store, method), *args, **kwargs)


def _purge_if_due(store: ViewerMemoryStore) -> None:
    global _last_memory_purge
    with _memory_purge_lock:
        now = time.time()
        if now - _last_memory_purge >= 3600:
            store.purge_expired(RETENTION_DAYS)
            _last_memory_purge = now


class StudioWSManager:
    """Broadcast Studio events without changing the existing SSE event stream."""

    def __init__(self) -> None:
        self.clients: Set[WebSocket] = set()

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self.clients.add(ws)

    def disconnect(self, ws: WebSocket) -> None:
        self.clients.discard(ws)

    async def broadcast(self, payload: Dict[str, Any]) -> None:
        message = json.dumps(payload, ensure_ascii=False)
        dead: List[WebSocket] = []
        for ws in list(self.clients):
            try:
                await ws.send_text(message)
            except (WebSocketDisconnect, RuntimeError):
                dead.append(ws)
        for ws in dead:
            self.clients.discard(ws)


ws_manager = StudioWSManager()
router = APIRouter(prefix="/api/v2", tags=["Optional V2 Studio"])


class OBSPresetRequest(BaseModel):
    preset_key: str


class DirectorChatRequest(BaseModel):
    platform: str = "webui"
    user_id: str = "guest_01"
    nickname: str = "热心观众"
    event_type: str = "danmaku"
    content: str = ""
    gift_name: str = "礼物"
    gift_value: float = Field(default=0.0, ge=0.0)
    gift_num: int = Field(default=1, ge=1)


class ManualActionRequest(BaseModel):
    action: str


def _server_module():
    # Lazy import avoids a circular import while server.py is registering routes.
    import server
    return server


async def _handle_live_event(ev: LiveEvent) -> Dict[str, Any]:
    server = _server_module()
    event_type = ev.event_type.lower()
    if event_type not in {"danmaku", "gift", "enter"}:
        raise HTTPException(status_code=400, detail=f"不支持的事件类型: {event_type}")

    ingest_result: Dict[str, Any] = {"code": 0, "msg": "enter_recorded"}
    if event_type in {"danmaku", "gift"}:
        payload: Dict[str, Any] = {
            "platform": ev.platform,
            "user": ev.nickname,
            "text": ev.content,
            "kind": "gift" if event_type == "gift" else "chat",
        }
        if event_type == "gift":
            payload.update({
                "gift": ev.gift_value,
                "gift_item": ev.gift_name or "礼物",
                "gift_num": ev.gift_num,
            })
        ingest_result = await server.ingest_danmaku(payload)
        if ingest_result.get("code") != 0 or str(ingest_result.get("msg", "")).startswith("ignored_inactive_platform"):
            return {"type": "interaction_skipped", "event": ev.to_dict(), "hub_result": ingest_result}

    profile = await _store_call(
        "upsert_viewer",
        platform=ev.platform,
        user_id=ev.user_id,
        nickname=ev.nickname,
        is_enter=(event_type == "enter"),
        is_message=(event_type == "danmaku"),
        gift_value=ev.gift_value if event_type == "gift" else 0.0,
        topic=ev.content[:24] if ev.content else None,
    )
    await _store_call(
        "log_interaction",
        session_id=SESSION_ID,
        platform=ev.platform,
        user_id=ev.user_id,
        nickname=ev.nickname,
        event_type=event_type,
        content=ev.content,
        gift_value=ev.gift_value if event_type == "gift" else 0.0,
    )
    packet = {
        "type": "interaction",
        "session_id": SESSION_ID,
        "event": ev.to_dict(),
        "viewer": {
            "nickname": profile.nickname,
            "vip_level": profile.vip_level,
            "visit_count": profile.visit_count,
            "message_count": profile.message_count,
            "last_topics": profile.last_topics,
        },
        "hub_result": ingest_result,
        "status_text": "已交由现有 Hub 处理" if event_type != "enter" else "进房记录已保存",
    }
    await ws_manager.broadcast(packet)
    return packet


@router.get("/health/dashboard")
async def health_dashboard():
    """Delegate health checks to the existing Hub monitor."""
    server = _server_module()
    return await server.api_health_check()


@router.post("/obs/apply_preset")
async def obs_apply_preset(req: OBSPresetRequest):
    """Use existing SinglePlatformManager Profile/Scene/collection logic."""
    preset = PLATFORM_PRESETS.get(req.preset_key)
    if preset is None:
        raise HTTPException(status_code=400, detail=f"未知平台预设: {req.preset_key}")
    server = _server_module()
    obs_message = await asyncio.to_thread(
        server.prof_mgr.sync_obs_blocking,
        preset.obs_profile,
        preset.obs_scene,
    )
    server.prof_mgr.last_obs_msg = obs_message
    payload = {
        "ok": obs_message.startswith("OBS:") and "⚠" not in obs_message and "联动出错" not in obs_message,
        "preset": preset_payload(preset),
        "obs_msg": obs_message,
    }
    await server.state.add_log("info", f"[V2 Studio] {obs_message}")
    await ws_manager.broadcast({"type": "obs_preset_applied", "data": payload})
    return payload


@router.post("/director/action")
async def manual_action(req: ManualActionRequest):
    """Map V2 action labels to the existing action_id API; never fall back silently."""
    aliases = {
        "heart": "heart", "act_heart": "heart",
        "wave": "wave", "act_wave": "wave",
        "thumbsup": "thumbsup", "act_thumbsup": "thumbsup",
        "sunglasses": "sunglasses", "act_sunglasses": "sunglasses",
        "milktea": "milktea", "act_milktea": "milktea",
    }
    action_id = aliases.get(req.action.strip().lower())
    if action_id is None:
        raise HTTPException(status_code=400, detail=f"未知动作: {req.action}")
    result = await _server_module().api_play_action({"action_id": action_id, "speak": False})
    if result.get("code") != 0:
        raise HTTPException(status_code=502, detail=result.get("msg", "现有动作接口触发失败"))
    packet = {"type": "manual_action", "action_id": action_id, "result": result}
    await ws_manager.broadcast(packet)
    return packet


@router.post("/director/chat")
async def director_chat(req: DirectorChatRequest):
    event = LiveEvent(
        platform=req.platform,
        event_type=req.event_type,
        user_id=req.user_id,
        nickname=req.nickname,
        content=req.content,
        gift_name=req.gift_name,
        gift_value=req.gift_value,
        gift_num=req.gift_num,
    )
    return await _handle_live_event(event)


@router.post("/mock/toggle")
async def toggle_mock_danmaku(enable: bool = True):
    key = "mock_rehearsal"
    if enable:
        if not any(item["key"] == key for item in platform_hub.status()):
            platform_hub.register(
                key,
                MockPlatformAdapter("demo_room", _handle_live_event, interval_sec=5.0),
            )
        await platform_hub.start_adapter(key)
    else:
        await platform_hub.stop_adapter(key)
    return {"ok": True, "mock_running": enable}


@router.get("/memory/viewers")
async def list_viewers(limit: int = Query(default=30, ge=1, le=100)):
    return {"viewers": await _store_call("list_top_viewers", limit=limit)}


@router.delete("/memory/viewers")
async def delete_viewer(platform: str = Query(...), user_id: str = Query(...)):
    if not platform.strip() or not user_id.strip():
        raise HTTPException(status_code=400, detail="platform 和 user_id 不能为空")
    deleted = await _store_call("delete_viewer", platform, user_id)
    return {"ok": True, **deleted}


@router.delete("/memory")
async def clear_memory():
    return {"ok": True, **(await _store_call("clear"))}


@router.post("/memory/purge")
async def purge_memory():
    return {"ok": True, **(await _store_call("purge_expired", RETENTION_DAYS))}


@router.get("/analytics/report")
async def analytics_report(all_history: bool = False):
    return await _store_call(
        "generate_session_report",
        None if all_history else SESSION_ID,
    )


@router.get("/assets/manifest")
async def get_assets_manifest():
    return {
        "manifest": asset_unifier.build_manifest(),
        "duplicates": asset_unifier.scan_duplicates(),
    }


@router.post("/assets/upload")
async def upload_asset(
    file: UploadFile = File(...),
    category: str = Form("kb"),
    sub_folder: str = Form(""),
    confirm_overwrite: bool = Form(False),
):
    if category != "kb":
        raise HTTPException(
            status_code=400,
            detail="V2 上传仅接收知识库文档；背景和动作素材请使用现有 Hub 上传入口",
        )
    if sub_folder.strip():
        raise HTTPException(status_code=400, detail="当前知识库导入接口只支持知识库根目录")

    server = _server_module()
    max_bytes = server.MAX_IMPORT_BYTES
    filename = file.filename or ""
    try:
        asset_unifier.kb_target_path(filename)
        target = asset_unifier.kb_target_path(server._safe_doc_name(filename))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if target.resolve() != (server.kb_engine.kb_dir / target.name).resolve():
        raise HTTPException(status_code=400, detail="上传目录与当前 Hub 知识库目录不一致")
    if target.exists() and not confirm_overwrite:
        raise HTTPException(status_code=409, detail=f"同名文件已存在，确认覆盖后重试: {target.name}")

    raw = await file.read(max_bytes + 1)
    if len(raw) > max_bytes:
        raise HTTPException(status_code=413, detail=f"文件超过 {max_bytes} 字节")
    if not raw:
        raise HTTPException(status_code=400, detail="上传文件为空")

    upload = StarletteUploadFile(file=BytesIO(raw), filename=target.name, size=len(raw))
    result = await server.api_kb_upload(
        files=[upload],
        bind_platform="",
        confirm_overwrite=confirm_overwrite,
    )
    if result.get("code") != 0:
        raise HTTPException(status_code=400, detail=result.get("msg", "知识库导入失败"))
    payload = {"ok": True, "category": "kb", "saved_path": f"ai-live-hub/kb_data/{result['docs'][0]}"}
    await ws_manager.broadcast({"type": "asset_uploaded", "data": payload})
    return payload


@router.websocket("/ws/studio")
async def studio_websocket(ws: WebSocket):
    await ws_manager.connect(ws)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(ws)


def register_v2_routes(app: FastAPI) -> None:
    """Mount the optional Studio once; fail explicitly if its page is missing."""
    if getattr(app.state, "v2_studio_registered", False):
        return
    studio_file = STATIC_DIR / "studio_v2.html"
    if not studio_file.is_file():
        raise FileNotFoundError(f"V2 Studio page not found: {studio_file}")
    app.include_router(router)

    @app.get("/studio", include_in_schema=False)
    async def serve_studio_v2():
        return FileResponse(
            studio_file,
            headers={"Cache-Control": "no-cache, no-store, must-revalidate"},
        )

    app.state.v2_studio_registered = True
