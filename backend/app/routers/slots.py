from __future__ import annotations

import asyncio

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel

from ..file_guard import ForbiddenPathError
from ..runtime import runtime
from ..schemas import (
    CommitEpisodeRequest,
    LoadSlotRequest,
    SaveSlotRequest,
    UpdateHandoffRequest,
)

router = APIRouter(prefix="/api", tags=["slots_episodes"])


class NewGameRequest(BaseModel):
    mode: str = "new_branch"
    branch_name: str | None = None


@router.post("/episode/compact")
async def compact_episode():
    """Generate EpisodeSummary draft without mutating active session (Section 5.2)."""
    runtime.ensure_current()
    if not runtime.archive_exists():
        raise HTTPException(status_code=400, detail="档案根目录不存在")
    llm = runtime.get_llm()
    try:
        summary = await runtime.episodes.generate_compaction_draft(llm)
        return {"ok": True, "summary": summary.model_dump()}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/episode/commit")
async def commit_episode(req: CommitEpisodeRequest):
    runtime.ensure_current()
    if not runtime.archive_exists():
        raise HTTPException(status_code=400, detail="档案根目录不存在")
    res = runtime.episodes.commit_episode_reset(req.summary, runtime.config.settings.episode)
    return {"ok": True, **res}


@router.put("/handoff")
async def update_handoff(req: UpdateHandoffRequest):
    runtime.ensure_current()
    active = runtime.slots.get_active()
    cur_summary, cur_tails = runtime.slots.get_handoff(active.branch_id)
    if req.ep_summary is not None:
        runtime.slots.save_handoff(active.branch_id, req.ep_summary, cur_tails)
    if req.volumes is not None:
        runtime.slots.save_volumes(active.branch_id, req.volumes)
    return {"ok": True}


@router.get("/slots")
async def list_slots(
    branch_id: str | None = Query(default=None),
    all: bool = Query(default=False),
):
    runtime.ensure_current()

    def _collect():
        active = runtime.slots.get_active()
        if all:
            branches = runtime.slots.list_branches()
            all_slots = []
            for b in branches:
                all_slots.extend(runtime.slots.list_slots(b.branch_id))
            all_slots.sort(key=lambda s: s.created_at, reverse=True)
            return {
                "branch_id": active.branch_id,
                "branches": [b.model_dump() for b in branches],
                "slots": [s.model_dump() for s in all_slots],
            }
        bid = branch_id or active.branch_id
        return {"branch_id": bid, "slots": [s.model_dump() for s in runtime.slots.list_slots(bid)]}

    return await asyncio.to_thread(_collect)


@router.post("/slots/save")
async def save_slot(req: SaveSlotRequest):
    runtime.ensure_current()
    if not runtime.archive_exists():
        raise HTTPException(status_code=400, detail="档案根目录不存在")
    try:
        meta = runtime.slots.create_slot_snapshot(
            slot_id=req.slot_id,
            slot_type="manual",
            label=req.label,
            note=req.note,
        )
        return {"ok": True, "slot": meta.model_dump()}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/slots/new-game")
async def new_game(req: NewGameRequest):
    runtime.ensure_current()
    if not runtime.archive_exists():
        raise HTTPException(status_code=400, detail="档案根目录不存在")
    mode = "reset_current" if req.mode == "reset_current" else "new_branch"
    res = await asyncio.to_thread(
        runtime.slots.start_new_game, mode=mode, branch_name=req.branch_name
    )
    cleared_tasks = runtime.task_runner.clear(cancel_running=True)
    return {"ok": True, "cleared_tasks": cleared_tasks, **res}


@router.post("/slots/{slot_id}/load")
async def load_slot(slot_id: str, req: LoadSlotRequest):
    runtime.ensure_current()
    try:
        res = await asyncio.to_thread(
            runtime.slots.load_slot,
            slot_id,
            mode=req.mode,
            branch_name=req.branch_name,
            branch_id=req.branch_id,
        )
        return {"ok": True, **res}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/slots/{slot_id}")
async def delete_slot(
    slot_id: str,
    branch_id: str | None = Query(default=None),
    force: bool = Query(default=False),
):
    runtime.ensure_current()
    try:
        runtime.slots.delete_slot(slot_id, branch_id=branch_id, force=force)
        return {"ok": True, "deleted": slot_id}
    except ForbiddenPathError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/branches")
async def list_branches():
    runtime.ensure_current()
    active = runtime.slots.get_active()
    return {
        "active_branch_id": active.branch_id,
        "branches": [b.model_dump() for b in runtime.slots.list_branches()],
    }


@router.post("/branches/{branch_id}/switch")
async def switch_branch(branch_id: str):
    runtime.ensure_current()
    try:
        active = await asyncio.to_thread(runtime.slots.switch_branch, branch_id)
        return {"ok": True, "active": active.model_dump()}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/branches/{branch_id}")
async def delete_branch(branch_id: str):
    runtime.ensure_current()
    try:
        res = await asyncio.to_thread(runtime.slots.delete_branch, branch_id)
        return {"ok": True, **res}
    except ForbiddenPathError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/export/branch")
async def export_branch(branch_id: str | None = Query(default=None)):
    runtime.ensure_current()
    try:
        data = runtime.slots.export_branch_zip(branch_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    bid = branch_id or runtime.slots.get_active().branch_id
    return Response(
        content=data,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="douluo_{bid}.zip"'},
    )


@router.post("/import/branch")
async def import_branch(file: UploadFile = File(...), name: str | None = Query(default=None)):
    runtime.ensure_current()
    content = await file.read()
    meta = runtime.slots.import_branch_zip(content, new_branch_name=name)
    return {"ok": True, "branch": meta.model_dump()}
