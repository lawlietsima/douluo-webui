# 03 · 开发、构建与运维手册

## 1. 环境准备

- **Python**：`>= 3.11`（当前开发与验证环境为 Python 3.13）
- **Node.js**：`>= 18`（用于 TypeScript 类型检查与 Vite 打包）
- **依赖安装**：

```powershell
# 后端依赖（含 pytest 开发依赖）
cd E:\Aiwork\douluo-webui\backend
pip install -e ".[dev]"

# 前端依赖
cd E:\Aiwork\douluo-webui\frontend
npm install
```

---

## 2. 运行模式与刷新规则

### 2.1 生产单端口游玩模式（推荐日常使用）

双击根目录 `start.bat`，或手动运行：

```powershell
cd E:\Aiwork\douluo-webui\backend
python -m app.main
```

- 后端以 `uvicorn.run("app.main:app", host="127.0.0.1", port=8765, reload=False)` 启动，同时静态托管 `frontend/dist`。
- **改动生效规则**：
  - **仅修改前端并重新 build `frontend/dist`**：无需重启 `start.bat`，浏览器按 **`Ctrl + F5`** 强制刷新即可。
  - **修改了任意后端 `.py` 文件**：因为 `reload=False`，必须**重启 `start.bat`** 后生效；若同时改了前端，重启后再 `Ctrl + F5`。

### 2.2 前后端分离热更新开发模式

```powershell
# 终端 1：启动后端 API
cd E:\Aiwork\douluo-webui\backend
python -m app.main

# 终端 2：启动前端 Vite 开发服务器（自动代理 /api 到 127.0.0.1:8765）
cd E:\Aiwork\douluo-webui\frontend
npm run dev
```

访问 `http://127.0.0.1:5173` 即可享受 HMR 热更新。开发完毕后务必执行前端生产构建，确保单端口 `8765` 产物同步更新。

---

## 3. 配置加载体系与模型能力

`ConfigManager`（`backend/app/config.py`）按以下优先级合并配置（后者覆盖前者）：

1. `SettingsModel` 代码默认值（`archive_root` 默认 `G:\jiuguan\斗罗世界`）。
2. `backend/.local_settings.json`（存储本地 `archive_root` 指针，当目录存在时不落盘敏感 Key）。
3. `{archive_root}/_webui_data/settings.json`（主持久化配置文件）。
4. 环境变量：`DOULUO_ARCHIVE_ROOT`（强制覆盖档案根目录）、`OPENAI_API_KEY`（当配置中 `llm.api_key` 为空时兜底）。

**API Key 脱敏保护**：`GET /api/settings` 返回掩码格式（如 `sk-a...1234`），`PUT /api/settings` 收到掩码占位符时自动保留原密钥不覆盖。

**模型探测与思考强度**：
- `POST /api/settings/discover-models` 支持简写 `IP:端口`（如 `127.0.0.1:11434`），自动补全协议与 `/v1/models` 探测路径。
- `infer_reasoning_capability()` 自动识别 `o1/o3/o4/gpt-5/deepseek-r1/qwq/gemini-2.5/claude-3.7/4` 等推理模型并给出推荐 `reasoning_effort` 档位；未手动选择时默认空字符串，请求体不透传该字段。

---

## 4. 校验、构建与测试命令

每次迭代改动后必须执行以下三项检查：

```powershell
# 1. 前端 TypeScript 与 Vue 模板类型检查
cd E:\Aiwork\douluo-webui\frontend
node ./node_modules/vue-tsc/bin/vue-tsc.js --noEmit

# 2. 前端生产构建（输出到 frontend/dist）
node ./node_modules/vite/bin/vite.js build

# 3. 后端单元测试
cd E:\Aiwork\douluo-webui\backend
pytest -q
```

### 当前测试覆盖清单（`backend/tests/test_core.py`，11 项用例）

