from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel

from ..providers.llm_adapter import LLMAdapter
from ..runtime import runtime
from ..schemas import TestLLMRequest

router = APIRouter(prefix="/api/settings", tags=["settings"])


class DiscoverModelsRequest(BaseModel):
    target: str = "main"
    base_url: str = ""
    api_key: str = ""


@router.get("")
async def get_settings():
    runtime.ensure_current()
    data = runtime.config.get_masked_dict()
    root = Path(runtime.config.settings.archive_root)
    data["diagnostics"] = {
        "archive_root_exists": root.exists(),
        "has_save_file": (root / "跑团存档.md").exists(),
        "has_rules_file": (root / "_跑团规则.md").exists(),
        "has_index_file": (root / "_跑团索引.md").exists(),
        "has_index_script": (root / "跑团索引.py").exists(),
    }
    return data


@router.put("")
async def update_settings(payload: dict[str, Any]):
    runtime.config.update(payload)
    runtime.refresh_archive_root()
    return {"ok": True, "settings": runtime.config.get_masked_dict()}


@router.post("/test-llm")
async def test_llm(req: TestLLMRequest):
    runtime.ensure_current()
    s = runtime.config.settings
    main_cfg = s.llm.model_copy(deep=True)
    comp_cfg = s.compaction_llm.model_copy(deep=True)

    if req.override:
        if req.target == "main":
            for k, v in req.override.items():
                if k == "api_key" and (not v or "***" in str(v) or "..." in str(v)):
                    continue
                if hasattr(main_cfg, k):
                    setattr(main_cfg, k, v)
        else:
            comp_cfg.enabled = True
            for k, v in req.override.items():
                if k == "api_key" and (not v or "***" in str(v) or "..." in str(v)):
                    continue
                if hasattr(comp_cfg, k):
                    setattr(comp_cfg, k, v)

    adapter = LLMAdapter(main_cfg, comp_cfg)
    status = await adapter.test_connection(use_compaction=(req.target == "compaction"))
    return status.model_dump()


@router.post("/discover-models")
async def discover_models(req: DiscoverModelsRequest):
    runtime.ensure_current()
    s = runtime.config.settings
    raw_url = req.base_url.strip()
    if not raw_url:
        raw_url = s.compaction_llm.base_url if req.target == "compaction" else s.llm.base_url

    api_key = req.api_key.strip()
    if not api_key or "***" in api_key or "..." in api_key:
        api_key = s.compaction_llm.api_key if req.target == "compaction" else s.llm.api_key

    adapter = LLMAdapter(s.llm, s.compaction_llm)
    return await adapter.discover_models(raw_url, api_key)
