# 06 · Qwen3-TTS 本地音色克隆与情欲/情绪配音对接方案（规划稿）

> **状态**：仅方案规划（未执行代码修改与环境部署）。  
> **适用项目**：`E:\Aiwork\douluo-webui`（《斗罗世界》本地跑团 WebUI）。  
> **目标**：独立部署一个可复用的本地 `Qwen3-TTS-12Hz-1.7B-Base` 公用语音服务，支持多角色零样本音色克隆、多情绪（含气声、情欲对话、娇喘、喘息、呻吟等高张力表达）切换，并与本项目的 `TTSProvider` 契约、缓存体系、`StrataElasticScheduler` 显存调度及前端播放队列无缝对接。

---

## 1. 项目现状与核心痛点诊断

经检查 `E:\Aiwork\douluo-webui` 现有代码，全链路预埋已高度完善，但落地 Qwen3-TTS 仍有 4 个工程关键点必须显式设计：

| 维度 | 项目现状（已就绪） | 落地 Qwen3-TTS 需解决的缺口 |
| :--- | :--- | :--- |
| **对白与情绪源** | `context_builder.py` 强制输出 `<<<DIALOGUE>>>{"speaker","text","emotion"}<<<END_DIALOGUE>>>`；`patch_processor.py` 解析为 `MessageSegment`；前端严格隐藏 `emotion`（`PROJECT_MEMORY.md` 红线 #5）。 | LLM 输出的 `emotion` 是 2–8 字自由中文短语（如「压抑低喘」「冷漠敷衍」），而 `Qwen3-TTS-Base` 不支持 `instruct`，只能通过切换参考音频复刻情绪，必须建立**情绪槽位路由与降级链**。 |
| **后端契约与路由** | `schemas.py` 已定义 `TTSRequest` / `TTSResult` / `TTSSettings` / `VoiceProfile`；`routers/media_tts.py` 已暴露 `/api/tts/speak`、`/api/tts/voices`、`/api/tts/cache/{cache_id}`；`routers/state.py` 在 `/api/state` 中调用 `health_check()`。 | `tts_provider.py` 仅有 `NoOpTTSProvider`，且 `create_tts_provider(settings)` 尚未传入 `archive_root`（无法直接落盘 `_webui_data/cache/tts/`）；缺少 `/api/tts/health` 与 `/api/tts/reload`。 |
| **显存三方共存** | `providers/vram_scheduler.py` 已实现 `StrataElasticScheduler`，协调本地 **Strata LLM（18500）** 与 **ComfyUI（8188）** 的显存弹性缩容与 `/free` 释放。 | `Qwen3-TTS-1.7B` 在 BF16 下占 **5–6 GB 显存**。若直接常驻且不联动 `vram_scheduler`，与 Strata + ComfyUI 并发时极易 OOM；若每句都重载模型，延迟又不可接受。 |
| **情欲/非语言发声** | `04_尺度与情缘档.txt` 与亲密剧情会产生大量气声对白、断续喘息、娇喘与呻吟。 | 纯 TTS 遇到无实义词的纯呻吟/连续喘息容易产生电音、吞音或机械感，需要**「情绪参考库 + 干声音效双轨混拼」**机制。 |

---

## 2. 总体架构设计

采用**「独立公用 TTS 微服务 + douluo-webui 轻量适配器」**解耦架构：TTS 服务独立维护 Python 3.12 环境与 GPU 推理进程，暴露标准 HTTP 接口，不仅服务于 `douluo-webui`，后续也可直接供其他本地应用调用。

