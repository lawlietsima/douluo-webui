基于你刚才在 **RTX 4080（16GB 显存）+ 64GB 内存** 上实测出的数据，下面是一套**不卸载 Strata、全弹性调度、可直接落地的完整方案**。

---

### 一、 整体架构与实测资源预算

核心思路：由一个本地 Python **调度与 Agent 网关** 统一接管大模型对话和工具调用。平时 Strata 吃满 16GB 显存满速推理；当模型触发 `generate_image` 或 `synthesize_speech` 工具时，网关加锁并按顺序执行：

1. 调用 Strata `POST /v1/vram` 压缩专家缓存，腾出显存
2. 调用 ComfyUI / VoiceStudio 执行推理
3. 强制调用外部服务的释放接口，清空显存和内存缓存
4. 调用 Strata `POST /v1/vram`（传 `null`）将专家缓存拉回 100% 满载，继续生成最终回复

| 模块 | 端口 | 显存预算（基于实测） | 关键策略 |
| --- | --- | --- | --- |
| **Strata 推理引擎** | `18500`（自动探测） | 默认 `~15.6 GiB`；极限释放后保底 `~8.7 GiB` | 开启 `--vram-elastic`，绝不卸载进程，保留 KV Cache |
| **VoiceStudio（TTS）** | `3900` | 申请 `6000 MiB`，保底 `3500 MiB` | 生成完毕立即调 `/system/flush-memory?unload_model=true` |
| **ComfyUI（生图）** | `8188` | 申请 `11264 MiB`，实测可用 `~6.9 GiB` | 必须加 `--lowvram`，出图后调 `/free` 同时清显存与内存 |
| **调度网关（Python）** | `8000` | 0 MiB（纯 CPU） | 全局 `asyncio.Lock` 互斥，自动读 `api_key` 与动态端口 |

> **关键瓶颈提示**：你当前系统内存已用 `53.8 / 63.8 GiB`（仅剩约 `10 GiB` 空闲）。虽然 Windows 页面文件还有 `39.2 GiB` 余量不会直接崩溃，但生图/TTS 跑完如果不清理 **RAM 缓存**，会频繁触发硬盘交换导致整机卡顿。

---

### 二、 三端服务配置清单

#### 1. Strata（已测通，按需微调底线）

你当前配置已经可以稳定腾出 **`~6.9 GiB` 实测显存**，跑 VoiceStudio 和 SDXL（`--lowvram`）完全足够。

如果你后续要跑 **FLUX（Q4 GGUF）**，需要把可用显存从 `6.9 GiB` 提到 **`8.5–9.5 GiB`**，在配置文件 `1c672d1a-e70c-4afa-834a-199e5ee4c9b2.json` 里做以下 3 处调整后重启 Strata：

* `"--kv-resident"` 从 `"32768"` 降为 `"16384"`（或 `"8192"`）
* `"--prefill"` 从 `"4096"` 降为 `"2048"`
* JSON 顶层增加 `"vram_segment_mib": 256`（让显存缩容步长从默认 512 MiB 变细）

#### 2. VoiceStudio（已运行在 `127.0.0.1:3900`）

* 确认生成完成后能主动释放显存：在设置中开启“生成后卸载模型”（或设置环境变量 `OMNIVOICE_OFFLOAD_AFTER_GENERATION=1`），调度器也会在每次合成结束后兜底调用 `POST [http://127.0.0.1:3900/system/flush-memory?unload_model=true](http://127.0.0.1:3900/system/flush-memory?unload_model=true)`。
* 浏览器打开 `[http://127.0.0.1:3900/docs](http://127.0.0.1:3900/docs)` 核对一下你当前版本的具体合成接口路径和字段名（填入下方 `agent_gateway.py` 的 `run_voicestudio_tts` 函数中）。

#### 3. ComfyUI（生图服务）

启动参数强制使用低显存分段加载，避免文本编码器、主模型和 VAE 同时挤在显存里：

