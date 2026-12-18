from __future__ import annotations

import base64
import io
import json
import logging
import mimetypes
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from ..runtime import runtime
from ..schemas import DeleteMediaRequest, MediaRequest, MediaResult, TTSRequest, TriggerMediaRequest

logger = logging.getLogger(__name__)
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

    if req.optimize_prompt:
        scene_context, char_profile = _collect_scene_and_character_context(
            characters=req.characters,
            scene_summary=req.scene_summary,
            branch_id=branch_id,
            session_id=session_id,
        )
        m_req.extra["optimize_prompt"] = True
        m_req.extra["user_prompt"] = req.prompt_hint.strip()
        m_req.extra["scene_context"] = scene_context
        m_req.extra["char_profile"] = char_profile

    task_label = (
        f"优化提示词并出图 · {'、'.join(req.characters)}"
        if req.optimize_prompt and req.characters
        else f"{'出片' if req.kind == 'short_video' else '出图'} · {req.kind}"
    )
    task = runtime.task_runner.submit(
        kind="media",
        label=task_label,
        coro_fn=lambda: _run_media(
            provider,
            m_req,
            branch_id,
            session_id,
            target_msg_id,
            replace_index=req.replace_index,
            replace_asset_path=req.replace_asset_path,
        ),
    )
    return {"status": "queued", "task": task.model_dump(), "message": "已加入后台媒体队列"}


def _collect_scene_and_character_context(
    *,
    characters: list[str],
    scene_summary: str,
    branch_id: str,
    session_id: str,
) -> tuple[str, str]:
    """Gather current scene metadata, recent narrative excerpt, and character profile."""
    scene_parts: list[str] = []
    char_profiles: list[str] = []

    if runtime.archive_exists():
        save_data = runtime.parser.parse_save_file()
        loc = (save_data.get("location") or "").strip()
        time_label = (save_data.get("time_label") or "").strip()
        situation = (save_data.get("situation") or "").strip()
        present = save_data.get("present_characters") or []
        if loc or time_label:
            scene_parts.append(f"当前时空：{loc or '未知地点'} · {time_label or '未知时间'}")
        if present:
            scene_parts.append(f"在场人物：{'、'.join(present)}")
        if situation and not situation.startswith("# 跑团存档"):
            scene_parts.append(f"当前局势：{situation[:400]}")

        if session_id:
            try:
                msgs = runtime.slots.read_session_messages(branch_id, session_id)
                last_asst = next((m for m in reversed(msgs) if m.role == "assistant" and m.content.strip()), None)
                if last_asst:
                    excerpt = re.sub(r"<<<[^>]+>>>[\s\S]*", "", last_asst.content).strip()
                    if excerpt:
                        scene_parts.append(f"最近剧情片段：{excerpt[-800:]}")
            except Exception:
                pass

        for char_name in characters[:2]:
            name = re.sub(r"[（(][^）)]*[）)]", "", char_name).strip() or char_name.strip()
            if not name:
                continue
            try:
                profile = runtime.slicer.lookup_character_profile(name)
                if profile and not profile.startswith(("未在", "角色「")):
                    char_profiles.append(f"【{name}】\n{profile[:1000]}")
            except Exception:
                pass

    if scene_summary.strip():
        scene_parts.append(f"补充场景摘要：{scene_summary.strip()[:400]}")

    return "\n".join(scene_parts), "\n\n".join(char_profiles)


def _encode_image_for_llm(path: Path) -> str | None:
    """Encode a local reference image as a compact JPEG data URL for multimodal LLM inspection."""
    try:
        from PIL import Image

        with Image.open(path) as im:
            rgb = im.convert("RGB")
            rgb.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            rgb.save(buf, format="JPEG", quality=88)
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        return f"data:image/jpeg;base64,{b64}"
    except Exception:
        try:
            mime = mimetypes.guess_type(path.name)[0] or "image/png"
            b64 = base64.b64encode(path.read_bytes()).decode("ascii")
            return f"data:{mime};base64,{b64}"
        except Exception as exc:
            logger.warning("Failed to encode reference image %s for LLM: %s", path, exc)
            return None


