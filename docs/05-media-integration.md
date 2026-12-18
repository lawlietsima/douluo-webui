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

---

## 6. ComfyUI 多参考生图落地与踩坑总结

当前项目已完成本地 ComfyUI（`backend/app/providers/media_comfyui.py`）与多模态提示词优化（`backend/app/routers/media_tts.py`）的联调落地，默认生产工作流为 `设定集/workflows/comfyui_qwen21_edit_9step_api.json`（并保留 `comfyui_krea2_ref_api.json` 作为 Krea2 实验模板）。以下为实际联调中验证过的关键经验与踩坑记录：

### 6.1 踩坑记录

1. **参考图槽位顺序决定服装与比例锚点（`<image1>` 最关键）**
   - `TextEncodeQwenImage21` 以 `<image1>` 作为主编辑锚点，并默认沿用 `<image1>` 的潜空间长宽比。
   - **正确顺序**：`("sheet", 角色图)` → `<image1>`（`"21"`）、`("face", _脸模)` → `<image2>`（`"22"`）、`("bust", _胸量)` → `<image3>`（`"23"`）。若把局部脸模放 `<image1>`，极易丢失全身服装、饰品和头发长度。
2. **多模态 LLM 会误从 `<image3>`（胸量图）抄服装与质感**
   - `_ref_{角色}_胸量` 仅用于参考身材比例，若不在系统提示词中明确禁止，多模态 LLM 会直接描述 `<image3>` 的衣服和摄影质感，从而覆盖 `<image1>` 设定图服装。
   - 已在 `_optimize_comfyui_prompt` 中强制约束：`NEVER copy clothing, outfit, colors, or photographic style from <image3>`。
3. **3D CG / 2.5D 虚拟角色容易被拉成真人摄影（Cosplay 脸）**
   - `qwen_image_2.1_turbo_int8_convrot` 底模以及 `Qwen2.1 一致性无偏移_GH_V1.0`（高权重 `0.45~0.7`）、`bfs_head_v1.1_qwen_2.1` 均带有较强的真人写实先验；直接套用会把 3D CG 角色变成带毛孔/雀斑的真人照片。
   - **应对**：将 `一致性无偏移_GH_V1.0` 降至 `0.25`，并在 `positive_prompt` 首句由 LLM 显式锁定参考图的渲染媒介（如 `3D CG semi-realistic character render, smooth stylized CG skin, not a real-life photograph`）。
4. **`bfs_head_v1.1_qwen_2.1` 不适合 3D CG 原地重绘**
   - 该 LoRA 为真人 `head_swap`（要求 `<image1>` 已经是目标动作/背景），直接接在第一段会锁死原设定图姿势，串联在第二段又会裁成真人摄影大头照，因此正式流未启用。
5. **Krea2 T2I 底模直接多图参考的局限**
   - 使用 `Krea2EncodeRebalance`（编辑模板）驱动 Krea2 T2I 底模（如 `MuseByStable_v15Turbo` / `moodyKrea2Mix`）时，多图输入会直接生成**左右分屏拼图**；
   - 使用 `FL_KreaReference` 对多张不同构图参考图开 `reference_mode: "full"` 会产生**空间重影叠图**；改用 `"context"` 可消除重影但会弱化五官像素还原；
   - 若后续要用 Krea2 一步高还原参考图生图，需配合 `comfyui-krea2edit` 节点与 `krea2_identity_edit_v1_2.safetensors` 等 Edit LoRA。
6. **`CFG = 1.0` 下负面提示词不生效**
   - 9 步 Turbo 工作流（`cfg: 1.0`）下 ComfyUI 会跳过 `negative_prompt` 评估，所有防崩坏、局部露肤与画风限制必须写进 `positive_prompt`；工作流内仍保留基础 `negative_prompt` 以便非 CFG=1 流程合并去重使用。
7. **修改后端代码后必须重启 `8765` 进程**
   - 修改 `media_comfyui.py` / `media_tts.py` 并同步到主目录后，需重启 `python -m app.main`，否则线上仍按旧进程代码组装工作流。

---

## 7. 后续如何接入其他 ComfyUI 工作流

如需接入新模型或新工作流（如 Krea2 Identity Edit、Flux2 / Kontext、Qwen 非 Turbo 原版等），按以下步骤操作：

### 7.1 导出与放置工作流
1. 在 ComfyUI 界面调试通过后，使用 **Save (API Format)** 导出 API JSON（不要直接保存 UI 布局 JSON）。
2. 将文件保存为 **UTF-8（无 BOM）** 编码，放入 `设定集/workflows/<工作流名称>_api.json`。

### 7.2 节点 ID 约定（尽量保持一致，减少设置改动）
在导出的 API JSON 中，建议将核心节点保持以下 ID（与前端「设置」及 `media_comfyui.py` 默认值一致）：
- **参考图 `LoadImage`**：`"21"`（`<image1>` 角色图）、`"22"`（`<image2>` 脸模）、`"23"`（`<image3>` 胸量/补充参考）；若配合缩放节点，使用 `"31"`/`"32"`/`"33"`（`ImageScaleToTotalPixels`）。
- **正向提示词节点**：通用流使用 `"6"`（支持 `inputs.text` 或 `inputs.prompt`）；`TextEncodeQwenImage21` 类工作流使用 `"11"`（后端会自动识别）。
- **负面提示词节点**：通用流使用 `"7"`（`inputs.text`）。
- **采样器与分辨率节点**：`"3"`（`KSampler`，自动注入随机 `seed` 与设置中的 `steps`/`cfg`/`sampler_name`/`scheduler`）、`"5"`（`EmptyLatentImage` 或 `EmptySD3LatentImage`，自动注入设置中的 `width`/`height`）。

### 7.3 后端代码扩展点（仅当新流结构特殊时需要）
若新工作流包含特殊的参考图接线方式（例如 `Krea2EditGroundedEncode` + `Krea2EditModelPatch`、`ReferenceLatent` 链等），在 `backend/app/providers/media_comfyui.py` 的 `_prepare_workflow` 中补充处理：
1. **动态裁剪未用参考槽位**：不同角色拥有的参考图数量可能是 1~3 张，需根据 `uploaded_refs` 长度清理多余的 `2x`/`3x` 节点与编码器输入键（避免缺少第 3 张图时 ComfyUI 报 `image3.png` 不存在）。
2. **提示词 `<imageN>` 标签适配**：支持 `<image1>` 语法的节点（如 Qwen2.1 / Krea2Edit）保留标签；不支持的节点（如 `FL_KreaReferenceGuider`）在注入前自动替换为自然英文指代。
3. **回传最终提示词供调试**：将最终注入工作流的正/负面文本写入 `req.extra["_final_positive_prompt"]` 和 `req.extra["_final_negative_prompt"]`，确保前端 Debug 悬停面板能正常查看与重试。

### 7.4 切换与验收
1. 在网页「设置 → 出图配置」中将工作流路径指向新的 `*_api.json`（若使用通用节点 ID `"6"`/`"7"`，无需修改节点 ID；若使用自定义节点 ID，同步填写对应 ID）。
2. 确认新工作流所需模型与自定义节点在 ComfyUI `/object_info` 中均已就绪后，重启后端并执行一次生图验证尺寸、参考图绑定与生成耗时。