```powershell
python main.py --listen 127.0.0.1 --port 8188 --lowvram

```

* **不改 Strata 配置（可用 ~6.9 GiB）**：推荐 **SDXL / Illustrious / Pony**（FP8 或 FP16），峰值显存约 4.5–6 GiB，速度与稳定性最好。
* **调低 Strata 底线后（可用 ~9 GiB）**：可用 **FLUX.1-dev Q4_K_S GGUF**（配合 `ComfyUI-GGUF` 插件 + `t5xxl_fp8` 或 `Q4` 编码器）。

---

### 三、 完整调度器与 Agent 工具网关代码

新建项目目录（如 `E:\Aiwork\strata-orchestrator`），安装依赖：

```powershell
pip install httpx openai fastapi uvicorn

```

#### 文件 1：`vram_scheduler.py`（核心弹性显存调度器）

负责自动读取 Strata 的 64 位内部 `api_key` 和动态端口、加全局互斥锁、处理 `409` 并发冲突、校验实际空闲显存，并在 `finally` 中保证外部清理与 Strata 回收一定执行。

```python
import asyncio
import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Awaitable, Callable, Optional
import httpx

# 你的 Strata 实例配置与运行时目录
INSTANCE_CONFIG = Path(
    r"C:\Users\Lawliet\.strata\data\native-instances\1c672d1a-e70c-4afa-834a-199e5ee4c9b2.json"
)
RUNTIME_DIR = Path(r"C:\Users\Lawliet\AppData\Local\Strata\runtime")
DEFAULT_STRATA_PORT = 18500

VOICESTUDIO_URL = "http://127.0.0.1:3900"
COMFYUI_URL = "http://127.0.0.1:8188"


def load_strata_endpoint() -> tuple[str, str]:
    """动态读取当前 Strata 服务地址与内部 64 位 api_key，避免重启换端口失效"""
    cfg = json.loads(INSTANCE_CONFIG.read_text(encoding="utf-8"))
    api_key = cfg.get("api_key") or cfg.get("env", {}).get("STRATA_API_KEY")
    if not api_key:
        raise RuntimeError(f"配置文件中未找到 api_key: {INSTANCE_CONFIG}")

    port = DEFAULT_STRATA_PORT
    ready_files = sorted(
        RUNTIME_DIR.glob("app-1-*.ready.json"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if ready_files:
        try:
            ready = json.loads(ready_files[0].read_text(encoding="utf-8"))
            if isinstance(ready.get("port"), int):
                port = ready["port"]
        except Exception:
            pass

    return f"http://127.0.0.1:{port}/v1", api_key


class StrataElasticScheduler:
    def __init__(self):
        self.gpu_lock = asyncio.Lock()
        self.client = httpx.AsyncClient(timeout=300.0)

    async def _post_vram(self, reserve_mib: Optional[int], retries: int = 6) -> dict:
        base_url, api_key = load_strata_endpoint()
        headers = {"Authorization": f"Bearer {api_key}"}
        last_err = None

        for attempt in range(retries):
            resp = await self.client.post(
                f"{base_url}/vram",
                headers=headers,
                json={"reserve_mib": reserve_mib},
            )
            # 引擎仍在收尾上一次推理时可能返回 409，短暂等待后重试
            if resp.status_code == 409:
                last_err = resp.text
                await asyncio.sleep(0.5 * (attempt + 1))
                continue
            resp.raise_for_status()
            return resp.json()

        raise RuntimeError(f"Strata /v1/vram 持续返回 409 冲突: {last_err}")

    @asynccontextmanager
    async def acquire_vram(
        self,
        reserve_mib: int,
        min_required_mib: int,
        cleanup_fn: Optional[Callable[[httpx.AsyncClient], Awaitable[None]]] = None,
    ):
        """
        统一弹性显存上下文管理器：
        1. 加锁 -> 2. Strata 缩容并校验实际空闲显存 -> 3. 执行外部任务
        -> 4. 外部强制卸载并清内存 -> 5. Strata 恢复满载
        """
        async with self.gpu_lock:
            result = await self._post_vram(reserve_mib)
            actual_free = result.get("vram_free_mib", 0)

            if result.get("status") != "ok" or actual_free < min_required_mib:
                await self._post_vram(None)
                raise RuntimeError(
                    f"显存释放未达标：需要 >= {min_required_mib} MiB，"
                    f"Strata 触底后仅剩 {actual_free} MiB（返回: {result}）"
                )

            await asyncio.sleep(0.3)
            try:
                yield result
            finally:
                if cleanup_fn is not None:
                    try:
                        await cleanup_fn(self.client)
                    except Exception as exc:
                        print(f"[WARN] 外部服务释放显存失败: {exc}")
                await asyncio.sleep(0.5)

                restored = await self._post_vram(None)
                cur = restored.get("expert_cache_mib", 0)
                full = restored.get("expert_cache_full_mib", 0)
                if cur + 512 < full:
                    print(
                        f"[WARN] Strata 专家缓存未完全收回: {cur}/{full} MiB，"
                        f"请检查外部服务是否有显存残留"
                    )


async def cleanup_voicestudio(client: httpx.AsyncClient):
    await client.post(f"{VOICESTUDIO_URL}/system/flush-memory?unload_model=true")


async def cleanup_comfyui(client: httpx.AsyncClient):
    await client.post(
        f"{COMFYUI_URL}/free",
        json={"unload_models": True, "free_memory": True},
    )


scheduler = StrataElasticScheduler()

```

