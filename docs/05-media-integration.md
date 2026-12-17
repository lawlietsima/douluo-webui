# 05 · 生图与短视频（Media）后续对接指南

本项目已为场景插画（生图）与剧情短视频（出片）预留完整的抽象契约、异步后台队列、LLM 自动触发字段与前端展示槽。后续接入本地 ComfyUI 或云端视觉生成 API 时，遵循本指南即可安全落地。

---

## 1. 现状盘点：已就绪的基础设施

| 层级 | 文件位置 | 已实现能力 |
| :--- | :--- | :--- |
| **数据与配置契约** | `backend/app/schemas.py` | 已定义 `MediaRequest(kind, characters, scene_summary, prompt_hint, output_dir, extra)`、`MediaResult(status, asset_path, asset_url, mime_type, message)`、`MediaSettings(enabled, provider_type, endpoint, extra)`、`TriggerMediaRequest`、`TaskInfo`。 |
| **Provider 抽象层** | `backend/app/providers/media_provider.py` | 已提供 `MediaProvider` 抽象基类（`health_check` / `generate_image` / `generate_video`）、`NoOpMediaProvider` 降级与工厂函数 `create_media_provider(settings)`。 |
| **异步后台调度器** | `backend/app/task_runner.py` | 已实现 `TaskRunner(max_concurrency=2)`，支持 `submit`、`list_tasks`、`cancel` 及 `before_run` / `after_run` 生命周期钩子，防止并发爆显存。 |
| **手动 & 自动触发链路** | `backend/app/routers/media_tts.py`<br>`backend/app/routers/chat.py` | ① 手动：`POST /api/media/trigger`（已接入 `TaskRunner` 入队，返回 `task_id`）、`GET /api/tasks`、`POST /api/tasks/{task_id}/cancel`。<br>② 自动：LLM 在 `STATE_PATCH.media_intent` 输出意图时，`chat.py` 自动构造 `MediaRequest` 触发并推送 `media_event` SSE 事件。 |
| **前端入口与展示槽** | `frontend/src/components/ChatPane.vue`<br>`frontend/src/components/RightPanel.vue`<br>`frontend/src/components/SettingsModal.vue` | 快捷栏已有「出图」「出片」按钮；消息卡片已预留 `msg.media_attachments` 图片/视频渲染槽；右侧栏已展示后台任务队列状态；设置抽屉已有「出图/出片」配置页。 |

---

## 2. 资产安全红线与落盘路径规范（必读）

接入任何写盘逻辑前，必须严格遵守 `FileGuard`（`backend/app/file_guard.py`）的资产保护规则：

- **绝对禁写目录（只读参考，严禁覆盖或写入）**：
  - `影像/_脸模/`（角色人脸基准模版）
  - `影像/角色图/`（官方/固定立绘）
  - `影像/成片/`（手工归档成片）
  - `影像/衣装卡/*.md`、`影像/_角色图总目.md`、`影像/换装菜单.md`
- **推荐落盘目录**：
  - **剧情生图**：写入 `{archive_root}/影像/剧情图/{branch_id}/ep_{nn}_{msg_id}_{uuid}.png`（已在 `ALLOWED_MEDIA_PROXY_PREFIXES` 白名单中，前端可直接通过 `/api/assets/file?ref=影像/剧情图/...` 访问）。
  - **短视频出片**：建议写入 `{archive_root}/影像/剧情图/{branch_id}/videos/` 或扩展 `FileGuard.ALLOWED_MEDIA_PROXY_PREFIXES` 新增 `_webui_data/cache/media` 供 WebUI 隔离托管，避免触碰 `影像/成片/` 禁写区。

---

## 3. 后端接入步骤

### 3.1 实现 `MediaProvider` 并接入 `TaskRunner`

建议按引擎在 `backend/app/providers/` 新增适配模块（如 `media_comfyui.py`、`media_openai.py`），并在 `create_media_provider()` 中注册：

1. **避免阻塞主对话 SSE**：
   - 当前 `chat.py` 处理 `patch_obj.media_intent` 时直接 `await generate_image(m_req)`；接入耗时 10–60 秒的真实引擎后，**务必改为通过 `runtime.task_runner.submit(kind="media", ...)` 异步提交**，先向前端发送 `MediaResult(status="queued")` 事件，待任务完成后回写对应 `msg_id` 的 `media_attachments`。