def _parse_prompt_json(raw: str) -> tuple[str | None, str | None]:
    """Parse JSON {positive_prompt, negative_prompt} from LLM output, with plain-text fallback."""
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text).strip()
    match = re.search(r"\{[\s\S]*\}", text)
    if match:
        try:
            obj = json.loads(match.group(0))
            if isinstance(obj, dict):
                pos = str(obj.get("positive_prompt") or "").strip()
                neg = str(obj.get("negative_prompt") or "").strip()
                if pos:
                    return pos, (neg or None)
        except Exception:
            pass
    cleaned = text.strip("`\"'")
    cleaned = re.sub(r"^(Positive\s*Prompt\s*:\s*)", "", cleaned, flags=re.IGNORECASE).strip()
    return (cleaned or None), None


async def _optimize_comfyui_prompt(
    *,
    characters: list[str],
    user_prompt: str,
    scene_context: str,
    char_profile: str,
    ref_images: list[tuple[str, Path]] | None = None,
) -> tuple[str | None, str | None, str]:
    """Call an isolated LLM session (with reference images if available) to produce positive & negative prompts."""
    llm_cfg = runtime.config.settings.llm
    if not llm_cfg.base_url or not llm_cfg.model:
        return None, None, "LLM 未配置，已回退为原始提示词出图"

    role_desc_map = {
        "face": "face, layered bangs/hairstyle, makeup, and East-Asian facial proportions",
        "bust": "bust volume / body proportions",
        "sheet": "full-body character identity, outfit details, hair color/length, and 3D CG rendering style",
    }
    ref_lines: list[str] = []
    encoded_refs: list[tuple[str, str, str]] = []
    for idx, (role, path) in enumerate(ref_images or [], start=1):
        tag = f"<image{idx}>"
        desc = role_desc_map.get(role, "character reference")
        ref_lines.append(f"- {tag} ({role}): {desc}")
        data_url = _encode_image_for_llm(path)
        if data_url:
            encoded_refs.append((tag, role, data_url))

    role_to_tag = {role: f"<image{idx}>" for idx, (role, _p) in enumerate(ref_images or [], start=1)}
    sheet_tag = role_to_tag.get("sheet") or "<image1>"
    face_tag = role_to_tag.get("face") or sheet_tag
    bust_tag = role_to_tag.get("bust")
    outfit_ref = sheet_tag

    anchor_lines = [
        f"   - Anchor the primary character identity, rendering style, hair length, hairstyle, outfit, accessories, ethnicity, and skin tone to {sheet_tag}."
    ]
    if face_tag != sheet_tag:
        anchor_lines.append(
            f"   - Anchor close-up facial features, bangs, makeup, and eye color to {face_tag} and {sheet_tag}."
        )
    if bust_tag:
        anchor_lines.append(
            f"   - Anchor ONLY bust volume / torso proportions to {bust_tag}. NEVER copy clothing, outfit, colors, or photographic style from {bust_tag}; all garments, accessories, and rendering style MUST come strictly from {sheet_tag} and {face_tag}."
        )

    system_prompt = (
        "You are an expert prompt engineer for QwenImage 2.1 (qwen_image_2.1_turbo) multi-reference image generation.\n"
        "You will inspect the provided reference images (<image1>, <image2>, <image3>...) along with the character profile, "
        "current scene context, and user request, and output a JSON object with exact keys:\n"
        '{"positive_prompt": "...", "negative_prompt": "..."}\n\n'
        "RULES FOR positive_prompt (English, 70-160 words, plain declarative sentences):\n"
        "0. Art Style & Medium Lock (FIRST SENTENCE):\n"
        f"   - Inspect the exact visual rendering medium of {sheet_tag} and {face_tag} (e.g. 3D CG semi-realistic donghua render vs. 2D anime illustration vs. real-world photograph) and state it explicitly at the very start of positive_prompt.\n"
        f"   - If {sheet_tag} or {face_tag} is a 3D CG / stylized character render (NOT a real-world photo), explicitly write '3D CG semi-realistic character render matching the exact CG art style, smooth stylized CG skin and stylized facial proportions of {sheet_tag} and {face_tag}, not a real-life photograph, not cosplay'.\n"
        "1. MUST LITERALLY INCLUDE the exact reference tags (<image1>, <image2>, <image3>...) in positive_prompt—NEVER omit them:\n"
        + "\n".join(anchor_lines)
        + "\n"
        "2. Complete Hair, Outfit & Accessories (OBSERVE FROM REFERENCE IMAGES):\n"
        f"   - Observe and explicitly describe the exact hair color, hair length, texture, and bangs/parting seen in {sheet_tag} and {face_tag}.\n"
        f"   - Inspect {outfit_ref} and {face_tag} from head to toe and list ALL visible garments and accessories (such as headwear, hairpins, earrings, neckwear, top, sleeves/armwear, waistwear, bottom/skirt, legwear) — include only items actually visible in the reference images.\n"
        f"   - If the user does NOT request changing clothes or exposure, keep all observed garments and accessories from {outfit_ref} and add 'worn naturally.'\n"
        f"   - If the user asks for PARTIAL exposure (e.g. exposing one breast, slipped strap, pulled-down top) WITHOUT full nudity: NEVER write 'worn naturally'. Keep all observed garments and accessories from {outfit_ref}, and clearly describe which side/part is pulled down or shifted aside so the requested area is bare while the rest remains covered.\n"
        "   - If the user explicitly requests a new outfit or full nudity, follow the user's instruction while preserving the character's face, hair, and unreplaced accessories.\n"
        "3. Describe pose, expression, camera framing (e.g. 'Half-body portrait from the top of the head down to the waist.'), and scene background with lighting matching the reference style.\n"
        "4. End with: 'Exactly two arms and two legs, natural five-fingered hands, consistent rendering style.'\n"
        "5. Avoid proper nouns like 'Spirit Hall' (use generic architectural terms), and do NOT add photography/film words ('film grain', 'DSLR', 'freckles', 'hard sunlight') unless the reference images themselves are real-world photographs.\n\n"
        "RULES FOR negative_prompt (comma-separated English tags):\n"
        "- Include general quality, anatomy, and censorship safeguards (lowres, bad anatomy, bad hands, missing fingers, extra digits, worst quality, low quality, blurry, censored, mosaic, bar censor), plus 'missing nipples' if any breast/nipple exposure is requested.\n"
        "- Dynamically add negative tags that prevent drifting away from THIS specific character's observed rendering style, ethnicity, hair length/style, or missing reference accessories, as well as anything contradicting the requested pose/exposure.\n"
        "- Output ONLY valid JSON, no extra commentary."
    )

    text_sections: list[str] = []
    if ref_lines:
        text_sections.append("Reference Image Slots:\n" + "\n".join(ref_lines))
    if characters:
        text_sections.append(f"Target Character(s): {', '.join(characters)}")
    if char_profile:
        text_sections.append(f"Character Reference Profile:\n{char_profile}")
    if scene_context:
        text_sections.append(f"Current Scene Context:\n{scene_context}")
    text_sections.append(
        f"User Description / Prompt Hint:\n{user_prompt or '(None provided — depict the character naturally in the current scene)'}"
    )
    user_text = "\n\n".join(text_sections)

    llm = runtime.get_llm()
    if encoded_refs:
        content_parts: list[dict[str, Any]] = []
        for tag, role, data_url in encoded_refs:
            content_parts.append({"type": "text", "text": f"Reference {tag} ({role}):"})
            content_parts.append({"type": "image_url", "image_url": {"url": data_url}})
        content_parts.append({"type": "text", "text": user_text})
        multimodal_messages: list[dict[str, Any]] = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": content_parts},
        ]
        try:
            content, _usage = await llm.complete_text(
                multimodal_messages,
                use_compaction=False,
                temperature=0.6,
                max_tokens=2048,
                reasoning_effort="low",
            )
            pos, neg = _parse_prompt_json(content)
            if pos:
                return pos, neg, ""
        except Exception as exc:
            logger.warning("Multimodal prompt optimization failed, falling back to text-only: %s", exc)

    try:
        content, _usage = await llm.complete_text(
            [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_text},
            ],
            use_compaction=False,
            temperature=0.6,
            max_tokens=2048,
            reasoning_effort="low",
        )
        pos, neg = _parse_prompt_json(content)
        if pos:
            return pos, neg, ""
        return None, None, "LLM 返回空提示词，已回退为原始提示词出图"
    except Exception as exc:
        logger.warning("ComfyUI prompt optimization failed: %s", exc)
        return None, None, f"提示词优化失败（{exc}），已回退为原始提示词出图"


