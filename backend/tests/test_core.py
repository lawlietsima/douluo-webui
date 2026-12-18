from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.episode_manager import EpisodeManager
from app.file_guard import FileGuard, ForbiddenPathError, secret_log_filter
from app.index_slicer import IndexSlicer
from app.main import app
from app.patch_processor import StreamPatchInterceptor, apply_inventory_patch, parse_state_patch
from app.runtime import runtime
from app.schemas import ChatMessage, EpisodeSettings, EpisodeSummary, InventoryItem, StatePatch, TokenUsage
from app.slot_manager import SlotManager


def _seed_archive(root: Path) -> None:
    (root / "_跑团规则.md").write_text("# 规则\n保持分步停等。", encoding="utf-8")
    (root / "_主线底牌.md").write_text("绝密底牌内容：幕后黑手是长老X。", encoding="utf-8")
    (root / "跑团存档.md").write_text(
        "# 跑团存档\n\n- 当前回合：1\n- 当前地点：天斗城·西市\n- 当前时间：第1日·午时\n- 在场人物：小舞\n\n## 主角面板\n- 姓名：唐三\n- 魂力：29级\n",
        encoding="utf-8",
    )
    (root / "支线台账.md").write_text(
        "# 支线台账\n\n## 进行中\n- **夜探旧仓**（进行中）：待查明管家行踪\n",
        encoding="utf-8",
    )
    (root / "_跑团索引.md").write_text(
        "# 角色聚合索引\n- 小舞：02_人物志.txt:1-3\n- 战斗描写：03_写法与素材.txt:1-2\n",
        encoding="utf-8",
    )
    (root / "01_主控与世界观.txt").write_bytes("第一行\n第二行\n".encode("utf-8"))
    (root / "02_人物志.txt").write_bytes("小舞设定1\r\n小舞设定2\r\n小舞设定3\r\n".encode("utf-8"))
    (root / "03_写法与素材.txt").write_bytes("战斗素材1\n战斗素材2\n".encode("utf-8"))
    (root / "AGENTS.md").write_text("agents spec", encoding="utf-8")
    (root / "影像" / "衣装卡").mkdir(parents=True, exist_ok=True)
    (root / "影像" / "衣装卡" / "_衣柜.md").write_text("# 衣柜\n- 蓝银常服\n", encoding="utf-8")
    (root / "影像" / "角色图" / "小舞").mkdir(parents=True, exist_ok=True)
    (root / "影像" / "角色图" / "小舞" / "01.png").write_bytes(b"\x89PNG\r\n\x1a\n")


def test_file_guard_newlines_backups_and_forbidden_paths(tmp_path: Path):
    _seed_archive(tmp_path)
    guard = FileGuard(tmp_path)

    # 01/03 forced LF without BOM; 02 forced CRLF without BOM
    guard.write_text_atomic("01_主控与世界观.txt", "\ufeffA\r\nB\r\n")
    raw_01 = (tmp_path / "01_主控与世界观.txt").read_bytes()
    assert not raw_01.startswith(b"\xef\xbb\xbf")
    assert b"\r\n" not in raw_01 and raw_01 == b"A\nB\n"

    guard.write_text_atomic("02_人物志.txt", "\ufeffX\nY\n")
    raw_02 = (tmp_path / "02_人物志.txt").read_bytes()
    assert not raw_02.startswith(b"\xef\xbb\xbf")
    assert raw_02 == b"X\r\nY\r\n"

    # Backup generated for canonical files
    backups = list((tmp_path / "_备份").glob("01_主控与世界观.txt.bak-*.txt"))
    assert len(backups) == 1

    # Forbidden write paths
    for forbidden in (
        "AGENTS.md",
        "影像/_脸模/a.png",
        "影像/角色图/小舞/01.png",
        "影像/衣装卡/小舞.md",
        "影像/成片/clip.mp4",
        "_主线底牌.md",
        "../escape.txt",
    ):
        with pytest.raises(ForbiddenPathError):
            guard.write_text_atomic(forbidden, "bad")

    # Secret isolation
    with pytest.raises(ForbiddenPathError):
        guard.read_text("_主线底牌.md")
    secret = guard.read_secret_for_llm()
    assert "幕后黑手是长老X" in secret
    assert "幕后黑手是长老X" not in secret_log_filter.redact(f"log: {secret}")

    # External conflict detection
    hashes = guard.snapshot_archive_hashes()
    assert guard.check_external_conflicts(hashes) == []
    (tmp_path / "跑团存档.md").write_text("# 跑团存档\n- 当前回合：99\n", encoding="utf-8")
    assert guard.check_external_conflicts(hashes) == ["跑团存档.md"]