```text
+-----------------------------------------------------------------------------+
|  douluo-webui Frontend (Vue 3 + Pinia, 127.0.0.1:8765)                      |
|  ChatPane(.tts-btn 播放/停止) | useTaskStore(单例播放器+队列+预取)          |
|  useSessionStore(SSE segments 触发 auto_play) | SettingsModal(配音配置页)   |
+--------------------------------------+--------------------------------------+
                                       | REST: /api/tts/{speak,voices,health,reload,cache/*}
                                       v
+-----------------------------------------------------------------------------+
|  douluo-webui Backend (FastAPI, Python 3.13)                                |
|  Qwen3TTSProvider(TTSProvider)                                              |
|   ├─ 1. 三层声线解析 (voice_id -> voice_map -> fallback_voices)             |
|   ├─ 2. 确定性缓存命中检查 ({archive_root}/_webui_data/cache/tts/*.wav)     |
|   ├─ 3. 显存调度协调 (StrataElasticScheduler + ComfyUI 抢占卸载钩子)        |
|   └─ 4. 原子落盘写入 (.tmp -> fsync -> os.replace)                          |
+--------------------------------------+--------------------------------------+
                                       | HTTP (httpx, 默认 http://127.0.0.1:9880)
                                       v
+-----------------------------------------------------------------------------+
|  独立公用服务: qwen3-tts-service (FastAPI, Python 3.12, 0.0.0.0:9880)       |
|   ├─ 模型常驻/按需加载器 (Qwen3-TTS-12Hz-1.7B-Base, BF16, 空闲自动卸载TTL)  |
|   ├─ 多角色情绪 Prompt 缓存池 (create_voice_clone_prompt, x_vector_only=False)|
|   ├─ 情绪路由器 (2-8字中文 emotion -> 9 大情绪桶 + 降级回退链)               |
|   └─ 双轨合成管线: 对白走 Qwen3-TTS | 纯喘息/标签走 SFX 干声 + Crossfade 拼接|
+-----------------------------------------------------------------------------+
```

---

## 3. 资产生产方案：从单母本到“全情绪 + 情欲声库”

