from __future__ import annotations

import asyncio
import json
import time
from collections.abc import AsyncIterator
from typing import Any

import httpx

from ..schemas import CompactionLLMConfig, LLMConfig, ServiceStatus, TokenUsage


def normalize_base_url(raw: str) -> str:
    """Normalize user input such as `127.0.0.1:11434`, `192.168.1.5:8000/v1`, or full URLs."""
    url = (raw or "").strip().rstrip("/")
    if not url:
        return ""
    if not url.startswith(("http://", "https://")):
        url = f"http://{url}"
    return url


def infer_reasoning_capability(model_id: str, meta: dict[str, Any] | None = None) -> dict[str, Any]:
    """
    Detect whether a model supports `reasoning_effort` and which effort levels apply,
    preferring server-returned metadata and falling back to known reasoning model families.
    """
    m = (model_id or "").lower()
    meta = meta if isinstance(meta, dict) else {}

    # 1. Inspect explicit metadata returned by OpenAI-compatible gateways / OpenRouter / LiteLLM / Ollama
    for key in ("reasoning_efforts", "reasoning_effort_levels", "supported_reasoning_efforts"):
        raw_levels = meta.get(key)
        if isinstance(raw_levels, list) and raw_levels:
            levels = [str(lv).strip().lower() for lv in raw_levels if str(lv).strip()]
            return {
                "supports_reasoning": True,
                "levels": levels,
                "hint": "服务端元数据声明支持",
            }

    supported_params = meta.get("supported_parameters") or meta.get("capabilities") or []
    if isinstance(supported_params, list):
        lowered = {str(p).lower() for p in supported_params}
        if any(k in lowered for k in ("reasoning", "reasoning_effort", "thinking", "include_reasoning")):
            return {
                "supports_reasoning": True,
                "levels": ["none", "low", "medium", "high"],
                "hint": "服务端能力声明支持思考",
            }

    # 2. Known reasoning-capable model families
    if any(k in m for k in ("gpt-5", "o3", "o4", "o1")):
        levels = ["none", "minimal", "low", "medium", "high", "xhigh"] if "gpt-5" in m else ["low", "medium", "high"]
        return {
            "supports_reasoning": True,
            "levels": levels,
            "hint": "已识别为推理系列模型",
        }
    if any(k in m for k in ("gemini-2.5", "gemini-3", "gemini-exp", "thinking")):
        return {
            "supports_reasoning": True,
            "levels": ["none", "low", "medium", "high"],
            "hint": "已识别为 Gemini 思考模型",
        }
    if any(k in m for k in ("claude-3-7", "claude-3.7", "claude-4", "claude-sonnet-4", "claude-opus-4", "claude-haiku-4")):
        return {
            "supports_reasoning": True,
            "levels": ["none", "low", "medium", "high"],
            "hint": "已识别为 Claude 扩展思考模型",
        }
    if any(k in m for k in ("qwen3", "qwq", "deepseek-r1", "deepseek-reasoner", "grok-3-mini", "grok-4", "glm-4.5", "glm-z1", "kimi-k2")):
        return {
            "supports_reasoning": True,
            "levels": ["none", "low", "medium", "high"],
            "hint": "已识别为支持思考强度模型",
        }

    return {
        "supports_reasoning": False,
        "levels": ["none", "low", "medium", "high"],
        "hint": "未探测到思考声明（默认不传参数，也可手动指定）",
    }