def test_stream_patch_interceptor_and_inventory():
    interceptor = StreamPatchInterceptor()
    chunks = [
        "夜色沉沉，",
        "巷口传来脚步声。\n<<<STA",
        'TE_PATCH>>>\n{"turn_advance": 1, "items_added": [{"name": "火漆密信", "category": "clue", "quantity": 1}],}\n<<<END_STATE_PATCH>>>',
    ]
    visible = "".join(interceptor.feed(c) for c in chunks)
    tail, narrative, raw_patch = interceptor.flush()
    visible += tail

    assert "STATE_PATCH" not in visible
    assert "夜色沉沉，巷口传来脚步声。" == narrative

    patch, warn = parse_state_patch(raw_patch)
    assert warn is None
    assert patch is not None
    inv, notes = apply_inventory_patch([], patch)
    assert len(inv) == 1 and inv[0].name == "火漆密信"
    assert "+火漆密信 x1" in notes

    # Bad JSON fallback never crashes
    bad_patch, bad_warn = parse_state_patch("{broken json")
    assert bad_patch is None and bad_warn is not None

    # Messy LLM patch with nulls, Chinese categories, and string entries should still succeed
    messy_json = (
        '{"turn_advance": null, "present_add": null, "pc_updates": null, '
        '"items_added": [{"name": "短刃", "category": "武器", "quantity": null}], '
        '"quest_updates": ["创角第一屏"], "outfit_changes": null, "media_intent": "none"}'
    )
    messy_patch, messy_warn = parse_state_patch(messy_json)
    assert messy_warn is None and messy_patch is not None
    assert messy_patch.turn_advance == 0
    assert messy_patch.items_added[0].category == "equipment"
    assert messy_patch.quest_updates[0].name == "创角第一屏"


@pytest.mark.asyncio
async def test_episode_compaction_failure_protection_and_slot_fork(tmp_path: Path):
    _seed_archive(tmp_path)
    guard = FileGuard(tmp_path)
    slots = SlotManager(guard)
    slicer = IndexSlicer(guard)
    ep_mgr = EpisodeManager(guard, slots, slicer)

    slots.append_session_message(
        "main",
        "ep_01",
        ChatMessage(msg_id="m1", turn=1, episode=1, role="user", channel="ic", content="潜入旧仓"),
    )
    slots.append_session_message(
        "main",
        "ep_01",
        ChatMessage(msg_id="m2", turn=1, episode=1, role="assistant", channel="ic", content="你拿到了密信。"),
    )
    slots.save_inventory("main", [InventoryItem(id="i1", name="火漆密信", category="clue", quantity=1)])

    class FailingLLM:
        async def complete_json(self, messages, *, use_compaction=True):
            return "NOT_VALID_JSON", TokenUsage()

    with pytest.raises(RuntimeError):
        await ep_mgr.generate_compaction_draft(FailingLLM())  # type: ignore[arg-type]

    # Active episode must remain 1 and messages intact
    assert slots.get_active().episode == 1
    assert len(slots.read_session_messages("main", "ep_01")) == 2

    # Commit valid summary -> creates auto_ep01, appends volumes.json, opens ep_02
    summary = EpisodeSummary(
        episode=1,
        turn_range="T1-T1",
        title="夜探旧仓",
        volume_digest=["潜入旧仓取得密信。"],
        scene_end_snapshot="刚退入后巷。",
    )
    res = ep_mgr.commit_episode_reset(summary, EpisodeSettings())
    assert res["new_active"]["episode"] == 2
    assert len(slots.get_volumes("main")) == 1

    # Mutate inventory in ep_02 then fork-load auto_ep01
    slots.save_inventory("main", [])
    load_res = slots.load_slot("auto_ep01", mode="fork", branch_name="分叉线")
    new_branch = load_res["branch_id"]
    assert new_branch != "main"
    assert len(slots.get_inventory(new_branch)) == 1
    assert len(slots.get_inventory("main")) == 0  # original branch untouched
    assert any(s.slot_id == "auto_before_load" for s in slots.list_slots("main"))

    # Deleting auto_before_load is forbidden
    with pytest.raises(ForbiddenPathError):
        slots.delete_slot("auto_before_load")

    # Export zip must not contain secret or settings.json
    zbytes = slots.export_branch_zip(new_branch)
    with zipfile.ZipFile(io.BytesIO(zbytes), "r") as zf:
        names = zf.namelist()
        assert not any("_主线底牌.md" in n or "settings.json" in n for n in names)


def test_api_endpoints_and_zero_token_commands(tmp_path: Path, monkeypatch):
    _seed_archive(tmp_path)
    monkeypatch.setattr("app.config.LOCAL_FALLBACK_CONFIG", tmp_path / ".local_settings.json")
    runtime.config.update(
        {
            "archive_root": str(tmp_path),
            "media": {"enabled": False, "provider_type": "noop"},
            "tts": {"enabled": False, "provider_type": "noop"},
        }
    )
    runtime.refresh_archive_root()

    client = TestClient(app)

    r_state = client.get("/api/state")
    assert r_state.status_code == 200
    assert "幕后黑手是长老X" not in r_state.text
    assert r_state.json()["archive_exists"] is True

    r_cmd = client.get("/api/commands/面板")
    assert r_cmd.status_code == 200
    assert r_cmd.json()["token_cost"] == 0
    assert "唐三" in r_cmd.json()["markdown"]

    r_media = client.post("/api/media/trigger", json={"kind": "scene"})
    assert r_media.status_code == 200
    assert r_media.json()["status"] == "disabled"

    r_tts = client.post("/api/tts/speak", json={"character": "小舞", "text": "小心！"})
    assert r_tts.status_code == 200
    assert r_tts.json()["status"] == "disabled"

    r_secret = client.get("/api/assets/file", params={"ref": "_主线底牌.md"})
    assert r_secret.status_code == 403

    r_portrait = client.get("/api/assets/file", params={"ref": "影像/角色图/小舞/01.png"})
    assert r_portrait.status_code == 200


