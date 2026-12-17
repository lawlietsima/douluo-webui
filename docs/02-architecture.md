# 02 · 系统架构与协议设计

## 1. 总体架构

项目采用前后端分离开发、生产单端口托管的本地桌面 Web 应用架构，后端 FastAPI 同时承载 REST/SSE 接口与 `frontend/dist` 静态 SPA 产物，严格监听 `127.0.0.1:8765`。

```text
+-------------------------------------------------------------------------+
|                    Browser (Vue 3 + Pinia + TypeScript)                 |
|  TopBar | LeftPanel (PC/角色/背包/衣柜) | ChatPane (SSE流+卡片) | Right  |
|  Stores: useArchive / useSession / useSettings / useSlot / useTask      |
+------------------------------------+------------------------------------+
                                     | REST (JSON) & SSE (/api/chat/stream)
                                     v
+-------------------------------------------------------------------------+
|                 FastAPI Backend (127.0.0.1:8765, Python 3.13)           |
|  Routers: state | chat | slots | inventory | media_tts | settings       |
|  Core:    ContextBuilder | IndexSlicer | StreamPatchInterceptor         |
|           ArchiveParser  | SlotManager | EpisodeManager | SearchService |
|  Infra:   FileGuard (安全/原子写/脱敏) | TaskRunner (异步并发队列)        |
|  Adapters: LLMAdapter (OpenAI 兼容) | MediaProvider | TTSProvider       |
+------------------------------------+------------------------------------+
                                     | 受控文件访问 & 脱敏日志
                                     v
+-------------------------------------------------------------------------+
|                 Local Archive Root ({archive_root})                     |
|  只读/受保护设定: 01~04正文, _跑团规则.md, _跑团索引.md, _主线底牌.md(隔离) |
|  受控读写主档:    跑团存档.md, 支线台账.md, _备份/                        |
|  WebUI 隔离状态:  _webui_data/ (settings, active, branches, cache)      |
+-------------------------------------------------------------------------+
```

---

## 2. 技术栈与目录拓扑

- **前端**：Vue 3.5 + Vite 6 + TypeScript 5.7 + Pinia 3 + `lucide-vue-next` + `markdown-it` + `dompurify`。
- **后端**：Python 3.11+（当前环境 3.13）+ FastAPI + Uvicorn + Pydantic v2 + `httpx` + `pytest`。

```text
douluo-webui/
├── start.bat                         # Windows 单端口一键启动脚本（开浏览器 + python -m app.main）
├── docs/                             # 项目文档中心
├── 设定集/斗罗世界/                   # 项目内置示例设定集与测试档案
├── backend/
│   ├── pyproject.toml
│   ├── tests/test_core.py            # 核心安全、流式协议、分卷压缩、面板归一化等单测
│   └── app/
│       ├── main.py                   # FastAPI 入口、异常映射、日志脱敏、SPA 静态托管
│       ├── runtime.py                # AppRuntime 单例容器，动态感知 archive_root 切换
│       ├── config.py                 # ConfigManager：配置优先级合并与 API Key 脱敏保存
│       ├── schemas.py                # Pydantic v2 全量数据模型与外部服务契约
│       ├── file_guard.py             # 安全边界、禁写清单、强制换行、01-04 备份、原子写、脱敏过滤器
│       ├── index_slicer.py           # `_跑团索引.md` 解析（兼容列表/表格）、TTL 切片与索引重建
│       ├── context_builder.py        # Layer 0-4 Prefix-Cache 上下文装配与系统协议模板
│       ├── patch_processor.py        # StreamPatchInterceptor 流式状态机 & 四大 JSON 解析器
│       ├── archive_parser.py         # `跑团存档.md` / `支线台账.md` 解析、键归一化与回写
│       ├── slot_manager.py           # 分支、会话 JSONL、背包、槽位快照、Undo 快照、ZIP 导入导出
│       ├── episode_manager.py        # 6 步结卷压缩、1x JSON 修复重试与失败零污染保护
│       ├── search_service.py         # 跨卷 IC 对话本地关键词检索
│       ├── task_runner.py            # 异步后台任务调度器（Semaphore 并发限流 + 生命周期钩子）
│       ├── providers/
│       │   ├── llm_adapter.py        # OpenAI 兼容流式/JSON 适配器、模型探测与思考强度能力推断
│       │   ├── media_provider.py     # 生图/短视频抽象接口 + NoOpMediaProvider
│       │   └── tts_provider.py       # 语音合成抽象接口 + NoOpTTSProvider + 缓存键计算
│       └── routers/                  # state / chat / slots / inventory / media_tts / settings
└── frontend/
    ├── dist/                         # Vite 构建产物（生产由后端直出托管）
    └── src/
        ├── api/client.ts             # fetch 与 SSE 流解析客户端
        ├── types/index.ts            # 与 backend/schemas.py 对齐的 TS 类型
        ├── stores/                   # useArchive / useSession / useSettings / useSlot / useTask
        └── components/               # TopBar / LeftPanel / ChatPane / InteractiveUIBlock / RightPanel / 各弹窗抽屉
```

