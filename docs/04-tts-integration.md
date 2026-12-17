# 04 · 语音 TTS 后续对接指南

本项目已完成从**大模型结构化对白采集 → 后端抽象契约与缓存路由 → 前端朗读入口与设置面板**的全链路预埋。后续对接任意本地或云端 TTS 引擎，仅需实现具体 `TTSProvider` 并在前端补齐音频播放控制即可。

---

## 1. 现状盘点：已就绪的基础设施

| 层级 | 文件位置 | 已实现能力 |
| :--- | :--- | :--- |
| **结构化对白与情绪源** | `backend/app/context_builder.py`<br>`backend/app/patch_processor.py` | 强制模型以 `<<<DIALOGUE>>>{"speaker","text","emotion"}<<<END_DIALOGUE>>>` 输出对白，精确解析为 `MessageSegment(type="dialogue", speaker, text, emotion)`。界面隐藏 `emotion` 文字，后台完整保留并透传。 |
| **数据与配置契约** | `backend/app/schemas.py` | 已定义 `VoiceProfile`、`TTSRequest(character, text, voice_id, emotion, extra)`、`TTSResult(status, audio_url, cache_id, cached, duration_ms, message)`、`TTSSettings(enabled, auto_play, provider_type, endpoint, voice_map, extra)`。 |
| **Provider 抽象层** | `backend/app/providers/tts_provider.py` | 已提供 `TTSProvider` 抽象基类（`health_check` / `list_voices` / `synthesize`）、`NoOpTTSProvider` 优雅降级、工厂函数 `create_tts_provider(settings)` 及确定性哈希 `compute_tts_cache_id(character, text, voice_id, emotion)`。 |
| **后端 API 与缓存服务** | `backend/app/routers/media_tts.py` | 已暴露：`POST /api/tts/speak`、`GET /api/tts/voices`、`GET /api/tts/cache/{cache_id}`（安全正则校验 + 读取 `{archive_root}/_webui_data/cache/tts/{cache_id}.{mp3\|wav\|ogg\|m4a}`）。 |
| **前端入口与配置** | `frontend/src/components/ChatPane.vue`<br>`frontend/src/stores/useTaskStore.ts`<br>`frontend/src/components/SettingsModal.vue` | 每条对白行已带单句朗读按钮并调用 `taskStore.speakDialogue(speaker, text, emotion)`；设置抽屉「配音服务」页已支持配置 `enabled`、`auto_play`、`provider_type`、`endpoint`、`voice_map`（JSON）、`extra`（JSON）。 |

---

## 2. 后端接入步骤

### 2.1 实现具体 `TTSProvider` 子类

建议在 `backend/app/providers/` 下按引擎拆分模块（如 `tts_openai.py`、`tts_gptsovits.py`、`tts_cosyvoice.py`），并在 `tts_provider.py` 的 `create_tts_provider()` 按 `settings.provider_type` 路由实例化。

**核心实现规范**：
1. **确定性缓存命中优先**：
   - 先解析角色音色：`voice_id = req.voice_id or self.settings.voice_map.get(req.character) or self.settings.extra.get("default_voice")`。
   - 调用 `cache_id = compute_tts_cache_id(req.character, req.text, voice_id, req.emotion)`。
   - 检查 `{archive_root}/_webui_data/cache/tts/{cache_id}.{ext}` 是否已存在；若命中，直接返回：
     ```python
     TTSResult(status="done", audio_url=f"/api/tts/cache/{cache_id}", cache_id=cache_id, cached=True)
     ```
2. **原子落盘缓存**：合成后的音频字节通过临时文件 + `os.replace` 写入 `_webui_data/cache/tts/{cache_id}.{ext}`（注意：`create_tts_provider` 需接收 `cache_dir: Path` 参数，由 `AppRuntime.get_tts_provider()` 传入 `self.guard.root / "_webui_data" / "cache" / "tts"`）。
3. **健康检查与超时降级**：`health_check()` 使用短超时（2–3 秒）探测端点，不可达时返回 `ServiceStatus(name="tts", status="offline", message=...)`，绝不阻塞 `/api/state` 主流程。
4. **合成失败隔离**：异常捕获后返回 `TTSResult(status="error", message=...)`，不影响正常文字跑团。

### 2.2 角色声线映射与设定集联动

