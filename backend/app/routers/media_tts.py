from __future__ import annotations

import re

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from ..runtime import runtime
from ..schemas import MediaRequest, MediaResult, TTSRequest, TriggerMediaRequest

router = APIRouter(prefix="/api", tags=["media_tts_tasks"])


@router.get("/media/health")
async def media_health():
    runtime.ensure_current()
    status = await runtime.get_media_provider().health_check()
    return status.model_dump()


@router.post("/media/trigger")
async def trigger_media(req: TriggerMediaRequest):
    """Async media generation trigger; returns status='disabled' when unconfigured."""
    runtime.ensure_current()
    media_cfg = runtime.config.settings.media
    if not media_cfg.enabled or media_cfg.provider_type == "noop":
        return MediaResult(status="disabled", message="出图/出片服务未配置").model_dump()

    provider = runtime.get_media_provider()
    active = runtime.slots.get_active() if runtime.archive_exists() else None
    branch_id = active.branch_id if active else "main"
    session_id = active.session_id if active else ""
    episode = active.episode if active else 1
    target_msg_id = req.msg_id or (active.last_msg_id if active else None)

    m_req = MediaRequest(
        kind=req.kind,
        characters=req.characters,
        scene_summary=req.scene_summary or ("" if req.prompt_hint else "当前剧情场景"),
        prompt_hint=req.prompt_hint,
        extra={
            "branch_id": branch_id,
            "rel_dir": f"影像/剧情图/{branch_id}",
            "file_prefix": f"ep_{episode:02d}_manual",
        },
    )
    if req.kind == "short_video":
        res = await provider.generate_video(m_req)
        if res.status == "disabled":
            return res.model_dump()

    task = runtime.task_runner.submit(
        kind="media",
        label=f"{'出片' if req.kind == 'short_video' else '出图'} · {req.kind}",
        coro_fn=lambda: _run_media(provider, m_req, branch_id, session_id, target_msg_id),
    )
    return {"status": "queued", "task": task.model_dump(), "message": "已加入后台媒体队列"}


async def _run_media(
    provider,
    req: MediaRequest,
    branch_id: str = "",
    session_id: str = "",
    msg_id: str | None = None,
):
    res = await (provider.generate_video(req) if req.kind == "short_video" else provider.generate_image(req))
    payload = res.model_dump()
    if res.status == "done" and branch_id and session_id and runtime.archive_exists():
        runtime.slots.attach_media_to_message(branch_id, session_id, msg_id, payload)
    return payload


@router.post("/tts/speak")
async def tts_speak(req: TTSRequest):
    runtime.ensure_current()
    provider = runtime.get_tts_provider()
    result = await provider.synthesize(req)
    return result.model_dump()


@router.get("/tts/voices")
async def tts_voices():
    runtime.ensure_current()
    voices = await runtime.get_tts_provider().list_voices()
    return {"voices": [v.model_dump() for v in voices]}


@router.get("/tts/cache/{cache_id}")
async def tts_cache_file(cache_id: str):
    runtime.ensure_current()
    if not re.match(r"^[a-zA-Z0-9_\-]+$", cache_id):
        raise HTTPException(status_code=400, detail="非法的缓存 ID")
    cache_dir = (runtime.guard.root / "_webui_data" / "cache" / "tts").resolve()
    for ext in (".mp3", ".wav", ".ogg", ".m4a"):
        cand = (cache_dir / f"{cache_id}{ext}").resolve()
        if cand.is_file() and cand.parent == cache_dir:
            return FileResponse(cand)
    raise HTTPException(status_code=404, detail="配音缓存不存在")


@router.get("/tasks")
async def list_tasks():
    return {"tasks": [t.model_dump() for t in runtime.task_runner.list_tasks()]}


@router.post("/tasks/{task_id}/cancel")
async def cancel_task(task_id: str):
    info = runtime.task_runner.cancel(task_id)
    if not info:
        raise HTTPException(status_code=404, detail="任务不存在")
    return {"ok": True, "task": info.model_dump()}


@router.post("/tasks/clear")
async def clear_tasks():
    cleared = runtime.task_runner.clear(cancel_running=True)
    return {"ok": True, "cleared": cleared}