---

## 3. 数据存储与隔离模型

所有 WebUI 运行时数据严格存放在 `{archive_root}/_webui_data/`，不会污染原设定集目录：

```text
{archive_root}/_webui_data/
├── settings.json                     # 持久化配置（LLM/摘要模型/分卷阈值/调试开关/媒体与TTS）
├── active.json                       # 当前活跃 branch_id、episode、session_id、turn 与主档哈希快照
├── branches/
│   ├── branches.json                 # 全部分支元数据列表
│   └── {branch_id}/
│       ├── volumes.json              # 不可变历史卷纲总表（逐卷追加，绝不覆写旧卷）
│       ├── inventory.json            # 结构化随身背包
│       ├── handoff/                  # 上一卷交接纪要 ep_summary.json + 衔接尾巴 tail_messages.json
│       ├── sessions/ep_XX.jsonl      # 按卷切分的消息记录（含 scene_header/segments/ui_block/raw_response）
│       ├── undo/{msg_id}/            # 单卷内回溯/重生成用的主档与背包快照
│       └── slots/{slot_id}/          # 隔离存档槽位（auto_episode / auto_before_load / manual）
└── cache/
    └── tts/                          # 配音音频本地缓存（{cache_id}.{mp3|wav|ogg|m4a}）
```

---

## 4. 安全与文件守护机制（`FileGuard`）

1. **路径防逃逸**：`resolve_safe()` 强制 `candidate.relative_to(self.root)`，任何目录穿越返回 `403`。
2. **底牌绝对隔离**：`_主线底牌.md` 禁止通过 `read_text()` 或静态代理读取，仅允许 `ContextBuilder` 在组装 LLM Prompt 时调用 `read_secret_for_llm()`；同时把底牌文本注册进 `SecretRedactionFilter`，对日志、SSE 事件流和 `raw_response` 实时脱敏。
3. **绝对禁写保护**：`AGENTS.md`、`_主线底牌.md`、`_跑团规则.md`、`_跑团索引.md`、`_玩家指令卡.md`、`影像/_角色图总目.md`、`影像/衣装卡/*.md`、`影像/换装菜单.md`，以及 `影像/_脸模/`、`影像/角色图/`、`影像/成片/` 目录一律拒绝写入（HTTP 403）。
4. **编码、换行与原子写**：统一输出 UTF-8（无 BOM）；强制维持 `01_主控与世界观.txt` 与 `03_写法与素材.txt` 为 LF、`02_人物志.txt` 为 CRLF；写入 `01~04` 前必在 `_备份/` 生成带时间戳备份；全部写操作均走 `.tmp → flush → fsync → os.replace`。
5. **受控静态代理**：`/api/assets/file` 仅放行 `影像/角色图/` 与 `影像/剧情图/` 白名单目录。

---

## 5. 上下文装配与 Prefix-Cache 设计（Layer 0–4）

`ContextBuilder.build_messages()` 按稳定性从高到低分层组装消息，最大化命中服务端 Prompt Prefix Cache：

| 层级 | 角色 | 内容组成 | 变化频率 |
| :--- | :--- | :--- | :--- |
| **Layer 0** | `system` | 脱水后的 `_开工_跑团_文字版.md` + `_跑团规则.md` + `_主线底牌.md` + `STATE_PATCH_PROTOCOL` | 常量前缀（跨轮不变） |
| **Layer 1** | `system` | `IndexSlicer` 按在场角色（含 3 轮退场 TTL）与关键词命中的 `01~04` 设定切片，严格按 `(filename, start_line)` 排序并合并重叠行区间 | 低频变化 |
| **Layer 2** | `system` + 历史 `user/assistant` | 历史卷纲总表 + 上卷交接纪要 + 上卷末尾衔接原文 + 本卷 IC 历史；历史助手消息通过 `format_message_for_llm_history()` 还原为 `<<<SCENE_HEADER>>>` + `<<<DIALOGUE>>>` + `<<<UI_BLOCK>>>` 标准协议，防止多轮漂移 | 仅追加 |
| **Layer 3** | `system` | 动态尾部：当前存档状态 + 支线台账（开局跳过） + 随身背包 + 穿搭摘要 + 往卷召回片段 + 开局引导规则或「本轮 IC 输出必检清单」 | 每轮变化 |
| **Layer 4** | `user` | 当前玩家输入（OOC 时加 `[OOC 场外指令，仅本轮生效]` 前缀；空白新档「开始游戏」后端自动展开） | 当前轮 |

