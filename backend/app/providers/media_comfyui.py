from __future__ import annotations

import asyncio
import copy
import json
import mimetypes
import os
import random
import time
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx

from ..file_guard import FileGuard
from ..schemas import MediaRequest, MediaResult, MediaSettings, ServiceStatus
from .media_provider import MediaProvider
from .vram_scheduler import cleanup_comfyui, scheduler

DEFAULT_COMFYUI_ENDPOINT = "http://127.0.0.1:8188"
DEFAULT_WORKFLOW_PATH = (
    Path(__file__).resolve().parent.parent.parent / "workflows" / "comfyui_krea2_api.json"
)


class ComfyUIMediaProvider(MediaProvider):
    """Local ComfyUI API provider with optional Strata elastic VRAM scheduling."""

    def __init__(
        self,
        settings: MediaSettings,
        archive_root: str | Path | None = None,
    ) -> None:
        self.settings = settings
        self.endpoint = (settings.endpoint or DEFAULT_COMFYUI_ENDPOINT).rstrip("/")
        self.extra = settings.extra or {}
        self.archive_root = Path(archive_root) if archive_root else None

    async def health_check(self) -> ServiceStatus:
        start = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=1.5) as client:
                resp = await client.get(f"{self.endpoint}/system_stats")
                resp.raise_for_status()
                data = resp.json()
            latency_ms = int((time.perf_counter() - start) * 1000)
            sys_info = data.get("system") or {}
            ver = sys_info.get("comfyui_version", "unknown")
            devices = data.get("devices") or []
            vram_msg = ""
            if devices:
                vram_free = devices[0].get("vram_free", 0)
                vram_gib = vram_free / (1024**3)
                vram_msg = f" · 空闲显存 {vram_gib:.1f} GiB"
            return ServiceStatus(
                name="media",
                status="online",
                latency_ms=latency_ms,
                message=f"ComfyUI {ver}{vram_msg}",
            )
        except Exception as exc:
            return ServiceStatus(
                name="media",
                status="offline",
                message=f"ComfyUI 未连通 ({self.endpoint}): {exc}",
            )

    def _load_workflow(self) -> dict[str, Any]:
        custom_path = self.extra.get("workflow_path")
        wf_path = Path(str(custom_path).strip()) if custom_path else DEFAULT_WORKFLOW_PATH
        if not wf_path.exists():
            raise FileNotFoundError(f"ComfyUI 工作流文件不存在: {wf_path}")
        data = json.loads(wf_path.read_text(encoding="utf-8-sig"))
        if isinstance(data, dict) and isinstance(data.get("nodes"), list):
            raise ValueError(
                "该工作流为 ComfyUI 网页编辑格式（包含 nodes 数组），无法直接通过 API 提交。"
                "请在 ComfyUI 设置中开启 Dev Mode，点击「Save (API Format)」导出 API 格式 JSON 后再填入路径。"
            )
        return data

    def _is_qwen21_workflow(self, wf: dict[str, Any]) -> bool:
        if str(self.extra.get("workflow_mode", "")).lower() == "qwen21_edit":
            return True
        return any(
            isinstance(node, dict) and node.get("class_type") == "TextEncodeQwenImage21"
            for node in wf.values()
        )

    @staticmethod
    def _find_node_id(wf: dict[str, Any], class_type: str) -> str | None:
        for nid, node in wf.items():
            if isinstance(node, dict) and node.get("class_type") == class_type:
                return str(nid)
        return None

    def _candidate_media_roots(self) -> list[Path]:
        roots: list[Path] = []
        if self.archive_root:
            for cand in (self.archive_root / "影像", self.archive_root.parent / "影像"):
                resolved = cand.resolve()
                if resolved.is_dir() and resolved not in roots:
                    roots.append(resolved)
        return roots

    @staticmethod
    def _find_image_by_stem(directory: Path, stem: str) -> Path | None:
        if not directory.is_dir():
            return None
        for ext in (".png", ".jpg", ".jpeg", ".webp"):
            cand = directory / f"{stem}{ext}"
            if cand.is_file():
                return cand
        return None

    def _resolve_reference_images(self, req: MediaRequest) -> tuple[Path | None, Path | None]:
        """Resolve <image1> (face) and optional <image2> (bust/body) reference images."""
        explicit_1 = req.extra.get("ref_image1")
        explicit_2 = req.extra.get("ref_image2")
        if explicit_1:
            p1 = Path(str(explicit_1))
            p2 = Path(str(explicit_2)) if explicit_2 else None
            return (p1 if p1.is_file() else None), (p2 if p2 and p2.is_file() else None)

        media_roots = self._candidate_media_roots()
        if not media_roots:
            return None, None

        seen_chars: list[str] = []
        for c in req.characters:
            name = str(c).strip()
            if name and name not in seen_chars:
                seen_chars.append(name)

        for char_name in seen_chars:
            for media_root in media_roots:
                face_dir = media_root / "_脸模"
                face_path = self._find_image_by_stem(face_dir, char_name)
                if face_path is None:
                    char_dir = media_root / "角色图" / char_name
                    if char_dir.is_dir():
                        imgs = sorted(
                            p
                            for p in char_dir.iterdir()
                            if p.is_file() and p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}
                        )
                        first_frames = [p for p in imgs if p.name.startswith("01_")]
                        face_path = first_frames[0] if first_frames else (imgs[0] if imgs else None)
                if face_path is not None:
                    bust_path = self._find_image_by_stem(face_dir, f"_ref_{char_name}_胸量")
                    return face_path, bust_path
        return None, None

    def _build_qwen21_prompt(self, req: MediaRequest, has_ref1: bool, has_ref2: bool) -> str:
        scene_parts: list[str] = []
        if req.prompt_hint:
            scene_parts.append(req.prompt_hint.strip())
        if req.scene_summary:
            scene_parts.append(req.scene_summary.strip())
        if not has_ref1 and req.characters:
            chars = ", ".join(c for c in req.characters if c)
            if chars:
                scene_parts.append(f"Characters: {chars}")
        scene_text = ". ".join(p.rstrip(".。 ") for p in scene_parts if p)

        if has_ref1 and has_ref2:
            prefix = (
                "Keep the face, hairstyle, makeup and adult facial proportions exactly as in <image1>. "
                "Match bust volume to <image2> while keeping the face from <image1>. "
            )
            body = scene_text or "Half-body portrait in a natural setting, wearing appropriate attire."
            return f"{prefix}{body}. Exactly two arms and two legs, natural five-fingered hands, natural skin texture, fine film grain."
        if has_ref1:
            prefix = "Keep the face, hairstyle, makeup and adult facial proportions exactly as in <image1>. "
            body = scene_text or "Half-body portrait in a natural setting, wearing appropriate attire."
            return f"{prefix}{body}. Exactly two arms and two legs, natural five-fingered hands, natural skin texture, fine film grain."
        return scene_text or "Anime fantasy scene illustration, natural lighting, fine film grain."

    def _prepare_qwen21_workflow(
        self,
        wf: dict[str, Any],
        req: MediaRequest,
        ref1_name: str | None = None,
        ref2_name: str | None = None,
    ) -> dict[str, Any]:
        wf = copy.deepcopy(wf)
        encode_nid = self._find_node_id(wf, "TextEncodeQwenImage21") or "11"
        noise_nid = self._find_node_id(wf, "RandomNoise") or "90"

        if encode_nid in wf and "inputs" in wf[encode_nid]:
            enc_in = wf[encode_nid]["inputs"]
            if ref1_name and "21" in wf and "inputs" in wf["21"]:
                wf["21"]["inputs"]["image"] = ref1_name
            else:
                wf.pop("21", None)
                wf.pop("31", None)
                enc_in.pop("images.image_1", None)

            if ref2_name and "22" in wf and "inputs" in wf["22"]:
                wf["22"]["inputs"]["image"] = ref2_name
            else:
                wf.pop("22", None)
                wf.pop("32", None)
                enc_in.pop("images.image_2", None)

            enc_in["prompt"] = self._build_qwen21_prompt(
                req,
                has_ref1=bool(ref1_name),
                has_ref2=bool(ref2_name),
            )

        if noise_nid in wf and "inputs" in wf[noise_nid]:
            wf[noise_nid]["inputs"]["noise_seed"] = random.randint(1, 2**50)

        return wf

    async def _upload_image(self, client: httpx.AsyncClient, path: Path) -> str:
        mime_type = mimetypes.guess_type(path.name)[0] or "image/png"
        resp = await client.post(
            f"{self.endpoint}/upload/image",
            files={"image": (path.name, path.read_bytes(), mime_type)},
            data={"overwrite": "true"},
            timeout=30.0,
        )
        resp.raise_for_status()
        info = resp.json()
        name = str(info["name"])
        subfolder = str(info.get("subfolder") or "").strip("/")
        return f"{subfolder}/{name}" if subfolder else name

    def _build_prompt(self, req: MediaRequest) -> str:
        parts: list[str] = []
        if req.prompt_hint:
            parts.append(req.prompt_hint.strip())
        if req.scene_summary:
            parts.append(req.scene_summary.strip())
        if req.characters:
            chars = "、".join(c for c in req.characters if c)
            if chars:
                parts.append(f"在场人物：{chars}")
        return "，".join(parts) if parts else "唯美二次元奇幻场景插画"

    def _prepare_workflow(self, req: MediaRequest) -> dict[str, Any]:
        wf = copy.deepcopy(self._load_workflow())

        prompt_nid = str(self.extra.get("prompt_node_id", "6"))
        neg_nid = str(self.extra.get("negative_prompt_node_id", "7"))
        sampler_nid = str(self.extra.get("sampler_node_id", "3"))
        latent_nid = str(self.extra.get("latent_node_id", "5"))
        ckpt_nid = str(self.extra.get("checkpoint_node_id", "4"))

        prompt_text = self._build_prompt(req)
        if prompt_nid in wf and "inputs" in wf[prompt_nid]:
            wf[prompt_nid]["inputs"]["text"] = prompt_text

        neg_prompt = req.extra.get("negative_prompt") or self.extra.get("negative_prompt")
        if neg_prompt and neg_nid in wf and "inputs" in wf[neg_nid]:
            wf[neg_nid]["inputs"]["text"] = str(neg_prompt)

        if sampler_nid in wf and "inputs" in wf[sampler_nid]:
            s_in = wf[sampler_nid]["inputs"]
            if "seed" in s_in:
                s_in["seed"] = random.randint(1, 2**50)
            for k in ("steps", "cfg", "sampler_name", "scheduler"):
                if k in self.extra:
                    s_in[k] = self.extra[k]

        if latent_nid in wf and "inputs" in wf[latent_nid]:
            l_in = wf[latent_nid]["inputs"]
            if "width" in self.extra:
                l_in["width"] = int(self.extra["width"])
            if "height" in self.extra:
                l_in["height"] = int(self.extra["height"])

        if self.extra.get("checkpoint_name") and ckpt_nid in wf and "inputs" in wf[ckpt_nid]:
            wf[ckpt_nid]["inputs"]["ckpt_name"] = str(self.extra["checkpoint_name"])

        return wf

    def _save_image_bytes(self, content: bytes, req: MediaRequest, prompt_id: str) -> tuple[str, str]:
        branch_id = str(req.extra.get("branch_id") or "main")
        rel_dir = str(req.extra.get("rel_dir") or f"影像/剧情图/{branch_id}")
        file_prefix = str(req.extra.get("file_prefix") or "scene")
        filename = f"{file_prefix}_{prompt_id[:8]}_{uuid.uuid4().hex[:6]}.png"

        if self.archive_root and self.archive_root.exists():
            guard = FileGuard(self.archive_root)
            rel_path = f"{rel_dir}/{filename}"
            target, norm_rel = guard.resolve_safe(rel_path)
            guard._check_write_allowed(norm_rel)
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = target.with_name(f".{target.name}.{uuid.uuid4().hex[:8]}.tmp")
            try:
                with open(tmp_path, "wb") as f:
                    f.write(content)
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(tmp_path, target)
            finally:
                if tmp_path.exists():
                    try:
                        tmp_path.unlink()
                    except OSError:
                        pass
            asset_url = f"/api/assets/file?ref={quote(norm_rel, safe='/')}"
            return norm_rel, asset_url

        out_dir = Path(req.output_dir) if req.output_dir else (Path.cwd() / "outputs")
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = (out_dir / filename).resolve()
        out_path.write_bytes(content)
        return str(out_path), ""

    async def generate_image(self, req: MediaRequest) -> MediaResult:
        try:
            raw_wf = self._load_workflow()
            is_qwen21 = self._is_qwen21_workflow(raw_wf)
            wf = None if is_qwen21 else self._prepare_workflow(req)
        except Exception as exc:
            return MediaResult(status="error", message=f"加载工作流失败: {exc}")

        elastic_vram = bool(self.extra.get("elastic_vram", False))
        reserve_mib = int(self.extra.get("reserve_mib", 11264))
        min_required_mib = int(self.extra.get("min_required_mib", 6500))
        poll_interval = float(self.extra.get("poll_interval_sec", 1.0))
        timeout_sec = float(self.extra.get("timeout_sec", 180.0))
        strata_url = str(self.extra.get("strata_url", ""))
        strata_api_key = str(self.extra.get("strata_api_key", ""))

        try:
            async with scheduler.acquire_vram(
                reserve_mib=reserve_mib,
                min_required_mib=min_required_mib,
                cleanup_fn=lambda client: cleanup_comfyui(client, self.endpoint),
                elastic_vram=elastic_vram,
                strata_url=strata_url,
                strata_api_key=strata_api_key,
            ) as client:
                if is_qwen21:
                    ref1_path, ref2_path = self._resolve_reference_images(req)
                    ref1_name = await self._upload_image(client, ref1_path) if ref1_path else None
                    ref2_name = await self._upload_image(client, ref2_path) if ref2_path else None
                    wf = self._prepare_qwen21_workflow(raw_wf, req, ref1_name, ref2_name)

                client_id = str(uuid.uuid4())
                resp = await client.post(
                    f"{self.endpoint}/prompt",
                    json={"prompt": wf, "client_id": client_id},
                    timeout=30.0,
                )
                resp.raise_for_status()
                prompt_id = resp.json()["prompt_id"]

                deadline = time.monotonic() + timeout_sec
                while time.monotonic() < deadline:
                    await asyncio.sleep(poll_interval)
                    hist_resp = await client.get(
                        f"{self.endpoint}/history/{prompt_id}",
                        timeout=15.0,
                    )
                    hist_resp.raise_for_status()
                    hist = hist_resp.json()
                    if prompt_id not in hist:
                        continue

                    item = hist[prompt_id]
                    status_info = item.get("status") or {}
                    if status_info.get("status_str") == "error":
                        return MediaResult(
                            status="error",
                            message=f"ComfyUI 执行出错: {status_info.get('messages', '未知错误')}",
                        )

                    outputs = item.get("outputs") or {}
                    for node_out in outputs.values():
                        images = node_out.get("images") or []
                        if images:
                            img_info = images[0]
                            img_resp = await client.get(
                                f"{self.endpoint}/view",
                                params={
                                    "filename": img_info["filename"],
                                    "subfolder": img_info.get("subfolder", ""),
                                    "type": img_info.get("type", "output"),
                                },
                                timeout=30.0,
                            )
                            img_resp.raise_for_status()
                            asset_path, asset_url = self._save_image_bytes(
                                img_resp.content, req, prompt_id
                            )
                            return MediaResult(
                                status="done",
                                asset_path=asset_path,
                                asset_url=asset_url,
                                mime_type="image/png",
                                message="ComfyUI 生图完成",
                            )

                    return MediaResult(
                        status="error",
                        message="ComfyUI 任务已完成，但未在输出节点找到图片",
                    )

                return MediaResult(
                    status="error",
                    message=f"ComfyUI 生图超时（>{int(timeout_sec)}s）",
                )
        except Exception as exc:
            return MediaResult(status="error", message=f"ComfyUI 生图失败: {exc}")

    async def generate_video(self, req: MediaRequest) -> MediaResult:
        return MediaResult(
            status="disabled",
            message="ComfyUI 视频工作流暂未配置，请先使用出图或扩展 video_workflow",
        )
