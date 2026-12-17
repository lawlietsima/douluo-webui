# 《斗罗世界》本地跑团 WebUI

单机单玩家本地跑团 WebUI（Vue 3 + TypeScript + Pinia + FastAPI），默认仅监听 `http://127.0.0.1:8765`。

## 快速启动（单端口游玩模式）

前端已构建至 `frontend/dist`，双击项目根目录 `start.bat` 或运行：

```bash
cd backend
python -m app.main
```

浏览器访问 `http://127.0.0.1:8765`，在右上角设置中确认 `archive_root`（默认 `G:\jiuguan\斗罗世界`）与 LLM API 配置。

## 开发模式

后端：
```bash
cd backend
python -m app.main
```

前端热更新（代理 `/api` 至 `127.0.0.1:8765`）：
```bash
cd frontend
npm run dev
```

## 运行测试

```bash
cd backend
python -m pytest -v
```

## 项目文档

详见 [`docs/README.md`](./docs/README.md)：

- [产品需求与交互规范](./docs/01-requirements.md)
- [系统架构与协议设计](./docs/02-architecture.md)
- [开发、构建与运维手册](./docs/03-development-guide.md)
- [语音 TTS 后续对接指南](./docs/04-tts-integration.md)
- [生图与短视频后续对接指南](./docs/05-media-integration.md)

