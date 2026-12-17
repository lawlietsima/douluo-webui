from __future__ import annotations

import hashlib
import logging
import os
import re
import shutil
from datetime import datetime
from pathlib import Path
from typing import Iterable


class FileGuardError(Exception):
    """Base error for file guard violations."""


class ForbiddenPathError(FileGuardError):
    """Raised when accessing or writing a forbidden or out-of-bounds path (HTTP 403)."""


class ArchiveConflictError(FileGuardError):
    """Raised when an external edit modified tracked archive files (HTTP 409)."""

    def __init__(self, changed_files: list[str]):
        self.changed_files = changed_files
        super().__init__(f"检测到外部修改冲突：{', '.join(changed_files)}")


# Fixed newline mapping per Section 3.1
FORCED_NEWLINES: dict[str, str] = {
    "01_主控与世界观.txt": "\n",
    "02_人物志.txt": "\r\n",
    "03_写法与素材.txt": "\n",
}

CANONICAL_TEXT_FILES: set[str] = {
    "01_主控与世界观.txt",
    "02_人物志.txt",
    "03_写法与素材.txt",
    "04_尺度与情缘档.txt",
}

SECRET_REL_PATH = "_主线底牌.md"

# Absolute write-forbidden relative prefixes / exact paths (normalized with '/')
FORBIDDEN_WRITE_EXACT: set[str] = {
    "AGENTS.md",
    "_主线底牌.md",
    "_跑团规则.md",
    "_跑团索引.md",
    "_玩家指令卡.md",
    "影像/_角色图总目.md",
    "影像/衣装卡/_衣柜.md",
    "影像/换装菜单.md",
}

FORBIDDEN_WRITE_PREFIXES: tuple[str, ...] = (
    "影像/_脸模",
    "影像/角色图",
    "影像/成片",
)

# Read-only static media proxy whitelist
ALLOWED_MEDIA_PROXY_PREFIXES: tuple[str, ...] = (
    "影像/角色图",
    "影像/剧情图",
)


def _normalize_rel(rel: str) -> str:
    cleaned = rel.replace("\\", "/").strip()
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned.strip("/")