### 3.1 推荐角色声库目录规范（存放于公用服务内）
建议独立建仓于 `E:\Aiwork\qwen3-tts-service\`，声库资产按角色 ID 隔离，完全不触碰 `douluo-webui` 的 `FileGuard` 禁写目录：

```text
E:\Aiwork\qwen3-tts-service\
├── models/
│   └── Qwen3-TTS-12Hz-1.7B-Base/          # 核心克隆模型（显存<=6G 可换 0.6B-Base）
├── voice_bank/
│   ├── voices_config.json                 # 全局角色、情绪参考音频、精确文本与别名配置
│   ├── xiaowu/                            # 小舞（其他角色如 bibidong/zhuzhuqing/ningrongrong 同理）
│   │   ├── origin.wav                     # 唯一原始干净母本（5~10s，无 BGM）
│   │   ├── refs/                          # 情绪参考音频（严格 5~10s，首秒即入戏）
│   │   │   ├── neutral.wav                # 平静/日常
│   │   │   ├── happy.wav                  # 愉悦/娇俏/轻快
│   │   │   ├── angry.wav                  # 愤怒/冷厉/呵斥
│   │   │   ├── sad.wav                    # 委屈/低落/哽咽
│   │   │   ├── cold.wav                   # 冷漠/疏离/威严
│   │   │   ├── shy.wav                    # 害羞/慌乱/娇嗔
│   │   │   ├── breathy.wav                # 气声/耳语/情欲撩拨对白
│   │   │   ├── panting.wav                # 急促喘息/颤声/轻娇喘对白
│   │   │   └── moan_intense.wav           # 高张力呻吟/失控/哭腔喘息对白
│   │   └── sfx/                           # 可选：纯非语言干声库（用于双轨混拼）
│   │       ├── pant_soft_01.wav
│   │       ├── pant_fast_01.wav
│   │       ├── moan_short_01.wav
│   │       └── sigh_breathy_01.wav
│   └── _fallbacks/                        # 龙套兜底通用声线（female_young / male_young / elder / narrator）
├── tools/
│   └── build_emotion_refs.py              # 离线批量制库工具（抽卡 / Seed-VC 批量换声）
└── server.py                              # FastAPI 公用服务主入口
```

### 3.2 离线生成不同情绪母带的两条路线（一次性制作，永久复用）

1. **常规情绪（`neutral` / `happy` / `angry` / `sad` / `cold` / `shy`）**：
   - **路线 A（高质量推荐）**：用 `Qwen3-TTS-12Hz-1.7B-CustomVoice`（同性别预设音色 + `instruct` 飙戏）生成 6–8 秒“演技母带” → 用开源 **Seed-VC** 将母带音色一键转换为目标角色的 `origin.wav` → 人工核对文本后入库 `refs/`。
   - **路线 B（零额外模型）**：直接用 `Base` 模型加载 `origin.wav`，输入强情绪诱导词抽卡 3–5 次择优入库。
2. **情欲对话、气声、娇喘、喘息、呻吟（`breathy` / `panting` / `moan_intense` 与 `sfx/`）**：
   - **核心方法（演技母带 + Seed-VC 批量迁移）**：`CustomVoice` 对高尺度拟声表现有限，最稳妥的做法是先准备一套**纯净无 BGM 的通用演技干声母带**（覆盖耳语对白、颤声喘息、轻/重娇喘、短促呻吟等，男女声各一套即可）→ 用 **Seed-VC** 批量与各角色的 `origin.wav` 做零样本变声，一次性批量产出全员（如小舞、朱竹清、比比东、千仞雪、胡列娜、唐月华等）的 `breathy/panting/moan_intense` 参考音频及 `sfx/` 干声素材。
   - **`ref_text` 标注硬规范**：参考音频中的每一声气音与拟声词（`哈……`、`嗯……`、`啊……`、`呼……`）都**必须一字不差写入 `ref_text`**，且调用 `create_voice_clone_prompt()` 时**严禁开启 `x_vector_only_mode=True`**，否则会剥离气声质感与呼吸节奏。

### 3.3 双轨发声策略（解决纯喘息/呻吟电音问题）
公用服务在合成前对 `text` 与 `emotion` 做轻量判定：
- **轨道 A（常规及带气声/颤音对白）**：路由至对应情绪桶（如 `breathy` / `panting` / `moan_intense`）的 `voice_clone_prompt` 由 `Qwen3-TTS-Base` 合成；对文本做轻量标点规整（保留 `……`、`—`、`、` 等停顿符以诱导换气声）。
- **轨道 B（纯非语言拟声或混合段落）**：
  - 规则 1：若整句去除标点后**仅由拟声字构成**（正则匹配 `^[哈啊嗯呜唔呼嘶嘤哼呃呀哦]+$` 且长度 ≤ 12 字），且该角色存在对应情绪的 `sfx/` 素材 → 直接从 `sfx/` 中轮询/随机抽取（避免连续重复），零延迟且真人质感最佳。
  - 规则 2：若文本中混有显式音效标签（如 `[pant]`、`[moan]`、`[sigh]`）或前导纯喘息分段（如 `"哈啊……嗯……慢一点，别碰那里……"`）→ 将前导纯喘息切出匹配 `sfx/`，后段实义台词走 `Qwen3-TTS-Base`，两者经 **RMS 响度对齐 + 40ms Crossfade 淡入淡出** 无缝拼接为单条 WAV 返回。
  - 规则 3：若角色未配置 `sfx/`，自动回退纯轨道 A 合成，不报错。

---

## 4. 情绪路由器设计（无缝适配《斗罗世界》自由 `emotion`）

`douluo-webui` 现有协议输出 2–8 字自由中文情绪（如 `"强忍羞耻低喘"`、`"娇嗔带恼"`），**无需修改 `context_builder.py` 的 Layer 0 协议（保护 Prompt Prefix Cache）**，由公用服务端内置关键词路由表 + 降级链自动映射：

| 标准情绪桶 | 命中关键词示例（按优先级匹配） | 缺失时的降级回退链 |
| :--- | :--- | :--- |
| `moan_intense` | `呻吟`、`淫叫`、`失控`、`高潮`、`求饶`、`哭腔喘`、`崩坏`、`浪叫` | `moan_intense → panting → breathy → shy → neutral` |
| `panting` | `娇喘`、`喘息`、`急喘`、`低喘`、`颤声`、`气喘`、`呼吸紊乱`、`断续` | `panting → breathy → shy → neutral` |
| `breathy` | `气声`、`耳语`、`情欲`、`魅惑`、`撩拨`、`呢喃`、`低语`、`暧昧`、`沙哑`、`湿软` | `breathy → shy → neutral` |
| `shy` | `害羞`、`羞耻`、`娇嗔`、`慌乱`、`脸红`、`扭捏`、`嗔怪` | `shy → happy → neutral` |
| `angry` | `愤怒`、`暴怒`、`呵斥`、`怒喝`、`咬牙`、`厌恶`、`杀意`、`挑衅` | `angry → cold → neutral` |
| `cold` | `冷漠`、`疏离`、`威严`、`冰冷`、`敷衍`、`嘲讽`、`高傲` | `cold → neutral` |
| `sad` | `悲伤`、`低落`、`委屈`、`哽咽`、`绝望`、`疲惫`、`叹息`、`落寞` | `sad → neutral` |
| `happy` | `开心`、`轻快`、`俏皮`、`笑意`、`得意`、`雀跃`、`温柔` | `happy → neutral` |
| `neutral` | 默认兜底 / 未命中任何关键词 | `neutral`（必填保底） |

---

## 5. 独立公用服务 API 契约（`0.0.0.0:9880`）

公用服务对外暴露清晰、与业务无关的 REST 协议，方便 `douluo-webui` 及后续任意项目复用：

| 方法与路径 | 用途 | 请求 / 响应要点 |
| :--- | :--- | :--- |
| `GET /health` | 极速健康检查（供 `/api/state` 探测） | 返回 `{status: "online", model_loaded: bool, device, vram_allocated_mib, voice_count, emotions_total}`；不触发模型加载，耗时 < 20ms。 |
| `GET /v1/voices` | 列出所有已配置角色与情绪 | 返回 `{voices: [{voice_id, name, character_hint, emotions: [...], has_sfx: bool}]}`。 |
| `POST /v1/tts` | 核心语音合成接口 | **入参 JSON**：`{voice_id, text, emotion?, language="Chinese", enable_sfx_stitch=true, speed=1.0, seed?}`。<br>**响应**：`200 OK`，`Content-Type: audio/wav`，响应头附带 `X-Resolved-Voice`、`X-Resolved-Emotion`、`X-Duration-Ms`、`X-Synthesis-Mode`（`tts`/`sfx`/`hybrid`）。 |
| `POST /v1/voices/reload` | 热重载 `voices_config.json` | 无需重启进程即可刷新新增角色/情绪参考音及其 prompt 缓存。 |
| `POST /v1/vram/unload` | 显存主动卸载（联动 ComfyUI） | 将 Qwen3-TTS 模型移出 GPU 并执行 `torch.cuda.empty_cache()`，返回释放后的显存统计。 |
| `POST /v1/vram/load` | 显存主动预热（可选） | 提前将模型与 prompt 缓存载回 GPU，消除首句冷启动延迟。 |

**公用服务安全与并发设计**：
- **GPU 串行锁**：服务内部维护单把 `asyncio.Lock`，多客户端并发请求自动排队，杜绝并发 OOM。
- **可选鉴权**：通过环境变量 `TTS_API_KEY` 控制；留空时仅建议本机/内网使用，配置后要求 `Authorization: Bearer <key>`，便于后续走 `frp` / `Cloudflare Tunnel` 远程调用。
- **懒加载 + 空闲自动卸载（Idle TTL）**：支持 `IDLE_UNLOAD_SEC`（默认可设为 `0` 常驻，或在单卡显存紧张时设为 `120` 秒）；空闲超时自动卸载模型回 CPU/释放显存，下次 `/v1/tts` 请求时自动重加载。

---

## 6. 与 Strata / ComfyUI 的三方显存协同方案

本项目现有 `backend/app/providers/vram_scheduler.py` 已通过 `StrataElasticScheduler` 协调 Strata 与 ComfyUI。接入 Qwen3-TTS 后，按硬件条件提供两档运行模式（通过 `settings.tts.extra.vram_mode` 配置）：

| 模式 | 适用硬件 | 运行机制 | 延迟表现 |
| :--- | :--- | :--- | :--- |
| **`resident`（常驻共存，推荐）** | ≥ 24 GB 显存，或 Strata 留有 ≥ 7 GB 余量 / 使用 `0.6B-Base` | Qwen3-TTS 常驻显存不卸载；仅在 **ComfyUI 触发出图前**，由 `vram_scheduler` 顺带调用一次 `POST /v1/vram/unload` 腾挪显存，出图完毕后下次 TTS 自动懒加载恢复。 | 首句 **1.5–4 秒**，连播体验丝滑。 |
| **`elastic`（弹性抢占）** | 12–16 GB 单卡，需与 Strata LLM 共享显存 | 合成时通过 `scheduler.acquire_vram(reserve_mib=6500, min_required_mib=5200, elastic_vram=True)` 向 Strata 申请缩容；采用**延迟归还窗口（Batch Grace Window，例如 15 秒内有连续对白复用本次缩容窗口，静默超时后再 `unload` 并通知 Strata 恢复）**，避免一句话缩容/恢复一次导致卡顿。 | 单轮首句约 **4–6 秒**，同轮后续对白 **2–3 秒**。 |

---

## 7. `E:\Aiwork\douluo-webui` 逐文件改动蓝图（仅规划，未修改）

### 7.1 后端改动清单

| 文件路径 | 改动类型 | 具体设计 |
| :--- | :--- | :--- |
| `backend/app/providers/tts_qwen3.py` | **新增** | 实现 `Qwen3TTSProvider(TTSProvider)`：<br>1. **三层声线解析**：`req.voice_id` → `settings.voice_map[req.character]` → `extra.fallback_voices`（按称谓/性别关键词匹配，兜底 `default`）。<br>2. **确定性缓存**：复用 `compute_tts_cache_id(character, text, resolved_voice_id, req.emotion)`，优先检查 `{archive_root}/_webui_data/cache/tts/{cache_id}.wav`；命中直接返回 `cached=True`。<br>3. **请求合成与原子落盘**：调用 `POST {endpoint}/v1/tts`（读超时 60s），音频字节通过 `.tmp → flush → fsync → os.replace` 原子写入缓存目录，读取响应头 `X-Duration-Ms` 填充 `TTSResult.duration_ms`。<br>4. **健康检查**：`GET {endpoint}/health`（严格 2.5s 超时），失败降级 `ServiceStatus(status="offline")`，绝不阻塞 `/api/state`。<br>5. **显存模式支持**：按 `extra.vram_mode` 决定直连或走 `scheduler.acquire_vram()`。 |
| `backend/app/providers/tts_provider.py` | 修改 | `create_tts_provider(settings: TTSSettings, archive_root: str \| Path \| None = None)` 注册 `provider_type == "qwen3_tts"`；`enabled=False` 时统一回退 `NoOpTTSProvider`。 |
| `backend/app/providers/__init__.py` | 修改 | 导出 `Qwen3TTSProvider`。 |
| `backend/app/providers/vram_scheduler.py` | 修改 | 新增 `cleanup_qwen3_tts(client, endpoint)`；在 `media_comfyui.py` 申请显存前，若检测到 `tts.enabled && tts.provider_type == "qwen3_tts"` 且开启了 `yield_to_media`，先调用 `POST {tts_endpoint}/v1/vram/unload` 防 OOM。 |
| `backend/app/runtime.py` | 修改 | `get_tts_provider()` 透传 `archive_root=self.config.settings.archive_root`。 |
| `backend/app/routers/media_tts.py` | 修改 | 新增 `GET /api/tts/health`（对齐 `/api/media/health`，供设置抽屉测试连通）与 `POST /api/tts/reload`（代理触发公用服务热重载音色库）。 |
| `backend/tests/test_core.py` | 修改 | 补充 `Qwen3TTSProvider` 单元测试：缓存命中跳过 HTTP、首次合成原子落盘、三层声线兜底解析、健康检查超时降级、`enabled=False` 降级。 |

> **确认无需改动的文件**：`context_builder.py`（Layer 0–4 与 `<<<DIALOGUE>>>` 协议已完整保留 `emotion`）、`patch_processor.py`、`file_guard.py`（`_webui_data/cache/tts/` 已在隔离区且 `/api/tts/cache/{cache_id}` 已做路径遍历校验）。

### 7.2 前端改动清单（严格遵守 `PROJECT_MEMORY.md` 视觉与交互红线）

| 文件路径 | 改动类型 | 具体设计 |
| :--- | :--- | :--- |
| `frontend/src/stores/useTaskStore.ts` | 修改 | 1. 维护全局单例 `HTMLAudioElement`、播放态 `playingKey`（`msgId:segIdx`）、合成加载态 `loadingKey`、顺序播放队列 `ttsQueue`。<br>2. 升级 `speakDialogue(key, character, text, emotion, cachedId?)`：再次点击同句立即停播；点新句中断旧句；已有 `cachedId` 时直接播 `/api/tts/cache/{cacheId}` 零延迟；合成完成后回写 `seg.tts_cache_id`。<br>3. 新增 `enqueueAutoPlay(msgId, segments)`（仅推入 `seg.type === 'dialogue'`，支持**预取下一句**以消除句间空白）与 `stopTTS()`。 |
| `frontend/src/stores/useSessionStore.ts` | 修改 | 1. 收到 SSE `segments` 事件后，若 `settingsStore.settings.tts.enabled && settingsStore.settings.tts.auto_play`，自动调用 `taskStore.enqueueAutoPlay()`。<br>2. 在切换分支、读档、回溯、重生成、清空历史、中止流式生成时统一调用 `taskStore.stopTTS()`。 |
| `frontend/src/components/ChatPane.vue` | 修改 | 1. 历史卷与当前卷两处 `.tts-btn` 接入状态反馈：空闲显示 `Volume2`、合成中显示旋转 `Loader2`、播放中显示高亮 `Square`（仅使用 `lucide-vue-next` 纯 SVG 图标，禁用 Emoji）。<br>2. **继续严守红线**：正文中绝不渲染 `seg.emotion` 文字，绝不引入原生弹窗。 |
| `frontend/src/components/SettingsModal.vue` | 修改 | 1. 「适配器类型」下拉框新增 `qwen3_tts`（Qwen3-TTS 本地音色克隆服务），默认端点占位 `http://127.0.0.1:9880`。<br>2. 新增「检测连通（`/api/tts/health`）」「拉取可用音色（`/api/tts/voices`）」「热重载声库（`/api/tts/reload`）」「试听测试」操作按钮（结果以应用内 Toast/状态条展示）。<br>3. 结构化展示高级项：显存协同模式（`resident` / `elastic`）、生图时让出显存开关（`yield_to_media`）、开启 SFX 混拼开关（`enable_sfx_stitch`）、默认兜底声线映射，与 `extraJson` 双向同步。 |