1. `test_file_guard_newlines_backups_and_forbidden_paths`：强制换行符、`_备份/` 自动备份、绝对禁写清单、底牌隔离与日志脱敏、外部修改冲突检测。
2. `test_stream_patch_interceptor_and_inventory`：`STATE_PATCH` 跨 chunk 流式拦截、尾逗号与杂乱 JSON 容错、背包增删改结算。
3. `test_episode_compaction_failure_protection_and_slot_fork`：结卷 JSON 失败零污染保护、分卷提交、分叉读档、`auto_before_load` 禁止删除、分支导出脱敏。
4. `test_api_endpoints_and_zero_token_commands`：`/api/state` 底牌防泄露、0 Token 指令、Media/TTS 降级、静态媒体白名单代理。
5. `test_llm_discover_models_from_ip_port`：`IP:端口` 归一化与模型自动发现。
6. `test_new_game_reset_and_opening_slices`：开局定向切片与新档重置保护。
7. `test_ui_block_interception_and_fallback_parser`：`UI_BLOCK` 流式拦截与旧格式启发式回退解析。
8. `test_strip_status_card_and_sync_pc_fields`：内联状态卡清洗与主角属性回写。
9. `test_scene_header_and_dialogue_json_protocol`：`<<<SCENE_HEADER>>>` + `<<<DIALOGUE>>>` 流式拦截防泄露、中英文别名与数组容错、多轮历史回填。
10. `test_pc_panel_key_normalization_and_ordering`：主角面板英文键归一化去重与字段固定排序。
11. `test_mandatory_ui_block_prompt_and_tolerant_actions`：每轮 IC 必出选项提示词、历史 `UI_BLOCK` 序列化与 `options`/纯字符串列表容错。

---

## 5. 常见维护与扩展指南

### 5.1 调整提示词协议时的注意事项
- **保护 Prefix Cache**：静态规则写入 `context_builder.py` 的 `STATE_PATCH_PROTOCOL`（Layer 0）；每轮动态提醒写入 Layer 3，避免把动态变量塞进 Layer 0/1。
- **同步历史回填**：若新增结构化块，必须在 `format_message_for_llm_history()` 中同步回填，否则多轮之后模型会因上下文示范缺失而遗漏该块。
- **流式防泄露**：任何新分隔符必须在 `StreamPatchInterceptor.feed()` 的 `keep` 窗口长度计算中纳入，防止分隔符被 TCP/SSE chunk 截断后漏出半个标签。

### 5.2 恢复暂隐的「支线台账」展示
- 取消注释 `frontend/src/components/RightPanel.vue` 中的 `Compass` 图标、`useArchiveStore`/`quests` 引用及「支线台账」`<section>`。
- 取消注释 `frontend/src/components/ChatPane.vue` 中 `formatPatchSummary()` 的 `quest_updates` 分支，然后重新构建前端。

### 5.3 新增 0 Token 本地直出指令
1. 在 `backend/app/routers/state.py` 的 `run_local_command()` 中增加分支，返回 `{"command": ..., "token_cost": 0, "markdown": ...}`。
2. 在 `frontend/src/components/ChatPane.vue` 的 `.quick-bar` 中添加对应按钮并调用 `sessionStore.runLocalCommand('指令名')`。

---

## 6. 常见故障排查

| 现象 | 原因 | 处理方式 |
| :--- | :--- | :--- |
| 发送消息返回 `409` 弹窗 | 外部编辑器修改了 `跑团存档.md` 或 `支线台账.md` | 在弹窗选择「重新载入外部修改」或「保留 WebUI 状态」（亦可于设置页关闭外部冲突检测）。 |
| 请求静态图片返回 `403` | 请求路径不在 `影像/角色图/` 或 `影像/剧情图/` 白名单内，或试图访问底牌 | 将可展示的剧情图片置于 `影像/剧情图/`，严禁放开 `_主线底牌.md` 或根目录通配读取。 |
| 页面修改后未生效 | 前端未重新构建，或修改了后端未重启 `start.bat` | 按第 2.1 节确认是否需要执行 `vite build` / 重启 `start.bat` / 浏览器 `Ctrl + F5`。 |
| 模型偶发不输出 JSON 或缺选项 | 模型本身遵循度偏低或上下文被旧格式污染 | 开启设置页 Debug 模式展开 `raw_response` 检查原始输出；必要时微调温度、开启适度 `reasoning_effort` 或新开分支测试。 |
