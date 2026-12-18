from __future__ import annotations

import asyncio
import copy
import json
import logging
import mimetypes
import os
import random
import re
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
logger = logging.getLogger(__name__)


def _format_comfyui_error(status_info: dict[str, Any]) -> str:
    """Extract a concise user-facing error from ComfyUI status messages and log full details."""
    messages = status_info.get("messages")
    if isinstance(messages, list):
        for entry in reversed(messages):
            if (
                isinstance(entry, list)
                and len(entry) >= 2
                and entry[0] == "execution_error"
                and isinstance(entry[1], dict)
            ):
                err = entry[1]
                node_type = err.get("node_type") or "UnknownNode"
                node_id = err.get("node_id") or "?"
                exc_type = err.get("exception_type") or "Error"
                exc_msg = str(err.get("exception_message") or "").strip()
                logger.error("ComfyUI execution_error [%s #%s]: %s", node_type, node_id, err)
                summary = f"{exc_type}: {exc_msg}" if exc_msg else str(exc_type)
                return f"ComfyUI 执行出错 [{node_type} #{node_id}]: {summary[:220]}"
    logger.error("ComfyUI execution error: %s", messages)
    return f"ComfyUI 执行出错: {str(messages or '未知错误')[:220]}"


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
            for cand in (
                self.archive_root / "影像",
                self.archive_root.parent / "影像",
                self.archive_root / "设定图",
                self.archive_root.parent / "设定图",
            ):
                resolved = cand.resolve()
                if resolved.is_dir() and resolved not in roots:
                    roots.append(resolved)
        return roots

    @staticmethod
    def _character_name_candidates(raw_name: str) -> list[str]:
        """Generate normalized character name variants (e.g. '曦（剑丸器灵·心声）' -> ['曦（剑丸器灵·心声）', '曦'])."""
        base = str(raw_name or "").strip()
        if not base:
            return []
        candidates: list[str] = [base]
        no_parens = re.sub(r"[（(][^）)]*[）)]", "", base).strip()
        if no_parens and no_parens not in candidates:
            candidates.append(no_parens)
        for sep in ("·", "/", "：", ":", "-", "—"):
            head = (no_parens or base).split(sep, 1)[0].strip()
            if head and head not in candidates:
                candidates.append(head)
        return candidates

    @staticmethod
    def _find_image_by_stem(directory: Path, stem: str) -> Path | None:
        if not directory.is_dir():
            return None
        for ext in (".png", ".jpg", ".jpeg", ".webp"):
            cand = directory / f"{stem}{ext}"
            if cand.is_file():
                return cand
        return None

    @staticmethod
    def _pick_first_image_in_dir(directory: Path) -> Path | None:
        if not directory.is_dir():
            return None
        imgs = sorted(
            p
            for p in directory.iterdir()
            if p.is_file() and p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}
        )
        if not imgs:
            return None
        first_frames = [p for p in imgs if p.name.startswith(("01_", "001_"))]
        return first_frames[0] if first_frames else imgs[0]

    def _resolve_reference_images(self, req: MediaRequest) -> list[tuple[str, Path]]:
        """Resolve multi-image references: (role, path) for face (<image1>), bust (<image2>), and character sheet (<image3>)."""
        explicit_1 = req.extra.get("ref_image1")
        explicit_2 = req.extra.get("ref_image2")
        explicit_3 = req.extra.get("ref_image3")
        if explicit_1:
            refs: list[tuple[str, Path]] = []
            for role, val in (("face", explicit_1), ("bust", explicit_2), ("sheet", explicit_3)):
                if val:
                    p = Path(str(val))
                    if p.is_file():
                        refs.append((role, p))
            return refs

        media_roots = self._candidate_media_roots()
        if not media_roots:
            return []

        seen_chars: list[str] = []
        for c in req.characters:
            name = str(c).strip()
            if name and name not in seen_chars:
                seen_chars.append(name)

        for raw_char_name in seen_chars:
            for cand_name in self._character_name_candidates(raw_char_name):
                face_path: Path | None = None
                bust_path: Path | None = None
                sheet_path: Path | None = None

                for media_root in media_roots:
                    face_dir = media_root / "_脸模"
                    if face_path is None:
                        face_path = (
                            self._find_image_by_stem(face_dir, cand_name)
                            or self._find_image_by_stem(face_dir, f"_ref_{cand_name}_头")
                        )
                    if bust_path is None:
                        bust_path = self._find_image_by_stem(face_dir, f"_ref_{cand_name}_胸量")
                    if sheet_path is None:
                        for sub in ("角色图", "设定图"):
                            sub_root = media_root / sub
                            sheet_path = (
                                self._pick_first_image_in_dir(sub_root / cand_name)
                                or self._find_image_by_stem(sub_root, cand_name)
                            )
                            if sheet_path is not None:
                                break
                        if sheet_path is None and media_root.name == "设定图":
                            sheet_path = (
                                self._pick_first_image_in_dir(media_root / cand_name)
                                or self._find_image_by_stem(media_root, cand_name)
                            )

                refs: list[tuple[str, Path]] = []
                seen_resolved: set[Path] = set()
                # Put full character sheet first (<image1>) as the primary Qwen21 identity/outfit/style anchor,
                # followed by close-up face (<image2>) and bust volume (<image3>).
                for role, path in (("sheet", sheet_path), ("face", face_path), ("bust", bust_path)):
                    if path is not None and path.resolve() not in seen_resolved:
                        refs.append((role, path))
                        seen_resolved.add(path.resolve())

                if refs:
                    logger.info(
                        "ComfyUI 多图参考已匹配 [%s -> %s]: %s",
                        raw_char_name,
                        cand_name,
                        [(r, str(p)) for r, p in refs],
                    )
                    return refs
        logger.warning("ComfyUI 未找到角色参考图: characters=%s, roots=%s", seen_chars, media_roots)
        return []

    def _build_qwen21_prefix(self, roles: list[str]) -> str:
        if not roles:
            return ""
        role_to_tag = {role: f"<image{idx}>" for idx, role in enumerate(roles, start=1)}
        primary_tag = role_to_tag.get("sheet") or role_to_tag.get("face") or "<image1>"
        face_tag = role_to_tag.get("face") or primary_tag
        prefix_parts = [
            f"Keep the exact character identity, rendering style, hair length, hairstyle, outfit, accessories, ethnicity, and skin tone of {primary_tag}."
        ]
        if "face" in role_to_tag and face_tag != primary_tag:
            prefix_parts.append(
                f"Keep the exact face, makeup, eye color, and facial proportions from {face_tag} and {primary_tag}."
            )
        if "bust" in role_to_tag:
            prefix_parts.append(
                f"Match bust volume to {role_to_tag['bust']} while keeping the face and rendering style from {primary_tag}."
            )
        return " ".join(prefix_parts)

    def _build_qwen21_prompt(self, req: MediaRequest, roles: list[str]) -> str:
        scene_parts: list[str] = []
        if req.prompt_hint:
            scene_parts.append(req.prompt_hint.strip())
        if req.scene_summary:
            scene_parts.append(req.scene_summary.strip())
        if not roles and req.characters:
            chars = ", ".join(c for c in req.characters if c)
            if chars:
                scene_parts.append(f"Characters: {chars}")
        scene_text = ". ".join(p.rstrip(".。 ") for p in scene_parts if p)

        if not roles:
            return scene_text or "Anime fantasy scene illustration, natural lighting, fine film grain."

        prefix = self._build_qwen21_prefix(roles)
        body = scene_text or "Half-body portrait in a natural setting, wearing the same outfit and accessories."
        return (
            f"{prefix} {body}. "
            "Exactly two arms and two legs, natural five-fingered hands, consistent rendering style."
        )

    def _prepare_qwen21_workflow(
        self,
        wf: dict[str, Any],
        req: MediaRequest,
        refs: list[tuple[str, str]] | None = None,
    ) -> dict[str, Any]:
        wf = copy.deepcopy(wf)
        refs = refs or []
        encode_nid = self._find_node_id(wf, "TextEncodeQwenImage21") or "11"
        noise_nid = self._find_node_id(wf, "RandomNoise") or "90"

        scale_template: dict[str, Any] = {
            "upscale_method": "lanczos",
            "megapixels": 2.2,
            "resolution_steps": 32,
        }
        existing_scale_nid = self._find_node_id(wf, "ImageScaleToTotalPixels")
        if existing_scale_nid and isinstance(wf[existing_scale_nid].get("inputs"), dict):
            for k in ("upscale_method", "megapixels", "resolution_steps"):
                if k in wf[existing_scale_nid]["inputs"]:
                    scale_template[k] = wf[existing_scale_nid]["inputs"][k]

        if encode_nid in wf and "inputs" in wf[encode_nid]:
            enc_in = wf[encode_nid]["inputs"]
            for k in [key for key in list(enc_in.keys()) if key.startswith("images.image_")]:
                enc_in.pop(k, None)

            for idx, (_role, uploaded_name) in enumerate(refs, start=1):
                load_nid = str(20 + idx)
                scale_nid = str(30 + idx)
                if load_nid in wf and isinstance(wf[load_nid].get("inputs"), dict):
                    wf[load_nid]["inputs"]["image"] = uploaded_name
                else:
                    wf[load_nid] = {
                        "class_type": "LoadImage",
                        "inputs": {"image": uploaded_name},
                    }
                if scale_nid in wf and isinstance(wf[scale_nid].get("inputs"), dict):
                    wf[scale_nid]["inputs"]["image"] = [load_nid, 0]
                else:
                    wf[scale_nid] = {
                        "class_type": "ImageScaleToTotalPixels",
                        "inputs": {**scale_template, "image": [load_nid, 0]},
                    }
                enc_in[f"images.image_{idx}"] = [scale_nid, 0]

            for unused_idx in range(len(refs) + 1, 10):
                wf.pop(str(20 + unused_idx), None)
                wf.pop(str(30 + unused_idx), None)

            roles = [role for role, _ in refs]
            override_pos = str(req.extra.get("override_positive_prompt") or "").strip()
            if override_pos:
                missing_tags = [
                    f"<image{idx}>"
                    for idx in range(1, len(roles) + 1)
                    if f"<image{idx}>" not in override_pos
                ]
                if missing_tags:
                    prefix = self._build_qwen21_prefix(roles)
                    override_pos = f"{prefix} {override_pos}".strip()
                enc_in["prompt"] = override_pos
            else:
                enc_in["prompt"] = self._build_qwen21_prompt(req, roles=roles)
            wf_neg = str(enc_in.get("negative_prompt") or "").strip()
            extra_neg = str(
                req.extra.get("negative_prompt") or self.extra.get("negative_prompt") or ""
            ).strip()
            enc_in["negative_prompt"] = self._merge_negative_prompts(wf_neg, extra_neg)
            req.extra["_final_positive_prompt"] = enc_in["prompt"]
            req.extra["_final_negative_prompt"] = str(enc_in.get("negative_prompt") or "")

        if noise_nid in wf and "inputs" in wf[noise_nid]:
            wf[noise_nid]["inputs"]["noise_seed"] = random.randint(1, 2**50)

        # Apply configured resolution to Qwen21 workflow nodes without downscaling reference images below 2.2 MP
        w = int(self.extra.get("width") or 0)
        h = int(self.extra.get("height") or 0)
        if w > 0 and h > 0:
            target_mp = round(max(2.2, (w * h) / 1_000_000), 2)
            for node in wf.values():
                if not isinstance(node, dict) or "inputs" not in node:
                    continue
                ctype = node.get("class_type")
                if ctype == "ImageScaleToTotalPixels":
                    node["inputs"]["megapixels"] = max(float(node["inputs"].get("megapixels") or 2.2), target_mp)
                elif ctype in ("EmptyLatentImage", "EmptySD3LatentImage"):
                    node["inputs"]["width"] = w
                    node["inputs"]["height"] = h
            if (
                not refs
                and encode_nid in wf
                and "inputs" in wf[encode_nid]
                and wf[encode_nid]["inputs"].get("resolution", 0) == 0
            ):
                wf[encode_nid]["inputs"]["resolution"] = max(w, h)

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

    @staticmethod
    def _merge_negative_prompts(base_neg: str, extra_neg: str) -> str:
        if extra_neg and base_neg:
            merged_parts: list[str] = []
            seen_lower: set[str] = set()
            for part in (base_neg + ", " + extra_neg).split(","):
                tag = part.strip()
                if tag and tag.lower() not in seen_lower:
                    seen_lower.add(tag.lower())
                    merged_parts.append(tag)
            return ", ".join(merged_parts)
        return extra_neg or base_neg

    @staticmethod
    def _supports_reference_images(wf: dict[str, Any]) -> bool:
        for nid in ("21", "22", "23"):
            node = wf.get(nid)
            if isinstance(node, dict) and node.get("class_type") == "LoadImage":
                return True
        for node in wf.values():
            if isinstance(node, dict) and node.get("class_type") in (
                "Krea2EncodeRebalance",
                "Krea2EditRebalance",
            ):
                return True
        return False

    def _prepare_workflow(
        self,
        req: MediaRequest,
        uploaded_refs: list[tuple[str, str]] | None = None,
    ) -> dict[str, Any]:
        wf = copy.deepcopy(self._load_workflow())

        prompt_nid = str(self.extra.get("prompt_node_id", "6"))
        neg_nid = str(self.extra.get("negative_prompt_node_id", "7"))
        sampler_nid = str(self.extra.get("sampler_node_id", "3"))
        latent_nid = str(self.extra.get("latent_node_id", "5"))
        ckpt_nid = str(self.extra.get("checkpoint_node_id", "4"))

        refs = uploaded_refs or []
        prompt_node = wf.get(prompt_nid)
        prompt_inputs = prompt_node.get("inputs") if isinstance(prompt_node, dict) else None
        is_krea_rebalance = (
            isinstance(prompt_node, dict)
            and prompt_node.get("class_type") in ("Krea2EncodeRebalance", "Krea2EditRebalance")
        )
        is_fl_krea_ref = (
            isinstance(prompt_node, dict)
            and prompt_node.get("class_type") == "FL_KreaReferenceGuider"
        )

        if self._supports_reference_images(wf):
            scale_template: dict[str, Any] = {
                "upscale_method": "lanczos",
                "megapixels": 1.5,
                "resolution_steps": 32,
            }
            existing_scale_nid = self._find_node_id(wf, "ImageScaleToTotalPixels")
            if existing_scale_nid and isinstance(wf[existing_scale_nid].get("inputs"), dict):
                for k in ("upscale_method", "megapixels", "resolution_steps"):
                    if k in wf[existing_scale_nid]["inputs"]:
                        scale_template[k] = wf[existing_scale_nid]["inputs"][k]

            for idx, (_role, uploaded_name) in enumerate(refs, start=1):
                load_nid = str(20 + idx)
                scale_nid = str(30 + idx)
                fl_ref_nid = str(40 + idx)
                if load_nid in wf and isinstance(wf[load_nid].get("inputs"), dict):
                    wf[load_nid]["inputs"]["image"] = uploaded_name
                else:
                    wf[load_nid] = {
                        "class_type": "LoadImage",
                        "inputs": {"image": uploaded_name},
                    }
                if scale_nid in wf and isinstance(wf[scale_nid].get("inputs"), dict):
                    wf[scale_nid]["inputs"]["image"] = [load_nid, 0]
                    ref_source = [scale_nid, 0]
                elif existing_scale_nid:
                    wf[scale_nid] = {
                        "class_type": "ImageScaleToTotalPixels",
                        "inputs": {**scale_template, "image": [load_nid, 0]},
                    }
                    ref_source = [scale_nid, 0]
                else:
                    ref_source = [load_nid, 0]

                if is_krea_rebalance and isinstance(prompt_inputs, dict):
                    prompt_inputs[f"image{idx}"] = ref_source
                elif is_fl_krea_ref and isinstance(prompt_inputs, dict):
                    if fl_ref_nid in wf and isinstance(wf[fl_ref_nid].get("inputs"), dict):
                        wf[fl_ref_nid]["inputs"]["image"] = ref_source
                    else:
                        wf[fl_ref_nid] = {
                            "class_type": "FL_KreaReference",
                            "inputs": {
                                "image": ref_source,
                                "enabled": True,
                                "role": "subject",
                                "weight": 0.9,
                                "resolution": 1024 if idx == 1 else 512,
                                "start": 0.0,
                                "end": 1.0,
                                "fade": 0.0,
                                "reference_mode": "full" if idx <= 2 else "context",
                            },
                        }
                    prompt_inputs[f"references.reference_{idx - 1}"] = [fl_ref_nid, 0]

            for unused_idx in range(len(refs) + 1, 10):
                wf.pop(str(20 + unused_idx), None)
                wf.pop(str(30 + unused_idx), None)
                wf.pop(str(40 + unused_idx), None)
                if is_krea_rebalance and isinstance(prompt_inputs, dict):
                    prompt_inputs.pop(f"image{unused_idx}", None)
                if is_fl_krea_ref and isinstance(prompt_inputs, dict):
                    prompt_inputs.pop(f"references.reference_{unused_idx - 1}", None)

        roles = [role for role, _ in refs]
        override_pos = str(req.extra.get("override_positive_prompt") or "").strip()
        if override_pos:
            if is_fl_krea_ref:
                override_pos = re.sub(r"<image1>", "the character reference", override_pos)
                override_pos = re.sub(r"<image2>", "the face reference", override_pos)
                override_pos = re.sub(r"<image\d+>", "the reference image", override_pos)
                override_pos = re.sub(r"\s{2,}", " ", override_pos).strip()
            elif roles:
                missing_tags = [
                    f"<image{idx}>"
                    for idx in range(1, len(roles) + 1)
                    if f"<image{idx}>" not in override_pos
                ]
                if missing_tags:
                    prefix = self._build_qwen21_prefix(roles)
                    override_pos = f"{prefix} {override_pos}".strip()
            prompt_text = override_pos
        else:
            prompt_text = self._build_prompt(req)

        if isinstance(prompt_inputs, dict):
            if "prompt" in prompt_inputs and "text" not in prompt_inputs:
                prompt_inputs["prompt"] = prompt_text
            else:
                prompt_inputs["text"] = prompt_text

        base_neg = str((wf.get(neg_nid) or {}).get("inputs", {}).get("text") or "").strip()
        extra_neg = str(
            req.extra.get("negative_prompt") or self.extra.get("negative_prompt") or ""
        ).strip()
        merged_neg = self._merge_negative_prompts(base_neg, extra_neg)
        if merged_neg and neg_nid in wf and "inputs" in wf[neg_nid]:
            wf[neg_nid]["inputs"]["text"] = merged_neg
        req.extra["_final_positive_prompt"] = prompt_text
        req.extra["_final_negative_prompt"] = str(
            (wf.get(neg_nid) or {}).get("inputs", {}).get("text") or ""
        )

        if sampler_nid in wf and "inputs" in wf[sampler_nid]:
            s_in = wf[sampler_nid]["inputs"]
            if "seed" in s_in:
                s_in["seed"] = random.randint(1, 2**50)
            for k in ("steps", "cfg", "sampler_name", "scheduler"):
                if k in self.extra:
                    s_in[k] = self.extra[k]

        if latent_nid not in wf:
            latent_nid = (
                self._find_node_id(wf, "EmptyLatentImage")
                or self._find_node_id(wf, "EmptySD3LatentImage")
                or latent_nid
            )
        if latent_nid in wf and "inputs" in wf[latent_nid]:
            l_in = wf[latent_nid]["inputs"]
            if "width" in self.extra:
                l_in["width"] = int(self.extra["width"])
            if "height" in self.extra:
                l_in["height"] = int(self.extra["height"])

        if (
            self.extra.get("checkpoint_name")
            and ckpt_nid in wf
            and "inputs" in wf[ckpt_nid]
            and "ckpt_name" in wf[ckpt_nid]["inputs"]
        ):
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
            needs_refs = is_qwen21 or self._supports_reference_images(raw_wf)
            wf = None if needs_refs else self._prepare_workflow(req)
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
                if needs_refs:
                    ref_paths = self._resolve_reference_images(req)
                    uploaded_refs: list[tuple[str, str]] = []
                    for role, p in ref_paths:
                        uploaded_name = await self._upload_image(client, p)
                        uploaded_refs.append((role, uploaded_name))
                    if is_qwen21:
                        wf = self._prepare_qwen21_workflow(raw_wf, req, uploaded_refs)
                    else:
                        wf = self._prepare_workflow(req, uploaded_refs)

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
                            message=_format_comfyui_error(status_info),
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
                                positive_prompt=req.extra.get("_final_positive_prompt"),
                                negative_prompt=req.extra.get("_final_negative_prompt"),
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