@pytest.mark.asyncio
async def test_llm_discover_models_from_ip_port(monkeypatch):
    from app.providers.llm_adapter import LLMAdapter, normalize_base_url
    from app.schemas import LLMConfig

    assert normalize_base_url("127.0.0.1:11434") == "http://127.0.0.1:11434"
    assert normalize_base_url("http://192.168.1.5:8000/") == "http://192.168.1.5:8000"

    class FakeResp:
        status_code = 200

        def json(self):
            return {"data": [{"id": "qwen2.5:14b"}, {"id": "deepseek-r1:14b"}]}

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url, headers=None):
            assert url == "http://127.0.0.1:11434/v1/models"
            return FakeResp()

    monkeypatch.setattr("app.providers.llm_adapter.httpx.AsyncClient", FakeClient)
    adapter = LLMAdapter(LLMConfig())
    res = await adapter.discover_models("127.0.0.1:11434")
    assert res["ok"] is True
    assert res["resolved_base_url"] == "http://127.0.0.1:11434/v1"
    assert res["models"] == ["deepseek-r1:14b", "qwen2.5:14b"]


def test_new_game_reset_and_opening_slices(tmp_path: Path):
    _seed_archive(tmp_path)
    guard = FileGuard(tmp_path)
    slots = SlotManager(guard)
    slicer = IndexSlicer(guard)

    # Opening slices must load 01_主控与世界观.txt
    refs, blocks = slicer.select_opening_slices()
    assert any(r.filename == "01_主控与世界观.txt" for r in refs)
    assert any("第一行" in b["content"] for b in blocks)

    # Start new game resets to T0 and backs up existing save to auto_before_load
    res = slots.start_new_game(mode="new_branch", branch_name="测试新档")
    assert res["active"]["total_turn"] == 0
    assert res["active"]["episode"] == 1
    assert any(s.slot_id == "auto_before_load" for s in slots.list_slots("main"))
    assert "未命名" in guard.read_text("跑团存档.md")


def test_ui_block_interception_and_fallback_parser():
    from app.patch_processor import extract_fallback_ui_block, parse_ui_block

    # 1. Explicit <<<UI_BLOCK>>> + <<<STATE_PATCH>>> interception
    itc = StreamPatchInterceptor()
    raw_stream = (
        "欢迎来到诺丁城。\n"
        '<<<UI_BLOCK>>>\n{"title": "创角第一屏", "choice_groups": [{"key": "出身", "title": "出身", "options": [{"id": "1", "label": "诺丁城贫民"}]}]}\n<<<END_UI_BLOCK>>>\n'
        '<<<STATE_PATCH>>>\n{"turn_advance": 0}\n<<<END_STATE_PATCH>>>'
    )
    vis = itc.feed(raw_stream)
    tail, narrative, raw_patch, raw_ui = itc.flush_all()
    assert "UI_BLOCK" not in (vis + tail)
    assert "STATE_PATCH" not in (vis + tail)
    assert narrative == "欢迎来到诺丁城。"
    ui = parse_ui_block(raw_ui)
    assert ui is not None and ui["title"] == "创角第一屏"

    # 2. Fallback heuristic parser on the actual Turn-1 character creation text
    sample = (
        "◇ 尚未落点 · 创角第一屏 ◇\n"
        "※ 三项由你点，系统不替你点，也不设默认。\n"
        "已定 │ 性别 男 ｜ 武魂 太阳金乌\n"
        "姓名 │ 预设写的是「青木」，沿用或改都行。\n"
        "出身 │ 这一项决定你六岁那年站在哪间屋子里被觉醒。\n"
        "一、诺丁城贫民。消息快、觉醒在街口。\n"
        "二、圣魂村农家。与唐三同村。\n"
        "属性偏向 │ 太阳金乌属火。\n"
        "一、力量。正面硬碰不吃亏。\n"
        "二、敏捷。先手在你。\n"
    )
    fb = extract_fallback_ui_block(sample)
    assert fb is not None
    assert fb["inputs"][0]["default_value"] == "青木"
    assert len(fb["choice_groups"]) == 2
    assert fb["choice_groups"][0]["key"] == "出身"
    assert len(fb["choice_groups"][0]["options"]) == 2


