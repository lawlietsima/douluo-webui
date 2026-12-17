from __future__ import annotations

import logging
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from .file_guard import FileGuard

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class SliceRef:
    filename: str
    start_line: int
    end_line: int
    tag: str = ""

    @property
    def label(self) -> str:
        return f"{self.filename}:{self.start_line}-{self.end_line}"


ALLOWED_SLICE_FILES = {
    "01_主控与世界观.txt",
    "02_人物志.txt",
    "03_写法与素材.txt",
    "04_尺度与情缘档.txt",
}

# Match patterns like `02_人物志.txt:120-210`, `02_人物志.txt L120-210`, `02_人物志.txt (120-210)`
SLICE_PATTERN = re.compile(
    r"(0[1-4]_[^\s:：()（）\[\]|]+\.txt)\s*(?:[:：]|\s*L|\s*行|\s*[（(])?\s*(\d+)\s*[-–~至]\s*(\d+)"
)
# Match table rows under a `## 01_主控与世界观.txt` heading: `| 十六、开局流程 | 567-578 | 309 |`
TABLE_RANGE_ROW = re.compile(
    r"^\s*\|\s*([^|]+?)\s*\|\s*(\d+)\s*[-–~至]\s*(\d+)\s*\|"
)
HEADING_FILE_PATTERN = re.compile(r"(0[1-4]_[^\s:：()（）\[\]|]+\.txt)")


