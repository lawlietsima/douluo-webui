from __future__ import annotations

import uuid

from fastapi import APIRouter, HTTPException

from ..runtime import runtime
from ..schemas import InventoryItem, InventoryItemCreate, InventoryItemUpdate, StatePatch

router = APIRouter(prefix="/api/inventory", tags=["inventory"])


def _sync_if_needed(items: list[InventoryItem]) -> None:
    save_data = runtime.parser.parse_save_file()
    if save_data.get("has_inventory_section"):
        active = runtime.slots.get_active()
        hashes = runtime.parser.apply_patch_to_archive_files(
            StatePatch(turn_advance=0), active.total_turn, items
        )
        active.archive_hashes.update(hashes)
        runtime.slots.save_active(active)


@router.get("")
async def list_inventory():
    runtime.ensure_current()
    active = runtime.slots.get_active()
    items = runtime.slots.get_inventory(active.branch_id)
    return {"items": [i.model_dump() for i in items]}


@router.post("")
async def add_inventory_item(req: InventoryItemCreate):
    runtime.ensure_current()
    active = runtime.slots.get_active()
    items = runtime.slots.get_inventory(active.branch_id)
    item = InventoryItem(id=f"item_{uuid.uuid4().hex[:8]}", **req.model_dump())
    items.append(item)
    runtime.slots.save_inventory(active.branch_id, items)
    _sync_if_needed(items)
    return {"ok": True, "item": item.model_dump()}


@router.put("/{item_id}")
async def update_inventory_item(item_id: str, req: InventoryItemUpdate):
    runtime.ensure_current()
    active = runtime.slots.get_active()
    items = runtime.slots.get_inventory(active.branch_id)
    target = next((it for it in items if it.id == item_id), None)
    if not target:
        raise HTTPException(status_code=404, detail="物品不存在")
    for field, val in req.model_dump(exclude_none=True).items():
        setattr(target, field, val)
    runtime.slots.save_inventory(active.branch_id, items)
    _sync_if_needed(items)
    return {"ok": True, "item": target.model_dump()}


@router.delete("/{item_id}")
async def delete_inventory_item(item_id: str):
    runtime.ensure_current()
    active = runtime.slots.get_active()
    items = runtime.slots.get_inventory(active.branch_id)
    new_items = [it for it in items if it.id != item_id]
    if len(new_items) == len(items):
        raise HTTPException(status_code=404, detail="物品不存在")
    runtime.slots.save_inventory(active.branch_id, new_items)
    _sync_if_needed(new_items)
    return {"ok": True, "deleted": item_id}