def test_strip_status_card_and_sync_pc_fields(tmp_path: Path):
    from app.archive_parser import ArchiveParser
    from app.patch_processor import split_narrative_segments, strip_inline_status_and_extract

    raw_narrative = (
        "露水把商道边的野草压得贴在地上。\n"
        "「你又走这条路，走慢些。」\n"
        "唐三低声道：「那边有兽吼。你要去，我跟着。」\n"
        "◇ 状态卡 · 斗罗第一年·三月初九 ◇\n"
        "姓名：青木\n"
        "魂力：未觉醒（今日分殿登记）\n"
        "武魂：太阳金乌（器武魂·火·未登记）\n"
        "金魂币：铜魂币十九枚，无余银\n"
        "属性：力量 强 / 敏捷 中 / 体质 中 / 感知 中\n"
        "所在地：圣魂村南·商道岔口\n"
        "指令：面板 | 局势 | 情缘 | 查看 | 尺度 | 存档 | 读档 | 帮助\n"
        "一、追上那声喊救命\n"
        "二、走官道\n"
    )

    cleaned, pc_fields, loc = strip_inline_status_and_extract(raw_narrative, has_ui_actions=True)
    assert "◇ 状态卡" not in cleaned
    assert "指令：面板" not in cleaned
    assert "一、追上那声喊救命" not in cleaned
    assert pc_fields["姓名"] == "青木"
    assert pc_fields["武魂"].startswith("太阳金乌")
    assert loc == "圣魂村南·商道岔口"

    # Unnamed quotes should stay narration (no generic '角色' speaker)
    segs = split_narrative_segments(cleaned)
    dialogues = [s for s in segs if s.type == "dialogue"]
    assert all(d.speaker and d.speaker != "角色" for d in dialogues)
    assert any(d.speaker == "唐三" for d in dialogues)

    # ArchiveParser must upsert new pc_updates keys and replace '无' in present_characters
    _seed_archive(tmp_path)
    (tmp_path / "跑团存档.md").write_text(
        "# 跑团存档\n\n- 当前回合：0\n- 当前地点：未定\n- 当前时间：开局\n- 在场人物：无\n\n## 主角面板\n- 姓名：未命名\n",
        encoding="utf-8",
    )
    guard = FileGuard(tmp_path)
    parser = ArchiveParser(guard)
    patch = StatePatch(
        turn_advance=1,
        location=loc,
        present_add=["唐三"],
        pc_updates=pc_fields,
    )
    parser.apply_patch_to_archive_files(patch, 1, [])
    save = parser.parse_save_file()
    assert save["pc"]["name"] == "青木"
    assert save["pc"]["attributes"].get("武魂", "").startswith("太阳金乌")
    assert save["pc"]["attributes"].get("属性", "").startswith("力量 强")
    assert save["present_characters"] == ["唐三"]


def test_scene_header_and_dialogue_json_protocol():
    from app.context_builder import format_message_for_llm_history
    from app.patch_processor import (
        extract_leading_scene_header,
        parse_dialogue_block,
        parse_scene_header,
        render_segments_as_text,
        split_narrative_segments,
    )
    from app.schemas import ChatMessage, MessageSegment, SceneHeader

    # 1. Stream interceptor splits SCENE_HEADER + DIALOGUE + UI_BLOCK + STATE_PATCH
    itc = StreamPatchInterceptor()
    chunks = [
        '<<<SCENE_HEADER>>>{"time": "巳时（09:00–11:00）", ',
        '"location": "法斯诺行省，诺丁城外三里官道", "ambient": "烈日 · 狼嚎渐近"}<<<END_SCENE_HEADER>>>\n',
        "日头已经毒了。\n",
        '<<<DIALOGUE>>>{"speaker": "唐三", "text": "“别拽她的腿，先扶住筐沿。”", "emotion": "冷静压场，命令句"}<<<END_DIALOGUE>>>\n',
        '<<<DIALOGUE>>>{"人名": "小舞", "对话内容": "喂，抬头的这个！", "语境中的情绪": "凶巴巴里带操心"}<<<END_DIALOGUE>>>\n',
        '<<<UI_BLOCK>>>\n{"title": "诺丁城外官道", "stats": [], "actions": [{"label": "一、抬车救人"}]}\n<<<END_UI_BLOCK>>>\n',
        '<<<STATE_PATCH>>>\n{"turn_advance": 1}\n<<<END_STATE_PATCH>>>',
    ]
    visible_parts: list[str] = []
    live_headers = []
    for c in chunks:
        visible_parts.append(itc.feed(c))
        sh = itc.pop_scene_header()
        if sh:
            live_headers.append(sh)
    tail, narrative, raw_patch, raw_ui = itc.flush_all()
    visible = "".join(visible_parts) + tail

    # Raw protocol tags and JSON keys never leak into live visible stream
    assert "SCENE_HEADER" not in visible
    assert "DIALOGUE" not in visible
    assert "UI_BLOCK" not in visible
    assert "STATE_PATCH" not in visible
    assert '"speaker"' not in visible

    # Scene header emitted live mid-stream and auto-split cleanly
    assert len(live_headers) == 1
    sh = live_headers[0]
    assert sh.time == "巳时"
    assert sh.clock == "09:00–11:00"
    assert sh.region == "法斯诺行省"
    assert sh.location == "诺丁城外三里官道"
    assert sh.ambient == "烈日 · 狼嚎渐近"

    # Dialogue JSON segments parsed with speaker, quote-trimmed text, and emotion
    segs = split_narrative_segments(narrative)
    assert segs[0].type == "narration" and "日头已经毒了" in segs[0].text
    dlgs = [s for s in segs if s.type == "dialogue"]
    assert len(dlgs) == 2
    assert dlgs[0].speaker == "唐三"
    assert dlgs[0].text == "别拽她的腿，先扶住筐沿。"
    assert dlgs[0].emotion == "冷静压场，命令句"
    assert dlgs[1].speaker == "小舞"
    assert dlgs[1].emotion == "凶巴巴里带操心"

    rendered_txt = render_segments_as_text(segs)
    assert "唐三：「别拽她的腿，先扶住筐沿。」" in rendered_txt
    assert "冷静压场" not in rendered_txt

    # 2. Array form tolerance + legacy header extraction
    arr_dlgs = parse_dialogue_block(
        '```json\n[{"speaker": "器灵", "text": "小心", "emotion": "急促",},]\n```'
    )
    assert len(arr_dlgs) == 1 and arr_dlgs[0].speaker == "器灵" and arr_dlgs[0].emotion == "急促"

    legacy_sh, rest = extract_leading_scene_header(
        "巳时（09:00–11:00）·法斯诺行省，诺丁城外三里官道\n\n日头已经毒了。"
    )
    assert legacy_sh is not None
    assert legacy_sh.time == "巳时" and legacy_sh.clock == "09:00–11:00"
    assert legacy_sh.region == "法斯诺行省" and legacy_sh.location == "诺丁城外三里官道"
    assert rest.startswith("日头已经毒了")

    # 3. Trailing-comma tolerant scene header parser
    parsed_sh = parse_scene_header('{"time": "子时", "location": "诺丁城东市",}')
    assert parsed_sh is not None and parsed_sh.time == "子时" and parsed_sh.location == "诺丁城东市"

    # 4. LLM history serializer preserves SCENE_HEADER and DIALOGUE JSON blocks
    msg = ChatMessage(
        msg_id="m_hist",
        turn=2,
        episode=1,
        role="assistant",
        channel="ic",
        content=rendered_txt,
        scene_header=SceneHeader(time="巳时", clock="09:00–11:00", region="法斯诺行省", location="诺丁城外三里官道"),
        segments=[
            MessageSegment(type="narration", text="日头已经毒了。"),
            MessageSegment(type="dialogue", speaker="唐三", text="别拽她的腿。", emotion="冷静压场"),
        ],
    )
    hist_text = format_message_for_llm_history(msg)
    assert "<<<SCENE_HEADER>>>" in hist_text and "<<<END_SCENE_HEADER>>>" in hist_text
    assert "<<<DIALOGUE>>>" in hist_text and "<<<END_DIALOGUE>>>" in hist_text
    assert '"emotion": "冷静压场"' in hist_text