class SecretRedactionFilter(logging.Filter):
    """Logging filter that strips any accidental occurrence of secret file lines."""

    def __init__(self) -> None:
        super().__init__()
        self._secret_snippets: list[str] = []

    def update_secret_text(self, text: str) -> None:
        lines = [line.strip() for line in text.splitlines() if len(line.strip()) >= 8]
        self._secret_snippets = lines[:200]

    def redact(self, message: str) -> str:
        if not message or not self._secret_snippets:
            return message
        out = message
        for snippet in self._secret_snippets:
            if snippet in out:
                out = out.replace(snippet, "[REDACTED_SECRET]")
        return out

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = self.redact(record.msg)
        if record.args:
            if isinstance(record.args, tuple):
                record.args = tuple(
                    self.redact(a) if isinstance(a, str) else a for a in record.args
                )
            elif isinstance(record.args, dict):
                record.args = {
                    k: self.redact(v) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
        return True


secret_log_filter = SecretRedactionFilter()


class FileGuard:
    """Enforces Section 3.1 & 3.2 security, encoding, newline, backup, and atomicity rules."""

    def __init__(self, archive_root: str | Path) -> None:
        self.root = Path(archive_root).resolve()
        self._original_newlines: dict[str, str] = {}
        self._tracked_hashes: dict[str, str] = {}
        self._tracked_mtimes: dict[str, float] = {}

    def resolve_safe(self, rel_path: str | Path) -> tuple[Path, str]:
        """Resolve a relative path within archive_root, rejecting traversal or escape."""
        rel_str = str(rel_path)
        if os.path.isabs(rel_str):
            candidate = Path(rel_str).resolve()
        else:
            candidate = (self.root / rel_str).resolve()

        try:
            rel_to_root = candidate.relative_to(self.root)
        except ValueError as exc:
            raise ForbiddenPathError(f"路径越权，禁止访问根目录之外的路径: {rel_path}") from exc

        norm_rel = _normalize_rel(rel_to_root.as_posix())
        return candidate, norm_rel

    def _is_secret_path(self, norm_rel: str) -> bool:
        return norm_rel.lower() == SECRET_REL_PATH.lower()

    def _check_write_allowed(self, norm_rel: str) -> None:
        if self._is_secret_path(norm_rel):
            raise ForbiddenPathError("禁止写入底牌文件")
        if norm_rel in FORBIDDEN_WRITE_EXACT:
            raise ForbiddenPathError(f"该文件为只读或绝对禁写: {norm_rel}")
        for prefix in FORBIDDEN_WRITE_PREFIXES:
            if norm_rel == prefix or norm_rel.startswith(prefix + "/"):
                raise ForbiddenPathError(f"命中资产保护禁写目录: {norm_rel}")
        # 影像/衣装卡/*.md 绝对禁写
        if norm_rel.startswith("影像/衣装卡/") and norm_rel.lower().endswith(".md"):
            raise ForbiddenPathError(f"命中衣装卡禁写规则: {norm_rel}")

    def read_text(self, rel_path: str | Path, *, allow_missing: bool = False) -> str:
        """General safe text read. Explicitly blocks `_主线底牌.md`."""
        full_path, norm_rel = self.resolve_safe(rel_path)
        if self._is_secret_path(norm_rel):
            raise ForbiddenPathError("禁止通过通用接口读取底牌文件")
        if not full_path.exists():
            if allow_missing:
                return ""
            raise FileNotFoundError(f"文件不存在: {norm_rel}")
        raw_bytes = full_path.read_bytes()
        text = raw_bytes.decode("utf-8-sig")
        if "\r\n" in text:
            self._original_newlines[norm_rel] = "\r\n"
        elif "\n" in text:
            self._original_newlines[norm_rel] = "\n"
        return text

    def read_secret_for_llm(self) -> str:
        """Isolated internal-only reader for `_主线底牌.md` used solely during LLM assembly."""
        full_path, norm_rel = self.resolve_safe(SECRET_REL_PATH)
        if not full_path.exists():
            return ""
        text = full_path.read_bytes().decode("utf-8-sig")
        secret_log_filter.update_secret_text(text)
        return text

    def _determine_newline(self, norm_rel: str, full_path: Path) -> str:
        if norm_rel in FORCED_NEWLINES:
            return FORCED_NEWLINES[norm_rel]
        if norm_rel.startswith("_webui_data/"):
            return "\n"
        if norm_rel in self._original_newlines:
            return self._original_newlines[norm_rel]
        if full_path.exists():
            sample = full_path.read_bytes()
            if b"\r\n" in sample:
                self._original_newlines[norm_rel] = "\r\n"
                return "\r\n"
        return "\n"

    def _backup_canonical_file(self, full_path: Path, norm_rel: str) -> Path | None:
        if norm_rel not in CANONICAL_TEXT_FILES or not full_path.exists():
            return None
        backup_dir = self.root / "_备份"
        backup_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M")
        base_name = full_path.name
        candidate = backup_dir / f"{base_name}.bak-{stamp}.txt"
        if candidate.exists():
            stamp_sec = datetime.now().strftime("%Y%m%d-%H%M%S")
            candidate = backup_dir / f"{base_name}.bak-{stamp_sec}.txt"
            idx = 1
            while candidate.exists():
                candidate = backup_dir / f"{base_name}.bak-{stamp_sec}-{idx}.txt"
                idx += 1
        shutil.copy2(full_path, candidate)
        return candidate

    def write_text_atomic(self, rel_path: str | Path, content: str) -> str:
        """
        Safely write UTF-8 (no BOM) text with enforced newline, mandatory backup for 01-04,
        and atomic temp-file + fsync + os.replace. Returns sha256 hex digest.
        """
        full_path, norm_rel = self.resolve_safe(rel_path)
        self._check_write_allowed(norm_rel)

        # Strip BOM if present
        cleaned = content.lstrip("\ufeff")
        # Normalize line endings first to \n then convert to target newline
        cleaned = cleaned.replace("\r\n", "\n").replace("\r", "\n")
        target_nl = self._determine_newline(norm_rel, full_path)
        if target_nl != "\n":
            cleaned = cleaned.replace("\n", target_nl)

        # Mandatory pre-write backup for 01-04 canonical files
        self._backup_canonical_file(full_path, norm_rel)

        full_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = full_path.parent / f".{full_path.name}.tmp"
        encoded = cleaned.encode("utf-8")

        with open(tmp_path, "wb") as f:
            f.write(encoded)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, full_path)

        digest = hashlib.sha256(encoded).hexdigest()
        if norm_rel in ("跑团存档.md", "支线台账.md"):
            self._tracked_hashes[norm_rel] = f"sha256:{digest}"
            self._tracked_mtimes[norm_rel] = full_path.stat().st_mtime
        return f"sha256:{digest}"

    def delete_safe(self, rel_path: str | Path) -> None:
        """Safely delete a file or directory only inside `_webui_data/`."""
        full_path, norm_rel = self.resolve_safe(rel_path)
        self._check_write_allowed(norm_rel)
        if not norm_rel.startswith("_webui_data/"):
            raise ForbiddenPathError(f"仅允许删除 _webui_data 内的文件: {norm_rel}")
        if full_path.is_dir():
            shutil.rmtree(full_path)
        elif full_path.exists():
            full_path.unlink()

    def resolve_media_asset(self, rel_ref: str) -> Path:
        """Strictly allow read-only static proxy for `影像/角色图/` and `影像/剧情图/`."""
        full_path, norm_rel = self.resolve_safe(rel_ref)
        if self._is_secret_path(norm_rel):
            raise ForbiddenPathError("禁止访问底牌文件")
        allowed = any(
            norm_rel == prefix or norm_rel.startswith(prefix + "/")
            for prefix in ALLOWED_MEDIA_PROXY_PREFIXES
        )
        if not allowed:
            raise ForbiddenPathError(f"媒体代理仅放行角色图与剧情图目录: {norm_rel}")
        if not full_path.exists() or not full_path.is_file():
            raise FileNotFoundError(f"媒体资源不存在: {norm_rel}")
        return full_path

    def compute_file_hash(self, rel_path: str | Path) -> str | None:
        full_path, norm_rel = self.resolve_safe(rel_path)
        if self._is_secret_path(norm_rel):
            raise ForbiddenPathError("禁止读取底牌哈希")
        if not full_path.exists():
            return None
        digest = hashlib.sha256(full_path.read_bytes()).hexdigest()
        return f"sha256:{digest}"

    def snapshot_archive_hashes(self, tracked: Iterable[str] = ("跑团存档.md", "支线台账.md")) -> dict[str, str]:
        hashes: dict[str, str] = {}
        for name in tracked:
            full_path, norm_rel = self.resolve_safe(name)
            if full_path.exists():
                h = self.compute_file_hash(norm_rel)
                if h:
                    hashes[norm_rel] = h
                    self._tracked_hashes[norm_rel] = h
                    self._tracked_mtimes[norm_rel] = full_path.stat().st_mtime
        return hashes

    def check_external_conflicts(
        self,
        expected_hashes: dict[str, str] | None = None,
        tracked: Iterable[str] = ("跑团存档.md", "支线台账.md"),
    ) -> list[str]:
        """Compare on-disk hashes against expected hashes; returns list of externally modified files."""
        ref = expected_hashes if expected_hashes is not None else self._tracked_hashes
        if not ref:
            return []
        changed: list[str] = []
        for name in tracked:
            norm_rel = _normalize_rel(name)
            expected = ref.get(norm_rel)
            if not expected:
                continue
            current = self.compute_file_hash(norm_rel)
            if current and current != expected:
                changed.append(norm_rel)
        return changed
