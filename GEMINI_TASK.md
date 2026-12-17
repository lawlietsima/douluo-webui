@Gemini Local Mcp 继续迭代我的本地跑团 WebUI 项目：`E:\Aiwork\douluo-webui`

### 第一步：先读项目记忆（必做）
- 请先读取 `E:\Aiwork\douluo-webui\docs\PROJECT_MEMORY.md` 获取当前项目的完整上下文、不可回退红线、四大 JSON 协议、避坑备忘与测试基准；涉及具体模块再按需查阅 `docs/01-requirements.md` ~ `docs/05-media-integration.md` 及对应源码。

### 协作与收尾铁律
1. **保持兼容**：严格遵守 `docs/PROJECT_MEMORY.md` 中的视觉交互红线、`FileGuard` 资产与底牌隔离规则，以及 Prefix Cache 分层约定。
2. **同步更新项目记忆（必做）**：本轮开发只要涉及**新功能、协议/交互调整、注意事项、避坑经验或文档改动**，收尾前必须同步更新 `docs/PROJECT_MEMORY.md`（以及对应的 `docs/0X-*.md`），方便下一次直接开启新任务。
3. **验证与生效说明**：每次改动后直接运行前端检查构建（`node ./node_modules/vue-tsc/bin/vue-tsc.js --noEmit`、`node ./node_modules/vite/bin/vite.js build`）与后端测试（`pytest -q`），并在回复末尾明确告知需要**重启 `start.bat`** 还是只需浏览器 **`Ctrl + F5` 刷新**。

---
**本轮需求**：
（在这里填写你要开发的新功能，例如：按 `docs/04-tts-integration.md` 接入 CosyVoice2 / GPT-SoVITS 配音；或按 `docs/05-media-integration.md` 接入本地 ComfyUI 生图……）