def test_pc_panel_key_normalization_and_ordering(tmp_path: Path):
    from app.archive_parser import ArchiveParser

    _seed_archive(tmp_path)
    (tmp_path / "跑团存档.md").write_text(
        "# 跑团存档\n\n- 当前回合：0\n- 当前地点：未定\n- 当前时间：开局\n- 在场人物：无\n\n## 主角面板\n- 姓名：未命名\n- 状态：待创建\n",
        encoding="utf-8",
    )
    guard = FileGuard(tmp_path)
    parser = ArchiveParser(guard)
    patch = StatePatch(
        turn_advance=1,
        location="诺丁城外四里官道",
        pc_updates={
            "name": "青木",
            "gender": "男",
            "age": 12,
            "出身": "诺丁城石滩巷贫民",
            "武魂": "太阳金乌",
            "魂力": "四级",
            "魂环": "无",
            "金钱": "铜魂币十二枚",
        },
    )
    parser.apply_patch_to_archive_files(patch, 1, [])
    save = parser.parse_save_file()
    assert save["pc"]["name"] == "青木"
    attrs = save["pc"]["attributes"]
    assert "name" not in attrs and "姓名" not in attrs
    assert list(attrs.keys())[:4] == ["武魂", "魂力", "魂环", "金钱"]
    assert attrs["性别"] == "男" and attrs["年龄"] == "12"


def test_mandatory_ui_block_prompt_and_tolerant_actions(tmp_path: Path):
    from app.context_builder import ContextBuilder, format_message_for_llm_history
    from app.patch_processor import parse_ui_block

    _seed_archive(tmp_path)
    guard = FileGuard(tmp_path)
    builder = ContextBuilder(guard)

    # 1. History serializer keeps UI_BLOCK (including Turn-0 opening form with empty content)
    opening_msg = ChatMessage(
        msg_id="m0",
        turn=0,
        episode=1,
        role="assistant",
        channel="ic",
        content="",
        ui_block={
            "title": "创角 · 第一屏",
            "actions": [{"label": "一、确认开局", "detail": "进入第一幕"}],
        },
    )
    hist_opening = format_message_for_llm_history(opening_msg)
    assert "<<<UI_BLOCK>>>" in hist_opening and "<<<END_UI_BLOCK>>>" in hist_opening
    assert "创角 · 第一屏" in hist_opening

    # 2. Regular IC turn Layer 3 includes mandatory UI_BLOCK checklist; OOC does not
    ic_msgs, _ = builder.build_messages(
        slice_blocks=[],
        volumes=[],
        handoff_summary=None,
        tail_messages=[],
        episode_messages=[opening_msg],
        inventory=[],
        user_content="我上前扶起牛车",
        user_channel="ic",
        is_opening=False,
    )
    layer0 = ic_msgs[0]["content"]
    layer3_ic = ic_msgs[-2]["content"]
    assert "严禁省略 `<<<UI_BLOCK>>>`" in layer0
    assert "日常纯对话无选项时可省略" not in layer0
    assert "本轮 IC 输出必检清单" in layer3_ic
    assert "3 条紧贴当前局势的具体行动/话头选项" in layer3_ic

    ooc_msgs, _ = builder.build_messages(
        slice_blocks=[],
        volumes=[],
        handoff_summary=None,
        tail_messages=[],
        episode_messages=[],
        inventory=[],
        user_content="帮我解释一下设定",
        user_channel="ooc",
        is_opening=False,
    )
    assert "本轮 IC 输出必检清单" not in ooc_msgs[-2]["content"]

    # 3. parse_ui_block coerces `options` alias and plain string actions
    ui = parse_ui_block(
        '{"title": "官道", "options": ["一、追问唐三：问他为什么来诺丁城", {"title": "二、进林子", "desc": "查看喊救命的人"}]}'
    )
    assert ui is not None
    assert len(ui["actions"]) == 2
    assert ui["actions"][0] == {"label": "一、追问唐三", "detail": "问他为什么来诺丁城"}
    assert ui["actions"][1] == {"label": "二、进林子", "detail": "查看喊救命的人"}