#### 文件 2：`agent_gateway.py`（Tool Calling 闭环 + 生图/语音执行器）

直接对接 Strata 的 OpenAI 兼容接口（`18500/v1`），把生图和声音克隆注册为 Tool，实现“对话 → 自动让出显存 → 生成图/语音 → 回收显存 → 继续对话”的完整闭环。

```python
import asyncio
import copy
import json
import uuid
from pathlib import Path
import httpx
from fastapi import FastAPI
from openai import AsyncOpenAI
from pydantic import BaseModel

from vram_scheduler import (
    COMFYUI_URL,
    VOICESTUDIO_URL,
    cleanup_comfyui,
    cleanup_voicestudio,
    load_strata_endpoint,
    scheduler,
)

OUTPUT_DIR = Path("./outputs")
OUTPUT_DIR.mkdir(exist_ok=True)

# 你的 ComfyUI API 格式工作流模板（在 ComfyUI 开启 Dev Mode 后用 "Save (API Format)" 导出）
COMFYUI_WORKFLOW_PATH = Path("./workflow_api.json")
COMFYUI_PROMPT_NODE_ID = "6"  # 替换为你工作流里正向提示词 CLIPTextEncode 节点的 ID

app = FastAPI(title="Strata Multimodal Orchestrator")


# ================= 1. 外部工具具体执行逻辑 =================

async def execute_comfyui_image(prompt: str) -> str:
    """释放显存 -> 提交 ComfyUI API 工作流 -> 轮询出图 -> 释放 ComfyUI -> 归还 Strata"""
    async with scheduler.acquire_vram(
        reserve_mib=11264,
        min_required_mib=6500,  # 基于你实测的 7606 MiB（nvidia-smi 7066 MiB）设定
        cleanup_fn=cleanup_comfyui,
    ):
        workflow = json.loads(COMFYUI_WORKFLOW_PATH.read_text(encoding="utf-8"))
        wf = copy.deepcopy(workflow)
        wf[COMFYUI_PROMPT_NODE_ID]["inputs"]["text"] = prompt

        client_id = str(uuid.uuid4())
        resp = await scheduler.client.post(
            f"{COMFYUI_URL}/prompt",
            json={"prompt": wf, "client_id": client_id},
        )
        resp.raise_for_status()
        prompt_id = resp.json()["prompt_id"]

        # 轮询 /history 直到生成完成
        while True:
            await asyncio.sleep(1.0)
            hist_resp = await scheduler.client.get(f"{COMFYUI_URL}/history/{prompt_id}")
            hist = hist_resp.json()
            if prompt_id in hist:
                outputs = hist[prompt_id]["outputs"]
                for node_out in outputs.values():
                    if "images" in node_out and node_out["images"]:
                        img_info = node_out["images"][0]
                        img_resp = await scheduler.client.get(
                            f"{COMFYUI_URL}/view",
                            params={
                                "filename": img_info["filename"],
                                "subfolder": img_info.get("subfolder", ""),
                                "type": img_info.get("type", "output"),
                            },
                        )
                        out_path = OUTPUT_DIR / f"img_{prompt_id[:8]}.png"
                        out_path.write_bytes(img_resp.content)
                        return str(out_path.resolve())
                raise RuntimeError("ComfyUI 任务已完成，但未在输出节点找到图片")


async def execute_voicestudio_tts(text: str, voice_id: str = "default") -> str:
    """释放显存 -> 调用 VoiceStudio 合成语音 -> 卸载 VoiceStudio -> 归还 Strata"""
    async with scheduler.acquire_vram(
        reserve_mib=6000,
        min_required_mib=3500,
        cleanup_fn=cleanup_voicestudio,
    ):
        # 注意：请打开 http://127.0.0.1:3900/docs 核对你当前 VoiceStudio 的具体路径和字段
        resp = await scheduler.client.post(
            f"{VOICESTUDIO_URL}/tts/generate",
            json={"text": text, "voice_id": voice_id},
        )
        resp.raise_for_status()

        out_path = OUTPUT_DIR / f"tts_{uuid.uuid4().hex[:8]}.wav"
        # 如果接口直接返回音频二进制流，直接落盘；如果返回 JSON 路径则按需解析
        if resp.headers.get("content-type", "").startswith("audio/"):
            out_path.write_bytes(resp.content)
            return str(out_path.resolve())
        return json.dumps(resp.json(), ensure_ascii=False)


# ================= 2. 注册给 Strata 的 Tool 定义 =================

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "generate_image",
            "description": "根据英文或中文画面描述生成一张本地图片，返回本地文件路径。",
            "parameters": {
                "type": "object",
                "properties": {
                    "prompt": {
                        "type": "string",
                        "description": "详细的生图提示词（建议英文）",
                    }
                },
                "required": ["prompt"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "synthesize_speech",
            "description": "使用本地声音克隆模型将文本合成为语音文件，返回音频路径。",
            "parameters": {
                "type": "object",
                "properties": {
                    "text": {"type": "string", "description": "需要朗读的文本内容"},
                    "voice_id": {
                        "type": "string",
                        "description": "克隆音色名称或 ID",
                        "default": "default",
                    },
                },
                "required": ["text"],
            },
        },
    },
]


# ================= 3. Agent 对话主循环 =================

class ChatRequest(BaseModel):
    message: str
    model: str = "qwen4-35b-a3b-gsq-rco-iq3_s"


@app.post("/chat")
async def chat_with_tools(req: ChatRequest):
    base_url, api_key = load_strata_endpoint()
    llm = AsyncOpenAI(base_url=base_url, api_key=api_key, timeout=180.0)

    messages = [
        {"role": "system", "content": "你是一个本地多模态助手，可以调用工具生图和合成语音。"},
        {"role": "user", "content": req.message},
    ]

    # 最多允许 3 轮连续工具调用
    for _ in range(3):
        completion = await llm.chat.completions.create(
            model=req.model,
            messages=messages,
            tools=TOOLS,
            tool_choice="auto",
        )
        msg = completion.choices[0].message
        messages.append(msg.model_dump(exclude_none=True))

        if not msg.tool_calls:
            return {"reply": msg.content, "messages": messages}

        # 顺序执行工具（全局 gpu_lock 保证不会并发抢显存）
        for tc in msg.tool_calls:
            args = json.loads(tc.function.arguments or "{}")
            try:
                if tc.function.name == "generate_image":
                    result = await execute_comfyui_image(args["prompt"])
                elif tc.function.name == "synthesize_speech":
                    result = await execute_voicestudio_tts(
                        args["text"], args.get("voice_id", "default")
                    )
                else:
                    result = f"未知工具: {tc.function.name}"
            except Exception as exc:
                result = f"工具执行失败: {exc}"

            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": str(result),
                }
            )

    return {"reply": "达到最大工具调用轮次", "messages": messages}

```