def _delete_archive_media_file(asset_path: str | None) -> None:
    """Physically delete a superseded media file if it lives safely inside archive_root."""
    if not asset_path or not runtime.archive_exists():
        return
    if runtime.slots.delete_media_file(asset_path):
        logger.info("Deleted superseded archive media: %s", asset_path)


@router.post("/media/delete")
async def delete_media_attachment(req: DeleteMediaRequest):
    """Delete a generated media attachment from a message and physically remove its file."""
    runtime.ensure_current()
    if not runtime.archive_exists():
        raise HTTPException(status_code=400, detail="当前无有效存档")
    active = runtime.slots.get_active()
    ok, removed_path = runtime.slots.remove_media_from_message(
        active.branch_id,
        active.session_id,
        req.msg_id,
        index=req.index,
        asset_path=req.asset_path,
    )
    if not ok:
        raise HTTPException(status_code=404, detail="未找到对应的媒体附件")
    return {"ok": True, "deleted_asset_path": removed_path}


async def _run_media(
    provider,
    req: MediaRequest,
    branch_id: str = "",
    session_id: str = "",
    msg_id: str | None = None,
    *,
    replace_index: int | None = None,
    replace_asset_path: str | None = None,
):
    t0 = time.perf_counter()
    orig_raw_prompt = str(req.extra.get("user_prompt") or req.prompt_hint or req.scene_summary or "")
    orig_request_meta = {
        "kind": req.kind,
        "characters": list(req.characters),
        "scene_summary": req.scene_summary,
        "prompt_hint": str(req.extra.get("user_prompt") or req.prompt_hint or ""),
        "optimize_prompt": bool(req.extra.get("optimize_prompt")),
    }
    opt_note = ""
    if req.extra.get("optimize_prompt") and req.kind != "short_video":
        ref_images = (
            provider._resolve_reference_images(req)
            if hasattr(provider, "_resolve_reference_images")
            else []
        )
        pos_prompt, neg_prompt, opt_note = await _optimize_comfyui_prompt(
            characters=req.characters,
            user_prompt=str(req.extra.get("user_prompt") or ""),
            scene_context=str(req.extra.get("scene_context") or ""),
            char_profile=str(req.extra.get("char_profile") or ""),
            ref_images=ref_images,
        )
        if pos_prompt:
            req.extra["override_positive_prompt"] = pos_prompt
            req.prompt_hint = pos_prompt
            req.scene_summary = ""
        if neg_prompt:
            req.extra["negative_prompt"] = neg_prompt

    res = await (provider.generate_video(req) if req.kind == "short_video" else provider.generate_image(req))
    elapsed_ms = max(1, int(round((time.perf_counter() - t0) * 1000)))
    payload = res.model_dump()
    payload["raw_prompt"] = orig_raw_prompt
    payload["request_meta"] = orig_request_meta
    payload["duration_ms"] = elapsed_ms
    payload["created_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if opt_note and payload.get("message"):
        payload["message"] = f"{payload['message']}（{opt_note}）"
    if req.extra.get("optimize_prompt") and req.prompt_hint:
        payload["optimized_prompt"] = req.prompt_hint
    if res.status == "done" and branch_id and session_id and runtime.archive_exists():
        _ok, old_asset_path = runtime.slots.attach_media_to_message(
            branch_id,
            session_id,
            msg_id,
            payload,
            replace_index=replace_index,
            replace_asset_path=replace_asset_path,
        )
        if old_asset_path and old_asset_path != payload.get("asset_path"):
            _delete_archive_media_file(old_asset_path)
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
