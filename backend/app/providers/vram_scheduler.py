from __future__ import annotations

import asyncio
import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Awaitable, Callable, Optional

import httpx

logger = logging.getLogger(__name__)

STRATA_INSTANCES_DIR = Path(r"C:\Users\Lawliet\.strata\data\native-instances")
STRATA_RUNTIME_DIR = Path(r"C:\Users\Lawliet\AppData\Local\Strata\runtime")
DEFAULT_STRATA_URL = "http://127.0.0.1:18500"


def load_strata_endpoint(
    explicit_url: str = "",
    explicit_api_key: str = "",
) -> tuple[str, str]:
    """Auto-discover active Strata runtime URL and matching native-instance api_key."""
    base_url = explicit_url.rstrip("/") if explicit_url else ""
    api_key = explicit_api_key or ""
    instance_id = ""
    bound_port: int | None = None
    model_id = ""

    if STRATA_RUNTIME_DIR.exists():
        ready_files = sorted(
            STRATA_RUNTIME_DIR.glob("*.ready.json"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for rf in ready_files:
            try:
                ready = json.loads(rf.read_text(encoding="utf-8"))
                if ready.get("model_state") not in (None, "ready"):
                    continue
                if not base_url:
                    if isinstance(ready.get("api_url"), str) and ready["api_url"]:
                        base_url = ready["api_url"].rstrip("/")
                    elif isinstance(ready.get("bound_port"), int):
                        base_url = f"http://127.0.0.1:{ready['bound_port']}"
                    elif isinstance(ready.get("port"), int):
                        base_url = f"http://127.0.0.1:{ready['port']}"
                if isinstance(ready.get("bound_port"), int):
                    bound_port = ready["bound_port"]
                elif isinstance(ready.get("port"), int):
                    bound_port = ready["port"]
                if isinstance(ready.get("instance_id"), str):
                    instance_id = ready["instance_id"]
                if isinstance(ready.get("model_id"), str):
                    model_id = ready["model_id"]
                if base_url:
                    break
            except Exception:
                continue

    if not base_url:
        base_url = DEFAULT_STRATA_URL
    if not base_url.endswith("/v1"):
        base_url = f"{base_url}/v1"

    if not api_key and STRATA_INSTANCES_DIR.exists():
        all_cfgs = sorted(
            STRATA_INSTANCES_DIR.glob("*.json"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        parsed_cfgs: list[tuple[int, dict]] = []
        for cfg_path in all_cfgs:
            try:
                cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
                key = cfg.get("api_key") or cfg.get("env", {}).get("STRATA_API_KEY")
                if not key:
                    continue
                score = 0
                if instance_id and cfg_path.stem == instance_id:
                    score += 100
                if bound_port is not None and cfg.get("port") == bound_port:
                    score += 50
                if model_id and (
                    cfg.get("model_name") == model_id
                    or model_id in (cfg.get("aliases") or [])
                ):
                    score += 30
                parsed_cfgs.append((score, cfg))
            except Exception:
                continue

        if parsed_cfgs:
            parsed_cfgs.sort(key=lambda item: item[0], reverse=True)
            best_cfg = parsed_cfgs[0][1]
            api_key = str(
                best_cfg.get("api_key")
                or best_cfg.get("env", {}).get("STRATA_API_KEY")
                or ""
            )

    return base_url, api_key


class StrataElasticScheduler:
    """Global GPU mutex + optional Strata /v1/vram elastic shrink/restore scheduler."""

    def __init__(self) -> None:
        self.gpu_lock = asyncio.Lock()

    async def _post_vram(
        self,
        client: httpx.AsyncClient,
        base_url: str,
        api_key: str,
        reserve_mib: Optional[int],
        retries: int = 6,
    ) -> dict:
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        last_err = ""
        for attempt in range(retries):
            resp = await client.post(
                f"{base_url}/vram",
                headers=headers,
                json={"reserve_mib": reserve_mib},
            )
            if resp.status_code == 409:
                last_err = resp.text
                await asyncio.sleep(0.5 * (attempt + 1))
                continue
            resp.raise_for_status()
            return resp.json()
        raise RuntimeError(f"Strata /v1/vram 持续返回 409 冲突: {last_err}")

    @asynccontextmanager
    async def acquire_vram(
        self,
        reserve_mib: int = 11264,
        min_required_mib: int = 6500,
        cleanup_fn: Optional[Callable[[httpx.AsyncClient], Awaitable[None]]] = None,
        elastic_vram: bool = True,
        strata_url: str = "",
        strata_api_key: str = "",
    ):
        """Serialize GPU tasks; shrink Strata VRAM before run and restore after cleanup."""
        async with self.gpu_lock:
            async with httpx.AsyncClient(timeout=300.0) as client:
                strata_shrunk = False
                base_url = ""
                api_key = ""

                if elastic_vram:
                    base_url, api_key = load_strata_endpoint(strata_url, strata_api_key)
                    if api_key:
                        try:
                            result = await self._post_vram(client, base_url, api_key, reserve_mib)
                            strata_shrunk = True
                            actual_free = result.get("vram_free_mib", 0)
                            if result.get("status") != "ok" or actual_free < min_required_mib:
                                await self._post_vram(client, base_url, api_key, None)
                                strata_shrunk = False
                                raise RuntimeError(
                                    f"显存释放未达标：需要 >= {min_required_mib} MiB，"
                                    f"Strata 触底后仅剩 {actual_free} MiB"
                                )
                            await asyncio.sleep(0.3)
                        except httpx.HTTPStatusError as exc:
                            if exc.response.status_code in (400, 401, 404):
                                logger.warning(
                                    "Strata /v1/vram 不可用 (%s: %s)，跳过弹性缩容直接执行",
                                    exc.response.status_code,
                                    exc.response.text[:200],
                                )
                            else:
                                raise
                        except httpx.ConnectError:
                            logger.warning("无法连接 Strata (%s)，跳过弹性缩容直接执行", base_url)
                    else:
                        logger.info("未找到 Strata 实例 api_key，跳过 /v1/vram 弹性缩容")

                try:
                    yield client
                finally:
                    if cleanup_fn is not None:
                        try:
                            await cleanup_fn(client)
                        except Exception as exc:
                            logger.warning("外部服务释放显存失败: %s", exc)
                    if strata_shrunk:
                        await asyncio.sleep(0.5)
                        try:
                            restored = await self._post_vram(client, base_url, api_key, None)
                            cur = restored.get("expert_cache_mib", 0)
                            full = restored.get("expert_cache_full_mib", 0)
                            if full and cur + 512 < full:
                                logger.warning(
                                    "Strata 专家缓存未完全收回: %s/%s MiB",
                                    cur,
                                    full,
                                )
                        except Exception as exc:
                            logger.warning("恢复 Strata 显存失败: %s", exc)


async def cleanup_comfyui(client: httpx.AsyncClient, endpoint: str = "http://127.0.0.1:8188") -> None:
    await client.post(
        f"{endpoint.rstrip('/')}/free",
        json={"unload_models": True, "free_memory": True},
        timeout=15.0,
    )


scheduler = StrataElasticScheduler()