设定集内已自带角色声线提取脚本 `跑团索引.py --voice <角色名>` 与 `02_人物志.txt` 声线描述，推荐采用三层声线解析策略：

1. **显式映射优先**：`settings.tts.voice_map`（例如 `{"唐三": "tangsan_calm", "小舞": "xiaowu_lively", "器灵": "qiling_soft", "旁白": "narrator"}`）。
2. **称谓兜底映射**：在 `settings.tts.extra.fallback_voices` 中配置通用声线（如 `male_young`、`female_young`、`elder`、`default`），供「车夫」「差役」「灰衣少年」等临时龙套使用。
3. **情绪参数路由（利用 `req.emotion`）**：

| 推荐对接引擎 | 协议与端点示例 | `emotion` 映射方式 |
| :--- | :--- | :--- |
| **OpenAI 兼容 TTS**（含 Edge-TTS / Kokoro / ChatTTS 代理） | `POST {endpoint}/audio/speech` | 将 `req.emotion` 拼入 `instructions`（如 `gpt-4o-mini-tts`）或通过 `extra` 映射语速 `speed` |
| **GPT-SoVITS API v2** | `POST {endpoint}/tts` | 按 `voice_map` 定位角色目录，依据 `emotion` 关键词匹配对应情绪参考音频（`ref_audio_path` + `prompt_text`），未命中回退默认参考音频 |
| **CosyVoice / CosyVoice2** | `POST {endpoint}/inference_instruct2` | `instruct_text` 直接传入 `f"请用「{req.emotion}」的语气朗读"`，天然契合本项目中 2–8 字中文情绪短语 |
| **IndexTTS / Fish Speech** | `POST {endpoint}/v1/tts` | 通过 `reference_id` 绑定角色音色，支持情绪参考音或标签透传 |

---

## 3. 前端播放器与自动朗读改造指南

当前前端 `useTaskStore.speakDialogue()` 仅请求 `/api/tts/speak` 并对 `disabled` 做 Toast 提示，接入真实引擎时建议补充以下最小改动：

1. **全局音频播放状态（`frontend/src/stores/useTaskStore.ts`）**：
   - 维护单例 `HTMLAudioElement`、当前正在播放的键（`playingKey`）、播放队列 `ttsQueue: Array<{ key, character, text, emotion }>`。
   - 收到 `res.status === 'done' && res.audio_url` 时加载并播放；再次点击同一句时停止播放；点击新一句时中断当前音频并立即切播。
   - 同步把返回的 `res.cache_id` 回写到前端内存中的 `seg.tts_cache_id`，二次重听可直接播放 `/api/tts/cache/{cache_id}` 零延迟。
2. **自动连播（`settings.tts.auto_play`）**：
   - 在 `useSessionStore.ts` 收到 SSE `segments` 事件后，若 `settings.tts.enabled && settings.tts.auto_play`，按顺序把本轮所有 `seg.type === 'dialogue'` 推入 `ttsQueue` 逐条合成并播放（可选预取下一条减少句间停顿）。
   - 切换分支、回溯、清空历史或点击中止时清空队列并停止播放。
3. **UI 反馈与设置页注册**：
   - `ChatPane.vue`：在正在朗读的对白行 `.tts-btn` 上增加高亮态或 `Square` 停止图标；保留情绪不展示在正文的约定。
   - `SettingsModal.vue`：在「配音服务 → 适配器类型」下拉框中注册新增的 `provider_type`（如 `openai_tts`、`cosyvoice`、`gpt_sovits`），并增加「拉取可用音色（调用 `GET /api/tts/voices`）」与「试听测试」按钮。

---

## 4. 联调与验收清单

- [ ] `settings.tts.enabled = false` 或 `provider_type = "noop"` 时，TopBar 状态灯显示未启用，点击朗读返回 `disabled` 提示，不报错。
- [ ] 配置真实端点后，TopBar 配音状态灯变绿；点击对白朗读按钮可正常出声，二次点击同句命中本地缓存（`cached: true`）。
- [ ] `emotion` 字段准确传给引擎（如 CosyVoice `instruct_text` 或参考音频切换），但聊天界面保持纯净不显示情绪文案。
- [ ] 开启 `auto_play` 后多角色连续对白按出场顺序播报，不发生多轨重叠，切换分支/重生成时能立即停播。
- [ ] 服务断连或超时 10 秒时优雅弹出错误提示，不阻塞文字跑团对话流。