---

### 四、 上线与全链路验收步骤

1. **验证 VoiceStudio 显存释放接口**
先在 VoiceStudio 里生成一段语音，再在 PowerShell 7 运行：
```powershell
Invoke-RestMethod -Method Post "http://127.0.0.1:3900/system/flush-memory?unload_model=true" | ConvertTo-Json

```


*验证*：接口返回 `200`，且 `nvidia-smi` 中显存占用明显下降；同时在浏览器打开 `[http://127.0.0.1:3900/docs](http://127.0.0.1:3900/docs)` 确认合成接口路径与 `execute_voicestudio_tts` 一致。
2. **导出 ComfyUI 工作流并验证低显存释放**
用 `--lowvram` 启动 ComfyUI，在网页端设置里开启 **Dev Mode**，点 **Save (API Format)** 保存为 `workflow_api.json` 放到项目目录，并核对正向提示词节点 ID。跑完一张测试图后执行：
```powershell
Invoke-RestMethod -Method Post "http://127.0.0.1:8188/free" -ContentType "application/json" -Body '{"unload_models": true, "free_memory": true}'

```


*验证*：接口返回 `200`，`nvidia-smi` 显存回落，任务管理器中 ComfyUI 占用的系统内存随之释放。
3. **启动调度网关**
```powershell
uvicorn agent_gateway:app --host 127.0.0.1 --port 8000

```