---

## 8. 推荐配置示例（`settings.json` 中的 `tts` 段）

```json
{
  "tts": {
    "enabled": true,
    "auto_play": false,
    "provider_type": "qwen3_tts",
    "endpoint": "http://127.0.0.1:9880",
    "voice_map": {
      "小舞": "xiaowu",
      "宁荣荣": "ningrongrong",
      "朱竹清": "zhuzhuqing",
      "比比东": "bibidong",
      "千仞雪": "qianrenxue",
      "胡列娜": "huliena",
      "唐月华": "tangyuehua"
    },
    "extra": {
      "api_key": "",
      "timeout_sec": 60,
      "vram_mode": "resident",
      "yield_to_media": true,
      "enable_sfx_stitch": true,
      "elastic_vram": false,
      "reserve_mib": 6500,
      "min_required_mib": 5200,
      "fallback_voices": {
        "default": "female_young",
        "male": "male_young",
        "elder": "elder_neutral"
      }
    }
  }
}
```

---

## 9. 分阶段实施路线与验收清单

### 阶段规划
1. **Phase 1 · 独立公用服务落地（`E:\Aiwork\qwen3-tts-service`）**：配置 Python 3.12 环境、下载 `Qwen3-TTS-12Hz-1.7B-Base`、跑通 `/health`、`/v1/voices`、`/v1/tts`、`/v1/vram/unload` 及 `start_tts.bat` 一键启动。
2. **Phase 2 · 首批核心角色声库建库**：先挑选 1–2 名常驻角色（如小舞、朱竹清），通过 `origin.wav` + 演技母带 + Seed-VC 产出 `neutral / happy / angry / shy / breathy / panting / moan_intense` 参考音频与 `sfx/` 干声素材，验收情绪区分度与气声自然度。
3. **Phase 3 · `douluo-webui` 后端适配**：新增 `tts_qwen3.py`，接入 `tts_provider.py`、`runtime.py`、`vram_scheduler.py`、`media_tts.py`，补齐 `pytest` 单测。
4. **Phase 4 · `douluo-webui` 前端播放器与设置页**：补齐 `useTaskStore` 播放器与预取队列、`useSessionStore` 自动连播与停播钩子、`ChatPane.vue` 按钮状态及 `SettingsModal.vue` 配置项；同步更新 `docs/04-tts-integration.md` 与 `docs/PROJECT_MEMORY.md`。

