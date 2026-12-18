# 项目记忆 · 《斗罗世界》本地跑团 WebUI

> **定位**：本文件是 `E:\Aiwork\douluo-webui` 的**单一事实来源（Single Source of Truth）与跨会话项目记忆**。
> **维护铁律**：每次新会话开启任务前**必须先阅读本文件**；每轮开发若涉及**功能新增/变更、协议调整、UI 约束变化、踩坑记录或文档更新**，收尾前**必须同步更新本文件**（及对应 `docs/0X-*.md`），确保下一次开新任务直接读取即可无缝接力。

---

## 1. 项目基础档案

- **代码根目录**：`E:\Aiwork\douluo-webui`
- **档案根目录（`archive_root`）**：默认 `G:\jiuguan\斗罗世界`（项目内置示例在 `设定集\斗罗世界`）；WebUI 全部运行时数据隔离在 `{archive_root}/_webui_data/`。
- **前端技术栈**：Vue 3.5 + Vite 6 + TypeScript 5.7 + Pinia 3 + `lucide-vue-next` + `markdown-it` + `dompurify`（构建产物 `frontend/dist`）。
- **后端技术栈**：Python 3.13 + FastAPI + Uvicorn + Pydantic v2 + `httpx` + `pytest`（默认仅监听 `127.0.0.1:8765`，通过 `start.bat` 单端口托管 `frontend/dist`，`reload=False`）。

---

## 2. 不可回退的视觉与交互红线

1. **整体布局**：Apple Native / iOS 极简三栏 `100vh` 工作台（顶部栏 + 左状态栏 + 中央对话流 + 右可折叠栏），各栏独立滚动。
2. **内容纯度**：全站零 slogan / 宣传标语；全站统一使用 `lucide-vue-next` 纯 SVG 图标，禁止使用 Emoji 作为 UI 图标。
3. **设置抽屉**：右侧滑出侧边抽屉（`SettingsModal.vue`），**禁止点击遮罩关闭**，仅支持 `Esc` 或关闭按钮退出。
4. **输入与滚动**：
   - 主输入框 **`Enter` 发送、`Shift + Enter` 换行**（必须保留 `ev.isComposing || ev.keyCode === 229` 中文输入法防误发守卫）。
   - 页面重新打开、切分支、读档、回溯、发送新消息、执行本地指令时强制自动滚底；流式生成期间仅在用户未主动上滑时跟随滚底，不打断回看旧文。
5. **对话情绪隐藏**：`<<<DIALOGUE>>>` 中的 `emotion` 字段**严禁在聊天界面显示**，仅保留在后端数据结构、多轮历史协议及 TTS `/api/tts/speak` 透传中。
6. **选项卡片规范**：
   - 常规剧情回合**隐藏 `stats` 属性胶囊**（仅首轮创角表单展示预设不可改信息）。
   - 常规剧情回合末尾由前端固定渲染内联自由输入框（默认 `四、自由`），自动过滤模型误出的静态「四、自由」按钮。
7. **主角面板规范**：
   - 属性键名统一中文归一化、去重并屏蔽 `name`/重复 `姓名`，按固定优先级排序（`武魂 → 魂力 → 魂环 → 称号 → 属性偏向 → 金钱 → 出身 → 年龄 → 性别`）。
   - 键名禁止折行（`white-space: nowrap`），超过 12 字的长属性值自动切换为上下堆叠排版（`.attr-row.stacked`）。
8. **严禁浏览器原生弹窗**：全站任何场景禁止调用 `window.alert` / `window.confirm` / `window.prompt`，所有二次确认与提示统一使用应用内 iOS 风格组件（`ConfirmDialog.vue` + `useTaskStore.confirm()` / `notify()`）。

---

## 3. 核心业务机制与协议约定

### 3.1 四大结构化 JSON 输出协议（`context_builder.py` & `patch_processor.py`）
- **`<<<SCENE_HEADER>>>...<<<END_SCENE_HEADER>>>`**：非创角 IC 回合开头输出时间/时刻/地区/地点/氛围 JSON，流式静默拦截并立即推送 `scene_header` SSE 事件；前端渲染带时辰配色与图标的顶部横幅（底部 `patch-bar` 不重复显示时间地点），兼容旧消息首行纯文本自动升级。
- **`<<<DIALOGUE>>>...<<<END_DIALOGUE>>>`**：人物对白强制按 `{"speaker", "text", "emotion"}` 输出（严禁在旁白中混写引号台词，严禁代词作说话人）；流式预览仅吐出 `**人名**：「台词」` 不露情绪与标签。
- **`<<<UI_BLOCK>>>...<<<END_UI_BLOCK>>>`**：**每一轮 IC 对话必出**（Layer 0 协议 + Layer 2 历史回填 + Layer 3 必检清单三重锁定）；常规回合输出 3 条具体行动/话头选项（`一、`、`二、`、`三、`），`stats` 留空 `[]`，不输出「四、自由」。
- **`<<<STATE_PATCH>>>...<<<END_STATE_PATCH>>>`**：最末尾输出状态补丁，`pc_updates` 仅用中文键名；结算后原子写回 `跑团存档.md`、`支线台账.md` 与背包，并触发 `跑团索引.py` 重建。