class LLMAdapter:
    """OpenAI-compatible async SSE client supporting main LLM and optional compaction LLM."""

    def __init__(self, main_cfg: LLMConfig, compaction_cfg: CompactionLLMConfig | None = None) -> None:
        self.main_cfg = main_cfg
        self.compaction_cfg = compaction_cfg

    def _resolve_target(self, use_compaction: bool = False) -> tuple[str, str, str, float, int, int, str]:
        if use_compaction and self.compaction_cfg and self.compaction_cfg.enabled and self.compaction_cfg.model:
            return (
                normalize_base_url(self.compaction_cfg.base_url or self.main_cfg.base_url),
                self.compaction_cfg.api_key or self.main_cfg.api_key,
                self.compaction_cfg.model,
                self.compaction_cfg.temperature,
                self.compaction_cfg.max_tokens,
                self.compaction_cfg.timeout_sec,
                (self.compaction_cfg.reasoning_effort or "").strip(),
            )
        return (
            normalize_base_url(self.main_cfg.base_url),
            self.main_cfg.api_key,
            self.main_cfg.model,
            self.main_cfg.temperature,
            self.main_cfg.max_tokens,
            self.main_cfg.timeout_sec,
            (self.main_cfg.reasoning_effort or "").strip(),
        )

    def _headers(self, api_key: str) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        return headers

    async def stream_chat(
        self,
        messages: list[dict[str, str]],
        *,
        use_compaction: bool = False,
    ) -> AsyncIterator[tuple[str, TokenUsage | None]]:
        """Yields (delta_text, final_usage_or_none)."""
        base_url, api_key, model, temperature, max_tokens, timeout_sec, reasoning_effort = self._resolve_target(use_compaction)
        url = f"{base_url}/chat/completions"
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        if reasoning_effort and reasoning_effort != "default":
            payload["reasoning_effort"] = reasoning_effort

        usage: TokenUsage | None = None
        timeout = httpx.Timeout(timeout_sec, connect=15.0)
        max_attempts = 2
        async with httpx.AsyncClient(timeout=timeout) as client:
            for attempt in range(max_attempts):
                async with client.stream("POST", url, headers=self._headers(api_key), json=payload) as resp:
                    if resp.status_code in (502, 503, 504) and attempt + 1 < max_attempts:
                        await resp.aread()
                        await asyncio.sleep(1.0)
                        continue
                    if resp.status_code >= 400:
                        body = await resp.aread()
                        detail = body.decode("utf-8", errors="replace")[:300]
                        raise RuntimeError(f"LLM 请求失败 (HTTP {resp.status_code}): {detail}")

                    async for line in resp.aiter_lines():
                        if not line or not line.startswith("data:"):
                            continue
                        data_str = line[5:].strip()
                        if data_str == "[DONE]":
                            break
                        try:
                            chunk = json.loads(data_str)
                        except json.JSONDecodeError:
                            continue

                        if isinstance(chunk.get("usage"), dict):
                            u = chunk["usage"]
                            cached = 0
                            if isinstance(u.get("prompt_tokens_details"), dict):
                                cached = int(u["prompt_tokens_details"].get("cached_tokens", 0) or 0)
                            elif "prompt_cache_hit_tokens" in u:
                                cached = int(u.get("prompt_cache_hit_tokens", 0) or 0)
                            usage = TokenUsage(
                                prompt_tokens=int(u.get("prompt_tokens", 0) or 0),
                                completion_tokens=int(u.get("completion_tokens", 0) or 0),
                                cached_tokens=cached,
                            )

                        choices = chunk.get("choices") or []
                        if choices:
                            delta = choices[0].get("delta") or {}
                            text = delta.get("content")
                            if text:
                                yield text, None
                    break

        if usage is not None:
            yield "", usage

    async def _complete(
        self,
        messages: list[dict[str, Any]],
        *,
        use_compaction: bool = False,
        temperature: float | None = None,
        max_tokens: int | None = None,
        reasoning_effort: str | None = None,
        error_prefix: str = "LLM 请求失败",
    ) -> tuple[str, TokenUsage]:
        """Non-streaming completion shared by compaction, JSON repair, and standalone tasks."""
        base_url, api_key, model, cfg_temp, cfg_max_tokens, timeout_sec, cfg_reasoning = self._resolve_target(use_compaction)
        eff_reasoning = cfg_reasoning if reasoning_effort is None else reasoning_effort.strip()
        url = f"{base_url}/chat/completions"
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": cfg_temp if temperature is None else temperature,
            "max_tokens": cfg_max_tokens if max_tokens is None else max_tokens,
            "stream": False,
        }
        if eff_reasoning and eff_reasoning != "default":
            payload["reasoning_effort"] = eff_reasoning
        timeout = httpx.Timeout(timeout_sec, connect=15.0)
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.post(url, headers=self._headers(api_key), json=payload)
            if resp.status_code >= 400:
                raise RuntimeError(f"{error_prefix} (HTTP {resp.status_code}): {resp.text[:300]}")
            data = resp.json()
            content = ((data.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
            u = data.get("usage") or {}
            usage = TokenUsage(
                prompt_tokens=int(u.get("prompt_tokens", 0) or 0),
                completion_tokens=int(u.get("completion_tokens", 0) or 0),
                cached_tokens=int(
                    (u.get("prompt_tokens_details") or {}).get("cached_tokens", 0)
                    or u.get("prompt_cache_hit_tokens", 0)
                    or 0
                ),
            )
            return content, usage

    async def complete_json(
        self,
        messages: list[dict[str, str]],
        *,
        use_compaction: bool = True,
    ) -> tuple[str, TokenUsage]:
        """Non-streaming completion used for episode compaction and JSON repair."""
        _base_url, _api_key, _model, temperature, _mt, _to, _re = self._resolve_target(use_compaction)
        return await self._complete(
            messages,
            use_compaction=use_compaction,
            temperature=min(temperature, 0.3),
            error_prefix="摘要模型请求失败",
        )

    async def complete_text(
        self,
        messages: list[dict[str, Any]],
        *,
        use_compaction: bool = False,
        temperature: float | None = None,
        max_tokens: int | None = None,
        reasoning_effort: str | None = None,
    ) -> tuple[str, TokenUsage]:
        """Non-streaming standalone text completion (e.g., prompt optimization)."""
        return await self._complete(
            messages,
            use_compaction=use_compaction,
            temperature=temperature,
            max_tokens=max_tokens,
            reasoning_effort=reasoning_effort,
            error_prefix="LLM 请求失败",
        )

    async def test_connection(self, use_compaction: bool = False) -> ServiceStatus:
        base_url, api_key, model, _temp, _mt, _to, reasoning_effort = self._resolve_target(use_compaction)
        if not base_url or not model:
            return ServiceStatus(name="llm", status="offline", message="未配置 Base URL 或 Model")

        url = f"{base_url}/chat/completions"
        payload: dict[str, Any] = {
            "model": model,
            "messages": [{"role": "user", "content": "ping"}],
            "max_tokens": 5,
            "stream": False,
        }
        if reasoning_effort and reasoning_effort != "default":
            payload["reasoning_effort"] = reasoning_effort
        t0 = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(15.0, connect=10.0)) as client:
                resp = await client.post(url, headers=self._headers(api_key), json=payload)
            latency = int((time.perf_counter() - t0) * 1000)
            if resp.status_code < 400:
                return ServiceStatus(name="llm", status="online", latency_ms=latency, message=f"连接正常 ({model})")
            return ServiceStatus(
                name="llm",
                status="error",
                latency_ms=latency,
                message=f"HTTP {resp.status_code}: {resp.text[:160]}",
            )
        except Exception as exc:
            latency = int((time.perf_counter() - t0) * 1000)
            return ServiceStatus(name="llm", status="error", latency_ms=latency, message=str(exc))

    async def discover_models(self, raw_base_url: str, api_key: str = "") -> dict[str, Any]:
        """
        Auto-probe OpenAI-compatible `/v1/models`, `/models`, and Ollama `/api/tags`
        starting from a bare `ip:port` or full URL.
        """
        base = normalize_base_url(raw_base_url)
        if not base:
            return {
                "ok": False,
                "resolved_base_url": "",
                "models": [],
                "latency_ms": 0,
                "message": "请先输入服务端地址（如 127.0.0.1:11434）",
            }

        # Build candidate (probe_url, resolved_openai_base_url, format_kind)
        candidates: list[tuple[str, str, str]] = []
        if base.endswith("/v1") or "/v1/" in base:
            candidates.append((f"{base}/models", base, "openai"))
        else:
            candidates.append((f"{base}/v1/models", f"{base}/v1", "openai"))
            candidates.append((f"{base}/models", base, "openai"))
            candidates.append((f"{base}/api/tags", f"{base}/v1", "ollama"))

        headers = self._headers(api_key)
        t0 = time.perf_counter()
        last_err = ""

        async with httpx.AsyncClient(timeout=httpx.Timeout(10.0, connect=5.0)) as client:
            for probe_url, resolved_base, kind in candidates:
                try:
                    resp = await client.get(probe_url, headers=headers)
                    if resp.status_code >= 400:
                        last_err = f"HTTP {resp.status_code} ({probe_url})"
                        continue
                    data = resp.json()
                    models: list[str] = []
                    model_capabilities: dict[str, dict[str, Any]] = {}
                    if kind == "openai" and isinstance(data.get("data"), list):
                        for item in data["data"]:
                            if isinstance(item, dict) and item.get("id"):
                                mid = str(item["id"])
                                models.append(mid)
                                model_capabilities[mid] = infer_reasoning_capability(mid, item)
                    elif kind == "ollama" and isinstance(data.get("models"), list):
                        for item in data["models"]:
                            if isinstance(item, dict) and (item.get("name") or item.get("model")):
                                mid = str(item.get("name") or item.get("model"))
                                models.append(mid)
                                model_capabilities[mid] = infer_reasoning_capability(mid, item)
                    elif isinstance(data, list):
                        for item in data:
                            if isinstance(item, str):
                                models.append(item)
                                model_capabilities[item] = infer_reasoning_capability(item)
                            elif isinstance(item, dict) and item.get("id"):
                                mid = str(item["id"])
                                models.append(mid)
                                model_capabilities[mid] = infer_reasoning_capability(mid, item)

                    unique_models = sorted(dict.fromkeys(models))
                    latency = int((time.perf_counter() - t0) * 1000)
                    reasoning_count = sum(
                        1 for mid in unique_models if model_capabilities.get(mid, {}).get("supports_reasoning")
                    )
                    msg = (
                        f"已探测到 {len(unique_models)} 个模型（{reasoning_count} 个支持思考强度）"
                        if unique_models
                        else "服务连通，但未返回可用模型列表"
                    )
                    return {
                        "ok": True,
                        "resolved_base_url": resolved_base,
                        "models": unique_models,
                        "model_capabilities": model_capabilities,
                        "latency_ms": latency,
                        "message": msg,
                    }
                except Exception as exc:
                    last_err = str(exc)
                    continue

        latency = int((time.perf_counter() - t0) * 1000)
        return {
            "ok": False,
            "resolved_base_url": base,
            "models": [],
            "latency_ms": latency,
            "message": f"自动探测失败：{last_err or '无法连接到指定地址'}",
        }