### 验收清单
- [ ] **离线降级**：关闭 `qwen3-tts-service` 或设置 `enabled=false` 时，`/api/state` 响应耗时不受阻塞，TopBar 状态灯正确显示离线/未启用，点击朗读给出 Toast 提示而非报错。
- [ ] **单句与缓存**：点击任意 `<<<DIALOGUE>>>` 行朗读按钮正常出声；二次点击同一句命中 `_webui_data/cache/tts/{cache_id}.wav`（`cached: true`），零延迟重播。
- [ ] **情绪与情欲还原**：日常对白与亲密/喘息对白能通过隐藏 `emotion` 自动路由至对应情绪桶；纯拟声短句与混合喘息段平滑自然，无明显电音或爆音；界面保持纯净不泄露 `emotion` 文案。
- [ ] **自动连播与中断**：开启 `auto_play` 后多角色连续对白按出场顺序播报、无多轨重叠；切分支/读档/回溯/点停止立即静音清空队列。
- [ ] **三方显存安全**：TTS 推理后再触发 ComfyUI 生图不触发 OOM，且生图完成后再次点击 TTS 可自动恢复服务。
- [ ] **工程质量门禁**（实施阶段执行）：`vue-tsc --noEmit` 通过、`vite build` 成功、`pytest -q` 全绿。