### 3.2 其他必须保持兼容的机制
- **开局与创角**：Layer 0 常驻 `_开工_跑团_文字版.md`、`_跑团规则.md`、`_主线底牌.md`；`is_opening=True` 跳过旧存档与支线台账；`index_slicer.py` 兼容表格索引精准切片「十六、开局流程」；前台「开始游戏」后端自动展开；首轮创角仅展示 2 列白底一屏卡片，后端兜底清空冗余正文。
- **支线台账暂隐**：`RightPanel.vue` 与 `ChatPane.vue` 中支线台账展示已注释隐藏，后端解析与补丁写入继续正常运行。
- **背包丢弃走剧情结算**：`LeftPanel.vue` 删除按钮不前端硬删，改为发起 IC 丢弃行动，由 GM 剧情与 `STATE_PATCH.items_removed` 结算。
- **调试与安全工具**：`debug_mode`（查看/复制脱敏 `raw_response`）、`show_clear_history`（顶部清空历史重置回 T0，自动保留 `auto_before_load` 保护槽位）、`reasoning_effort`（主模型与摘要模型思考强度，默认不传参数）。
- **`FileGuard` 安全红线**：`_主线底牌.md` 绝对隔离（仅 `read_secret_for_llm()` 可读 + 日志/SSE 实时脱敏）；绝对禁写 `AGENTS.md`、`_主线底牌.md`、`_跑团规则.md`、`_跑团索引.md`、`_玩家指令卡.md`、`影像/_脸模/`、`影像/角色图/`、`影像/成片/`、`影像/衣装卡/*.md`；保持 `01/03` LF、`02` CRLF 与 `_备份/` 自动备份。

---

## 4. 权威文档地图

| 文档路径 | 用途 | 何时同步更新 |
| :--- | :--- | :--- |
| `docs/PROJECT_MEMORY.md`（本文件） | 跨会话项目记忆、红线与变更日志 | **每轮有规范/架构/交互/坑点变更时必更** |
| `GEMINI_TASK.md` | 开新会话直接复制的任务引导提示词 | 协作流程或项目入口变化时更新 |
| `docs/01-requirements.md` | 完整产品需求与交互规范 | 新增/调整功能或交互规则时更新 |
| `docs/02-architecture.md` | 系统架构、存储、协议、API 与 SSE 契约 | 改动数据模型、协议、路由或目录结构时更新 |
| `docs/03-development-guide.md` | 开发、构建、配置、测试清单与排障 | 新增命令、配置项、单测或排障经验时更新 |
| `docs/04-tts-integration.md` | 语音 TTS 对接方案与验收清单 | 接入具体 TTS 引擎或改动音频契约时更新 |
| `docs/05-media-integration.md` | 生图/短视频对接方案与验收清单 | 接入 ComfyUI/生图 API 或改动任务队列时更新 |

---

## 5. 关键变更与避坑备忘（最新在前）

- **2026-12-17（最新）**：
  - 修复首轮创角 `<<<UI_BLOCK>>>` 中 `choice_groups` 缺少 `key` 导致多个问题合并成同一组单选的 Bug，并同步优化提示词与前后端容错：`context_builder.py` 在 Layer 0 与 Layer 3 开局规则中明确给出创角 JSON 结构示例，强制每个 `choice_groups` 带唯一非空 `key`、选项带 `id` 且创角表单 `actions` 留空 `[]`；`patch_processor.py` 的 `parse_ui_block()` 新增 `_coerce_ui_inputs()` / `_coerce_ui_choice_groups()` 自动补全唯一 `key`/`id` 并过滤创角表单误出的空壳「确认设定/开始第一幕」`actions`；`InteractiveUIBlock.vue` 增加前端 `normalizedGroups` / `normalizedInputs` 兜底兼容历史消息，并扩展自定义选项触发词支持「别处」「自定」。
  - 全面移除浏览器原生 `window.confirm` / `alert` 弹窗：新增全局 iOS 风格确认弹窗 `ConfirmDialog.vue`（挂载于 `App.vue`，由 `useTaskStore.confirm()` Promise API 驱动，支持 `Esc` 取消与危险红底主按钮），替换 `TopBar.vue` 中删除分支与清空历史两处 `window.confirm`，并将「严禁浏览器原生弹窗」写入视觉与交互红线。
  - 新增左上角分支/存档选择器的**删除入口**：后端新增 `SlotManager.delete_branch()` 与 `DELETE /api/branches/{branch_id}`（禁止删除默认主线 `main`；若删除当前激活分支则自动切回 `main` 并恢复其工作区存档与索引）；前端 `TopBar.vue` 将原生 `<select>` 升级为自定义 iOS 风格下拉菜单，非主线分支右侧提供 `Trash2` 删除按钮与二次确认弹窗，支持点击外部/`Esc` 收起。
  - 修复左上角切换分支后左侧角色面板与状态未随分支切换的问题：`SlotManager` 为每个分支新增独立工作区快照 `_webui_data/branches/{branch_id}/workspace/`（`跑团存档.md`、`支线台账.md`），在 `switch_branch`、`start_new_game(new_branch)`、`load_slot(fork)`、`restore_undo_snapshot` 与每轮 `chat` 补丁结算后自动同步与恢复，并重建索引；同时兼容历史遗留无 `workspace/` 的分支（按 `slots/auto_before_load` → 最新槽位 → 最新撤销快照 → 干净 T0 模板回退），以及完善分支 zip 导出/导入；前端 `TopBar.vue` 增加流式推演期间防误切分支保护，`LeftPanel.vue` 切换分支时自动重置展开状态。
  - 修复左侧面板滚动后内容与顶部 Tab 栏重叠/顶部漏出的 Bug：`LeftPanel.vue` 将 `.left-panel` 拆分为固定不滚动的 `.left-tabs-bar`（`flex-shrink: 0` + 底部分隔线）与独立滚动的 `.left-scroll-body`（`flex: 1; min-height: 0; overflow-y: auto`），取代原先在带 `padding` 的滚动容器内使用 `position: sticky` 的写法。
  - 修复「清空历史 / 开新档」未清空右侧后台队列生图任务的问题：后端 `TaskRunner.clear()` 取消进行中任务并清空任务列表，`/api/slots/new-game` 联动清空并新增 `/api/tasks/clear`；前端 `useTaskStore.clearLocalTasks()` + `TopBar.vue` / `SlotModal.vue` 同步清空本地任务与轮询定时器。