def test_new_game_clears_background_tasks(tmp_path: Path, monkeypatch):
    from app.schemas import TaskInfo

    _seed_archive(tmp_path)
    monkeypatch.setattr("app.config.LOCAL_FALLBACK_CONFIG", tmp_path / ".local_settings.json")
    runtime.config.update({"archive_root": str(tmp_path)})
    runtime.refresh_archive_root()
    runtime.task_runner.clear()

    # Seed a completed media task in the runner
    runtime.task_runner._tasks["task_demo01"] = TaskInfo(
        task_id="task_demo01",
        kind="media",
        status="done",
        progress=1.0,
        label="出图 · scene",
        result={"status": "done", "asset_url": "/api/assets/file?ref=影像/剧情图/main/a.png"},
    )

    client = TestClient(app)
    r_before = client.get("/api/tasks")
    assert r_before.status_code == 200
    assert len(r_before.json()["tasks"]) == 1

    r_reset = client.post("/api/slots/new-game", json={"mode": "reset_current"})
    assert r_reset.status_code == 200
    assert r_reset.json()["cleared_tasks"] == 1

    r_after = client.get("/api/tasks")
    assert r_after.status_code == 200
    assert r_after.json()["tasks"] == []


def test_switch_branch_restores_pc_panel_and_inventory(tmp_path: Path):
    from app.archive_parser import ArchiveParser

    _seed_archive(tmp_path)
    guard = FileGuard(tmp_path)
    slots = SlotManager(guard)
    parser = ArchiveParser(guard)

    # Main branch starts with 唐三 + 1 item
    slots.save_inventory("main", [InventoryItem(id="m1", name="主线密信", category="clue", quantity=1)])
    assert parser.parse_save_file()["pc"]["name"] == "唐三"

    # Start a new branch ("测试") and mutate its PC panel & inventory
    res = slots.start_new_game(mode="new_branch", branch_name="测试")
    test_branch = res["branch_id"]
    assert parser.parse_save_file()["pc"]["name"] == "未命名"
    assert slots.get_inventory(test_branch) == []

    guard.write_text_atomic(
        "跑团存档.md",
        "# 跑团存档\n\n- 当前回合：3\n- 当前地点：索托城\n- 当前时间：午时\n- 在场人物：小舞\n\n"
        "## 主角面板\n- 姓名：太阳金乌主\n- 武魂：太阳金乌\n- 魂力：五十四级\n",
    )
    slots.save_inventory(test_branch, [InventoryItem(id="t1", name="金乌羽", category="key_item", quantity=2)])

    # Switch back to main -> root 跑团存档.md & inventory switch to main
    slots.switch_branch("main")
    assert parser.parse_save_file()["pc"]["name"] == "唐三"
    assert [i.name for i in slots.get_inventory("main")] == ["主线密信"]

    # Switch back to test_branch -> root 跑团存档.md & inventory switch back to test_branch
    slots.switch_branch(test_branch)
    assert parser.parse_save_file()["pc"]["name"] == "太阳金乌主"
    assert parser.parse_save_file()["location"] == "索托城"
    assert [i.name for i in slots.get_inventory(test_branch)] == ["金乌羽"]

    # Legacy branch without workspace/ should recover from slots/auto_before_load/
    guard.delete_safe("_webui_data/branches/main/workspace")
    slots.switch_branch("main")
    assert parser.parse_save_file()["pc"]["name"] == "唐三"