2. **完成回写机制**：
   - 在 `_run_media(provider, m_req, branch_id, session_id, msg_id)` 完成后，将 `MediaResult(status="done", asset_path=..., asset_url="/api/assets/file?ref=...", mime_type="image/png")` 追加到对应 `ep_XX.jsonl` 消息的 `media_attachments` 中持久化。
   - 若涉及本地显存与本地 LLM 共用同一 GPU，可利用 `TaskRunner.register_before_run` / `after_run` 钩子串行化调度（将 `max_concurrency` 设为 `1`）。

### 3.2 场景 Prompt 组装与角色一致性方案

后端已拥有生成高质量、低 OOC 画面所需的全部结构化上下文，组装生图 Prompt 时建议融合以下信息：

1. **场景时空与氛围**：直接取当前消息 `SceneHeader`（`time`、`clock`、`region`、`location`、`ambient`）决定光照、时段色温与环境构图。
2. **在场人物与穿搭**：
   - 取 `req.characters`（默认取当前 `present_characters`）及 `STATE_PATCH.outfit_changes` / `影像/衣装卡/`（只读）拼接服装细节。
   - **角色一致性（本地 ComfyUI 强烈推荐）**：按角色名只读检索 `影像/_脸模/{角色}.*` 或 `影像/角色图/{角色}/` 首张立绘作为 IP-Adapter / PuLID / InstantID / Flux-Kontext 的参考图输入。
3. **可选 Prompt 翻译器**：复用 `runtime.get_llm()` 的 `complete_json(use_compaction=True)` 将中文剧情摘要 + 场景横幅转为目标生图模型所需的英文/结构化提示词与负向提示词。

### 3.3 主流引擎适配参考

| 引擎类型 | `provider_type` 建议值 | 接口调用要点 |
| :--- | :--- | :--- |
| **本地 ComfyUI** | `comfyui` | 在 `settings.media.extra` 中指定工作流模板 JSON 路径（如 `image_workflow` / `video_workflow`）与节点映射（Prompt 节点 ID、参考图节点 ID）；调用 `POST {endpoint}/prompt` 提交，轮询 `/history/{prompt_id}` 或监听 WebSocket，完成后通过 `/view` 拉取产物并落盘至 `影像/剧情图/`。 |
| **OpenAI 兼容生图**（DALL-E / Flux / SiliconFlow 等） | `openai_image` | 调用 `POST {endpoint}/images/generations`，接收 `b64_json` 或下载 URL 落盘至 `影像/剧情图/`，返回统一本地代理 `asset_url`。 |
| **短视频工作流**（ComfyUI Wan/LTX / 云端图生视频） | `comfyui` / `video_api` | `generate_video()` 优先复用同消息刚生成的 `scene` 关键帧图片作为首帧图（I2V），输出 `.mp4`（`mime_type="video/mp4"`），落盘受控目录并更新任务进度 `progress`。 |

---

## 4. 前端联动改造指南

1. **任务轮询与消息局部刷新**：
   - 在 `useTaskStore.ts` 中，当存在 `status` 为 `queued` 或 `running` 的媒体任务时启动轻量定时轮询（如每 2 秒调用 `GET /api/tasks`）；检测到任务变为 `done` 后停止轮询，调用 `sessionStore.refreshAllState({ preserveScroll: true })`（或按 `msg_id` 局部更新 `media_attachments`）立即展现图片/视频。
2. **消息级触发与灯箱预览**：
   - 可在 `ChatPane.vue` 助手卡片底部操作栏（与编辑/重生成并列）补充单条消息的「为此幕出图」按钮，直接传递该消息的 `msg_id`、`scene_header` 与片段摘要。
   - 为 `.media-img` 增加点击放大灯箱预览与下载按钮。
3. **设置页注册**：
   - 在 `SettingsModal.vue` 的「出图/出片 → 适配器类型」下拉框中注册新增 `provider_type`，并在 `extraJson` 中提供默认模板提示及连通性测试按钮。

---

## 5. 联调与验收清单

- [ ] `settings.media.enabled = false` 或 `provider_type = "noop"` 时，点击「出图/出片」和触发 `media_intent` 均优雅降级，不报错。
- [ ] 生成产物仅写入白名单目录（如 `影像/剧情图/`），经 `FileGuard` 校验绝不修改 `影像/_脸模/`、`影像/角色图/`、`影像/成片/` 或 `影像/衣装卡/*.md`。
- [ ] `STATE_PATCH.media_intent` 触发后台任务时不阻塞主聊天流 `done` 事件，右侧任务面板可实时查看进度并支持取消。
- [ ] 生成完成后图片/视频自动出现在对应对话卡片的 `media_attachments` 槽位，且刷新页面后持久化可见。
- [ ] 分支导出（ZIP）时确认不包含超出预期的超大缓存文件或敏感凭证。