*验证*：终端显示 `Uvicorn running on [http://127.0.0.1:8000](http://127.0.0.1:8000)` 且无报错。
4. **发起一次端到端多模态测试**
新开一个 PowerShell 窗口发送请求（同时另开窗口跑 `nvidia-smi -l 1` 观察显存曲线）：
```powershell
Invoke-RestMethod -Method Post "http://127.0.0.1:8000/chat" -ContentType "application/json" -Body '{"message": "帮我画一只赛博朋克风格的橘猫，再把这句话读出来：欢迎来到未来世界"}'

```


*验证*：在 `nvidia-smi -l 1` 中可以看到显存经历完整波动——**~15.6 GiB（Strata 思考）→ ~9.3 GiB（释放）→ ComfyUI/VoiceStudio 上升再回落 → ~15.6 GiB（Strata 完全收回并输出最终回答）**，且 `./outputs` 目录下生成对应 `.png` 和 `.wav` 文件。

---

### 五、 长期稳定运行的 3 条红线

1. **不要绕过网关并发调 Strata**：如果外部还有其他客户端在生图期间往 `47831` 或 `18500` 发长对话请求，会和正在运行的 ComfyUI 抢显存，所有调用统一走 `8000` 网关最稳。
2. **盯紧 64GB 内存余量**：如果同时开着浏览器、IDE、WeChat 和 Strata，内存剩不到 10GB 时跑大体积生图模型会掉到页面文件里变慢；ComfyUI 的 `/free` 务必保留 `"free_memory": True`。
3. **重置已暴露的桌面端 Key**：前面对话里贴出过 `47831` 端口的 `sk-strata-...` 网关 Key，如果本机有开启局域网共享或内网穿透（如 Tailscale），建议在 Strata Desktop 设置中重置一次。