def test_delete_branch_api_and_protection(tmp_path: Path, monkeypatch):
    from app.archive_parser import ArchiveParser

    _seed_archive(tmp_path)
    monkeypatch.setattr("app.config.LOCAL_FALLBACK_CONFIG", tmp_path / ".local_settings.json")
    runtime.config.update({"archive_root": str(tmp_path)})
    runtime.refresh_archive_root()

    client = TestClient(app)

    # Create two extra branches
    r1 = client.post("/api/slots/new-game", json={"mode": "new_branch", "branch_name": "测试A"})
    assert r1.status_code == 200
    b_a = r1.json()["branch_id"]

    r2 = client.post("/api/slots/new-game", json={"mode": "new_branch", "branch_name": "测试B"})
    assert r2.status_code == 200
    b_b = r2.json()["branch_id"]

    # Deleting main is forbidden (403)
    r_main = client.delete("/api/branches/main")
    assert r_main.status_code == 403

    # Delete inactive branch b_a -> stays on b_b
    r_del_a = client.delete(f"/api/branches/{b_a}")
    assert r_del_a.status_code == 200
    assert r_del_a.json()["switched"] is False
    assert r_del_a.json()["active"]["branch_id"] == b_b
    assert not (tmp_path / "_webui_data" / "branches" / b_a).exists()

    # Delete active branch b_b -> auto-switches back to main and restores main's save
    r_del_b = client.delete(f"/api/branches/{b_b}")
    assert r_del_b.status_code == 200
    assert r_del_b.json()["switched"] is True
    assert r_del_b.json()["active"]["branch_id"] == "main"
    assert not (tmp_path / "_webui_data" / "branches" / b_b).exists()

    parser = ArchiveParser(FileGuard(tmp_path))
    assert parser.parse_save_file()["pc"]["name"] == "唐三"


def test_parse_ui_block_normalizes_missing_choice_group_keys_and_redundant_actions(tmp_path: Path):
    from app.context_builder import ContextBuilder
    from app.patch_processor import parse_ui_block

    raw = """
    {
      "title": "创角 · 斗罗大陆",
      "inputs": [{"label": "主角姓名", "placeholder": "青木"}],
      "choice_groups": [
        {"title": "一、出身", "options": [{"label": "甲、火头山下小村", "detail": "穷"}]},
        {"title": "二、属性偏向", "options": [{"label": "甲、强攻", "detail": "爆发"}]},
        {"title": "三、落点", "options": [{"label": "甲、诺丁城", "detail": "主线"}]}
      ],
      "actions": [
        {"label": "确认设定，开始第一幕", "detail": "三项选定后点此"}
      ]
    }
    """
    ui = parse_ui_block(raw)
    assert ui is not None
    keys = [g["key"] for g in ui["choice_groups"]]
    assert keys == ["出身", "属性偏向", "落点"]
    assert all(g["options"][0]["id"] for g in ui["choice_groups"])
    assert ui["inputs"][0]["key"] == "主角姓名"
    assert ui["actions"] == []

    # Opening prompt explicitly requires unique `key` per choice_group and empty `actions`
    _seed_archive(tmp_path)
    builder = ContextBuilder(FileGuard(tmp_path))
    msgs, _ = builder.build_messages(
        slice_blocks=[],
        volumes=[],
        handoff_summary=None,
        tail_messages=[],
        episode_messages=[],
        inventory=[],
        user_content="开始游戏",
        is_opening=True,
    )
    joined = "\n".join(m["content"] for m in msgs)
    assert "唯一非空 `key`" in joined
    assert "`actions` 必须留空 `[]`" in joined


@pytest.mark.asyncio
async def test_edit_user_message_rolls_back_state_and_prepares_regen(tmp_path: Path, monkeypatch):
    from app.routers import chat as chat_router
    from app.runtime import AppRuntime
    from app.schemas import ChatMessage, EditMessageRequest, InventoryItem

    _seed_archive(tmp_path)
    rt = AppRuntime()
    rt.config.settings.archive_root = str(tmp_path)
    rt.ensure_current()
    monkeypatch.setattr(chat_router, "runtime", rt)

    active = rt.slots.get_active()
    branch_id = active.branch_id
    session_id = active.session_id

    # Turn 1 (kept context before edited turn 2)
    u1 = ChatMessage(msg_id="msg_u1", turn=1, episode=1, role="user", channel="ic", content="进入村口")
    a1 = ChatMessage(msg_id="msg_a1", turn=1, episode=1, role="assistant", channel="ic", content="你走进了村口。")
    rt.slots.append_session_message(branch_id, session_id, u1)
    rt.slots.append_session_message(branch_id, session_id, a1)
    active.total_turn = 1
    active.episode_turn = 1
    active.last_msg_id = "msg_a1"
    rt.slots.save_active(active)

    # Save undo snapshot right before Turn 2
    rt.slots.save_undo_snapshot(branch_id, "msg_u2")

    # Turn 2 mutated save, inventory, quests, and turn counters (and Turn 3 followed)
    rt.slots.save_inventory(branch_id, [InventoryItem(id="bow_1", name="阿玛的弓", qty=1)])
    rt.guard.write_text_atomic("跑团存档.md", "# 跑团存档\n\n- 当前回合：2\n- 等级：12级\n")
    rt.guard.write_text_atomic("支线台账.md", "# 支线台账\n\n- 新支线\n")
    u2 = ChatMessage(msg_id="msg_u2", turn=2, episode=1, role="user", channel="ic", content="如实上报")
    a2 = ChatMessage(msg_id="msg_a2", turn=2, episode=1, role="assistant", channel="ic", content="你获得了阿玛的弓。")
    u3 = ChatMessage(msg_id="msg_u3", turn=3, episode=1, role="user", channel="ic", content="继续前进")
    rt.slots.append_session_message(branch_id, session_id, u2)
    rt.slots.append_session_message(branch_id, session_id, a2)
    rt.slots.append_session_message(branch_id, session_id, u3)
    active.total_turn = 3
    active.episode_turn = 3
    active.last_msg_id = "msg_u3"
    rt.slots.save_active(active)

    # Editing user message msg_u2 must rollback archive + inventory + turns and truncate >= msg_u2
    res = await chat_router.edit_message("msg_u2", EditMessageRequest(content="如实上报，把阿玛的弓也报上去"))
    assert res["ok"] is True
    assert res["regenerate"] is True
    assert res["prompt_content"] == "如实上报，把阿玛的弓也报上去"
    assert res["channel"] == "ic"

    kept = rt.slots.read_session_messages(branch_id, session_id)
    assert [m.msg_id for m in kept] == ["msg_u1", "msg_a1"]
    assert rt.slots.get_inventory(branch_id) == []
    restored_save = rt.guard.read_text("跑团存档.md")
    assert "当前回合：1" in restored_save
    assert "等级：12级" not in restored_save
    assert "新支线" not in rt.guard.read_text("支线台账.md")
    restored_active = rt.slots.get_active()
    assert restored_active.total_turn == 1
    assert restored_active.episode_turn == 1
    assert restored_active.last_msg_id == "msg_a1"

    # Editing assistant message msg_a1 stays in-place without regenerating
    asst_res = await chat_router.edit_message("msg_a1", EditMessageRequest(content="你缓缓走进了村口。"))
    assert asst_res["ok"] is True
    assert asst_res["regenerate"] is False
    kept_after = rt.slots.read_session_messages(branch_id, session_id)
    assert kept_after[1].content == "你缓缓走进了村口。"