---

## 6. LLM 四大结构化输出协议与流式状态机

为彻底摆脱脆弱的正则文本解析，所有结构化信息均通过固定分隔符包裹 JSON 输出，由 `StreamPatchInterceptor` 单趟流式状态机拦截处理：

| 协议块 | 出现位置 | 核心 Schema | 流式与前端处理 |
| :--- | :--- | :--- | :--- |
| `<<<SCENE_HEADER>>>` ... `<<<END_SCENE_HEADER>>>` | 非创角 IC 回合开头 | `{"time", "clock", "region", "location", "ambient"}` | 流式静默拦截，解析完成立即推送 `scene_header` SSE 事件，在正文结束前即渲染场景横幅 |
| `<<<DIALOGUE>>>` ... `<<<END_DIALOGUE>>>` | 正文中按出场顺序穿插 | `{"speaker", "text", "emotion"}`（兼容中文键与数组） | 流式期间缓冲并实时吐出可读预览（`**人名**：「台词」`），绝不泄露标签与情绪；结束时切分为 `MessageSegment`，保留 `emotion` 供 TTS 与历史回填 |
| `<<<UI_BLOCK>>>` ... `<<<END_UI_BLOCK>>>` | 正文结束后（IC 每轮必出） | `{"title", "subtitle", "notice", "stats", "inputs", "choice_groups", "actions"}` | 静默拦截，结束时推送 `ui_block` SSE 事件；首轮创角表单后端兜底清空正文，常规回合隐藏 `stats` 并固定附带「四、自由」内联输入框 |
| `<<<STATE_PATCH>>>` ... `<<<END_STATE_PATCH>>>` | 响应最末尾 | `turn_advance`, `location`, `time_label`, `present_add/remove`, `pc_updates`, `items_added/removed/updated`, `equip_changes`, `quest_updates`, `outfit_changes`, `suggest_handoff`, `media_intent` | 静默拦截，容错解析后回写背包、`跑团存档.md`、`支线台账.md` 并触发 `跑团索引.py` 重建，最后推送 `state_patch` 事件 |

---

## 7. API 接口与 SSE 事件契约

### 7.1 核心 REST 接口

- **状态与指令**：`GET /api/state`、`POST /api/archive/reload`、`GET /api/commands/{cmd}`、`GET /api/search`、`GET /api/assets/file`
- **会话与聊天**：`GET /api/sessions/{session_id}`、`POST /api/chat/stream`（SSE）、`POST /api/message/{msg_id}/edit`、`POST /api/message/{msg_id}/rollback`、`POST /api/message/{msg_id}/regen`
- **分卷与槽位**：`POST /api/episode/compact`、`POST /api/episode/commit`、`PUT /api/handoff`、`GET /api/slots`、`POST /api/slots/save`、`POST /api/slots/new-game`、`POST /api/slots/{slot_id}/load`、`DELETE /api/slots/{slot_id}`、`GET /api/branches`、`POST /api/branches/{branch_id}/switch`、`GET /api/export/branch`、`POST /api/import/branch`
- **背包**：`GET /api/inventory`、`POST /api/inventory`、`PUT /api/inventory/{item_id}`、`DELETE /api/inventory/{item_id}`
- **设置与模型**：`GET /api/settings`、`PUT /api/settings`、`POST /api/settings/test-llm`、`POST /api/settings/discover-models`
- **媒体、语音与任务**：`POST /api/media/trigger`、`POST /api/tts/speak`、`GET /api/tts/voices`、`GET /api/tts/cache/{cache_id}`、`GET /api/tasks`、`POST /api/tasks/{task_id}/cancel`

### 7.2 `/api/chat/stream` SSE 事件流时序

`meta` → `scene_header`（流式到达即发） → 多次 `delta` → `segments`（最终结构化正文与对白数组） → `ui_block` → `state_patch` → `media_event`（若触发 `media_intent`） → `episode_hint` → `done`（含 `token_usage` 与脱敏 `raw_response`）；异常或告警通过 `system_notice` / `error` 下发。