class IndexSlicer:
    """
    Parses `_跑团索引.md`, slices `01-04` by line ranges with deterministic sorting
    (filename, start_line) for prefix-cache stability, and invokes `跑团索引.py`.
    """

    def __init__(self, guard: FileGuard) -> None:
        self.guard = guard
        self._last_seen_turn: dict[str, int] = {}
        self._cached_index: dict[str, list[SliceRef]] = {}

    def parse_index(self) -> dict[str, list[SliceRef]]:
        raw = self.guard.read_text("_跑团索引.md", allow_missing=True)
        if not raw.strip():
            return self._cached_index

        entries: dict[str, list[SliceRef]] = {}
        current_key = ""
        current_file = ""

        for line in raw.splitlines():
            heading_m = re.match(r"^#{1,6}\s+(.+?)\s*$", line)
            if heading_m:
                heading_text = heading_m.group(1).strip(" *`")
                current_key = heading_text
                fm = HEADING_FILE_PATTERN.search(heading_text)
                if fm and fm.group(1) in ALLOWED_SLICE_FILES:
                    current_file = fm.group(1)
                elif line.startswith("## "):
                    current_file = ""
                continue

            refs = list(SLICE_PATTERN.finditer(line))
            if refs:
                # Try to detect inline entity key before the slice reference
                inline_key = ""
                m_bullet = re.match(r"^\s*[-*|]\s*\*{0,2}([^：:|（(\s]{1,20})\*{0,2}", line)
                if m_bullet:
                    cand = m_bullet.group(1).strip(" *`")
                    if cand and not cand.startswith("0"):
                        inline_key = cand

                key = inline_key or current_key or "通用"
                bucket = entries.setdefault(key, [])
                for m in refs:
                    fname = m.group(1)
                    if fname not in ALLOWED_SLICE_FILES:
                        continue
                    s_line = max(1, int(m.group(2)))
                    e_line = max(s_line, int(m.group(3)))
                    ref = SliceRef(filename=fname, start_line=s_line, end_line=e_line, tag=key)
                    if ref not in bucket:
                        bucket.append(ref)
                continue

            # Parse markdown table rows under `## 01_主控与世界观.txt` etc.
            if current_file:
                tm = TABLE_RANGE_ROW.match(line)
                if tm:
                    sec_name = tm.group(1).strip(" *`")
                    if sec_name and sec_name not in ("节", "条目", "文件"):
                        s_line = max(1, int(tm.group(2)))
                        e_line = max(s_line, int(tm.group(3)))
                        ref = SliceRef(
                            filename=current_file,
                            start_line=s_line,
                            end_line=e_line,
                            tag=sec_name,
                        )
                        bucket = entries.setdefault(sec_name, [])
                        if ref not in bucket:
                            bucket.append(ref)

        if entries:
            self._cached_index = entries
        return entries

    def select_slices(
        self,
        present_characters: list[str],
        user_input: str,
        current_turn: int,
        scene_tags: list[str] | None = None,
        ttl_turns: int = 3,
    ) -> tuple[list[SliceRef], list[dict[str, str]]]:
        """
        Gated L0/L1/L2 slice selection:
        - Updates last_seen_turn for present characters.
        - Evicts departed characters older than `ttl_turns`.
        - Matches `02_人物志.txt` for active/mentioned characters, and `03`/`04` only when scene tags match.
        - Sorts strictly by `(filename, start_line, end_line)` to maximize prefix cache hit rate.
        """
        index = self.parse_index()
        if not index:
            return [], []

        for ch in present_characters:
            self._last_seen_turn[ch] = current_turn

        # Active characters = present + recently departed within TTL
        active_keys: set[str] = set(present_characters)
        expired = [
            ch for ch, last_t in self._last_seen_turn.items()
            if ch not in present_characters and (current_turn - last_t) > ttl_turns
        ]
        for ch in expired:
            self._last_seen_turn.pop(ch, None)

        for ch in self._last_seen_turn:
            active_keys.add(ch)

        # Also match any index key explicitly mentioned in user_input
        for key in index:
            if len(key) >= 2 and key in user_input:
                active_keys.add(key)

        scene_tag_set = set(scene_tags or [])
        allow_l2 = bool(scene_tag_set) or any(
            kw in user_input for kw in ("亲密", "情缘", "尺度", "战斗", "魂技", "描写", "素材")
        )

        selected: set[SliceRef] = set()
        for key, refs in index.items():
            matched = any(ak in key or key in ak for ak in active_keys)
            if not matched and scene_tag_set:
                matched = any(st in key for st in scene_tag_set)
            if not matched:
                continue
            for ref in refs:
                if ref.filename in ("03_写法与素材.txt", "04_尺度与情缘档.txt") and not allow_l2:
                    continue
                selected.add(ref)

        # Deterministic sort by (filename, start_line, end_line)
        ordered_refs = sorted(selected, key=lambda r: (r.filename, r.start_line, r.end_line))
        # Merge overlapping ranges on the same file
        merged: list[SliceRef] = []
        for ref in ordered_refs:
            if merged and merged[-1].filename == ref.filename and ref.start_line <= merged[-1].end_line + 1:
                prev = merged[-1]
                merged[-1] = SliceRef(
                    filename=prev.filename,
                    start_line=prev.start_line,
                    end_line=max(prev.end_line, ref.end_line),
                    tag=prev.tag,
                )
            else:
                merged.append(ref)

        loaded_blocks: list[dict[str, str]] = []
        for ref in merged:
            text = self.read_slice(ref)
            if text:
                loaded_blocks.append({"label": ref.label, "content": text})

        return merged, loaded_blocks

    def select_opening_slices(self, max_chars: int = 24000) -> tuple[list[SliceRef], list[dict[str, str]]]:
        """
        Load core opening sections from `01_主控与世界观.txt` (especially `十六、开局流程`,
        `十七、伴生器灵`, `十八、伴生魂兽`, and world overview) via `_跑团索引.md`,
        falling back to direct scan if index entries are absent.
        """
        refs: list[SliceRef] = []
        blocks: list[dict[str, str]] = []
        index = self.parse_index()

        # 1. Prefer targeted 01 opening sections from `_跑团索引.md` so `十六、开局流程` is never truncated
        priority_01_kws = ("开局流程", "伴生器灵", "伴生魂兽", "世界总览", "武魂", "三条主轴", "运行前提")
        picked_01: set[SliceRef] = set()
        for key, k_refs in index.items():
            if any(kw in key for kw in priority_01_kws):
                for r in k_refs:
                    if r.filename == "01_主控与世界观.txt":
                        picked_01.add(r)

        if picked_01:
            total = 0
            for ref in sorted(picked_01, key=lambda r: (r.start_line, r.end_line)):
                chunk = self.read_slice(ref)
                if not chunk:
                    continue
                if total + len(chunk) > max_chars and blocks:
                    continue
                refs.append(ref)
                blocks.append({"label": f"{ref.label} ({ref.tag})" if ref.tag else ref.label, "content": chunk})
                total += len(chunk)
        else:
            # Fallback: load `01_主控与世界观.txt` from start up to max_chars
            raw_01 = self.guard.read_text("01_主控与世界观.txt", allow_missing=True)
            if raw_01.strip():
                lines = raw_01.splitlines()
                acc: list[str] = []
                total = 0
                end_line = 0
                for idx, ln in enumerate(lines, start=1):
                    if total + len(ln) + 1 > max_chars and acc:
                        break
                    acc.append(ln)
                    total += len(ln) + 1
                    end_line = idx
                if acc:
                    ref = SliceRef(filename="01_主控与世界观.txt", start_line=1, end_line=end_line, tag="开局设定")
                    refs.append(ref)
                    blocks.append({"label": ref.label, "content": "\n".join(acc)})

        # 2. Also pull any explicit opening/creation entries from other files (if indexed)
        opening_kws = ("开局", "主控", "世界观", "建卡", "起名", "创建", "序章")
        extra_refs: set[SliceRef] = set()
        for key, k_refs in index.items():
            if any(kw in key for kw in opening_kws):
                for r in k_refs:
                    if r.filename != "01_主控与世界观.txt":
                        extra_refs.add(r)

        for ref in sorted(extra_refs, key=lambda r: (r.filename, r.start_line, r.end_line)):
            chunk = self.read_slice(ref)
            if chunk:
                refs.append(ref)
                blocks.append({"label": ref.label, "content": chunk})

        return refs, blocks

    def read_slice(self, ref: SliceRef) -> str:
        if ref.filename not in ALLOWED_SLICE_FILES:
            return ""
        raw = self.guard.read_text(ref.filename, allow_missing=True)
        if not raw:
            return ""
        lines = raw.splitlines()
        s_idx = max(0, ref.start_line - 1)
        e_idx = min(len(lines), ref.end_line)
        return "\n".join(lines[s_idx:e_idx])

    def lookup_character_profile(self, character_name: str) -> str:
        """0-token local lookup for `查看 {角色}` command."""
        index = self.parse_index()
        matched_refs: list[SliceRef] = []
        for key, refs in index.items():
            if character_name in key or key in character_name:
                matched_refs.extend(refs)
        ordered = sorted(set(matched_refs), key=lambda r: (r.filename, r.start_line))
        if not ordered:
            return f"未在 `_跑团索引.md` 中找到角色「{character_name}」的索引条目。"
        parts = []
        for ref in ordered:
            chunk = self.read_slice(ref)
            if chunk:
                parts.append(f"### {ref.label}\n{chunk}")
        return "\n\n".join(parts) if parts else f"角色「{character_name}」对应片段为空。"

    def rebuild_index(self, timeout_sec: int = 20) -> tuple[bool, str]:
        """Run `跑团索引.py` in archive_root; never raises on failure (non-fatal warning)."""
        script_path = self.guard.root / "跑团索引.py"
        if not script_path.exists():
            return True, "未检测到 跑团索引.py，跳过索引重建。"
        try:
            proc = subprocess.run(
                [sys.executable, str(script_path)],
                cwd=str(self.guard.root),
                capture_output=True,
                text=True,
                timeout=timeout_sec,
                check=False,
            )
            if proc.returncode != 0:
                msg = f"跑团索引.py 返回非零退出码 ({proc.returncode}): {(proc.stderr or proc.stdout).strip()[:200]}"
                logger.warning(msg)
                return False, msg
            self.parse_index()
            return True, "索引已重建"
        except subprocess.TimeoutExpired:
            msg = f"跑团索引.py 执行超时（>{timeout_sec}s），已保留上一版有效索引。"
            logger.warning(msg)
            return False, msg
        except Exception as exc:
            msg = f"跑团索引.py 执行异常: {exc}"
            logger.warning(msg)
            return False, msg