- **2026-12-17（基准：11 pytest passed）**：
  - 建立 `docs/` 完整文档体系（01–05）与本记忆文件 `docs/PROJECT_MEMORY.md`。
  - 修复页面重开停在顶部的问题：新增 `scrollToBottomTick` 与 `pinnedToBottom` 状态追踪，强制滚底采用 `nextTick` + `requestAnimationFrame` 双阶段对齐，并防误触加载上一卷。
  - 强化 IC 回合必出选项：`STATE_PATCH_PROTOCOL` 禁止省略 `<<<UI_BLOCK>>>`，`format_message_for_llm_history()` 同步回填 `<<<UI_BLOCK>>>`，Layer 3 追加「本轮 IC 输出必检清单」，`parse_ui_block()` 兼容 `options`/纯字符串列表。
  - 主输入框改为 `Enter` 发送、`Shift+Enter` 换行（带 IME 守卫）。
  - 隐藏对白情绪 UI 展示（保留后台数据与 TTS 透传）；修复主角面板 `name` 英文重复键、属性倒序及长文本把键名挤成竖排的问题。
  - 新增 `<<<SCENE_HEADER>>>` 场景时间地点 JSON 协议与时辰横幅 UI；常规选项卡隐藏 `stats` 并固定内置「四、自由」内联输入框。
  - 新增 `<<<DIALOGUE>>>` 人物对白强制 JSON 协议（`speaker`/`text`/`emotion`）及 `StreamPatchInterceptor` 流式拦截。
- **开发避坑提醒**：
  - 修改 `context_builder.py` 时，动态每轮指令只能放 Layer 3，绝不放 Layer 0/1，以免破坏 Prefix Cache。
  - 新增任何 `<<<TAG>>>` 协议块时，必须同步更新 `StreamPatchInterceptor.feed()` 的 `keep` 窗口长度与 `format_message_for_llm_history()` 历史回填。
  - 接入耗时外部服务（TTS/生图）时，`health_check()` 必须短超时（2–3s），生图必须走 `TaskRunner` 异步队列，严禁阻塞 `/api/state` 或主聊天 SSE。

---

## 6. 后续待接入模块

1. **语音 TTS 接入**：详见 `docs/04-tts-integration.md`（优先推荐 CosyVoice2 / GPT-SoVITS v2 / OpenAI 兼容 TTS，直接复用 `MessageSegment.emotion` 与 `_webui_data/cache/tts/`）。
2. **生图 / 短视频接入**：详见 `docs/05-media-integration.md`（优先本地 ComfyUI 或 OpenAI 兼容生图，落盘 `影像/剧情图/` 白名单，只读参考 `影像/_脸模/` 与 `影像/角色图/` 保持角色一致性）。

---

## 7. 标准验收与生效规则

每次代码改动后必须执行：
```powershell
# 前端类型检查与构建（frontend 目录）
node ./node_modules/vue-tsc/bin/vue-tsc.js --noEmit
node ./node_modules/vite/bin/vite.js build

# 后端单元测试（backend 目录）
pytest -q
```
- **仅改前端并重新 build `frontend/dist`**：无需重启 `start.bat`，浏览器 **`Ctrl + F5`** 强制刷新即可。
- **改动任意后端 `.py`**：因 `reload=False`，必须**重启 `start.bat`**（若同时改前端，重启后再 `Ctrl + F5`）。
- **仅改动 `docs/` 文档**：无需重启也无需刷新。