@pytest.mark.asyncio
async def test_delete_media_attachment_and_regen_cleans_turn_images(tmp_path: Path, monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app
    from app.routers import chat as chat_router
    from app.routers import media_tts as media_tts_router
    from app.runtime import AppRuntime
    from app.schemas import ChatMessage

    _seed_archive(tmp_path)
    rt = AppRuntime()
    rt.config.settings.archive_root = str(tmp_path)
    rt.ensure_current()
    monkeypatch.setattr(chat_router, "runtime", rt)
    monkeypatch.setattr(media_tts_router, "runtime", rt)
    active = rt.slots.get_active()
    branch_id = active.branch_id
    session_id = active.session_id

    img_dir = tmp_path / "影像" / "剧情图" / branch_id
    img_dir.mkdir(parents=True, exist_ok=True)
    img1 = img_dir / "ep_01_a1_1.png"
    img2 = img_dir / "ep_01_a1_2.png"
    img3 = img_dir / "ep_01_a1_3.png"
    img1.write_bytes(b"png1")
    img2.write_bytes(b"png2")
    img3.write_bytes(b"png3")

    # Protected character ref image must never be deleted even if referenced
    char_dir = tmp_path / "影像" / "角色图"
    char_dir.mkdir(parents=True, exist_ok=True)
    protected_img = char_dir / "hero.png"
    protected_img.write_bytes(b"hero")

    u1 = ChatMessage(msg_id="msg_u1", turn=1, episode=1, role="user", channel="ic", content="出发")
    a1 = ChatMessage(
        msg_id="msg_a1",
        turn=1,
        episode=1,
        role="assistant",
        channel="ic",
        content="你看到了三幅画面。",
        media_attachments=[
            {"status": "done", "asset_path": f"影像/剧情图/{branch_id}/ep_01_a1_1.png", "asset_url": "/api/assets/file?ref=1"},
            {"status": "done", "asset_path": f"影像/剧情图/{branch_id}/ep_01_a1_2.png", "asset_url": "/api/assets/file?ref=2"},
            {"status": "done", "asset_path": f"影像/剧情图/{branch_id}/ep_01_a1_3.png", "asset_url": "/api/assets/file?ref=3"},
        ],
    )
    rt.slots.append_session_message(branch_id, session_id, u1)
    rt.slots.append_session_message(branch_id, session_id, a1)

    client = TestClient(app)
    r_del = client.post(
        "/api/media/delete",
        json={
            "msg_id": "msg_a1",
            "index": 0,
            "asset_path": f"影像/剧情图/{branch_id}/ep_01_a1_1.png",
        },
    )
    assert r_del.status_code == 200
    assert r_del.json()["ok"] is True
    assert not img1.exists()
    assert img2.exists()
    assert img3.exists()

    msgs_after_del = rt.slots.read_session_messages(branch_id, session_id)
    assert len(msgs_after_del[1].media_attachments) == 2

    # Protected path deletion must be refused by delete_media_file
    assert rt.slots.delete_media_file("影像/角色图/hero.png") is False
    assert protected_img.exists()

    # Regenerating current turn must delete all remaining images under that turn
    res = await chat_router.prepare_regen("msg_a1")
    assert res["ok"] is True
    assert res["prompt_content"] == "出发"
    assert not img2.exists()
    assert not img3.exists()
    assert rt.slots.read_session_messages(branch_id, session_id) == []









