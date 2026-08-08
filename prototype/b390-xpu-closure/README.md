# B390 XPU 闭环原型

## 结论状态

截至 2026-08-08，本机已证明以下两条 legacy 模型路径能够在 Intel Arc B390 上运行：

1. `Qwen/Qwen3-ASR-0.6B` 的音频编码与文本生成。
2. `Qwen/Qwen3-ForcedAligner-0.6B` 的音频编码、thinker logits 与中文字符时间戳输出。

验证分为两层：先用 Windows 离线 TTS 生成的 WAV 做受控诊断，再用一段 38.741 秒、带人工参考文本的自然普通话录音完成正式功能验收。自然录音、联系人信息、逐字稿全文和完整输出均保留在被 Git 忽略的 `.prototype/`，本报告只记录匿名指标与硬件证据。

## 固定身份

- Windows 11 build：`26200`
- GPU：`Intel(R) Arc(TM) B390 GPU`
- PCI device：`8086:B080`
- Windows 驱动：`32.0.101.8356`（2025-11-20）
- PyTorch 所见 runtime driver：`1.13.36020`
- Python：`3.12.13`
- PyTorch：`2.11.0+xpu`
- torchvision：`0.26.0+xpu`
- torchaudio：`2.11.0+xpu`
- qwen-asr：`0.0.6`
- Transformers：`4.57.6`
- attention：eager
- dtype：FP32
- FlashAttention 2：未启用、非依赖

完整已解析环境见 [`environment.txt`](environment.txt)。该清单记录实际环境，但当前尚未归档下载 wheel 文件的 SHA-256，因此 P0 的供应物身份仍未完全闭合。

模型固定为：

- `Qwen/Qwen3-ASR-0.6B@5eb144179a02acc5e5ba31e748d22b0cf3e303b0`
  - `model.safetensors` SHA-256：`79D6CBD4C98C7BBFFE9DB2EDAC07F56CD6637D0D5944B27F6C2B8353840323EA`
  - `config.json` SHA-256：`76D3AE4601CE939830B2517F4A6CADB86CC51316C3900AF6B020B051C21A478C`
- `Qwen/Qwen3-ForcedAligner-0.6B@c7cbfc2048c462b0d63a45797104fc9db3ad62b7`
  - `model.safetensors` SHA-256：`47831D0E82F96B20E9034DBA01A075EE06436654719F6A68289E49F1B65CE0E7`
  - `config.json` SHA-256：`D616C65D46C4B90BDC651B0A0963EA932732241140F337F9BB6B0335A9C8EF09`

## P1：XPU 小张量

PyTorch 成功枚举一个 XPU：

```text
name='Intel(R) Arc(TM) B390 GPU'
device_id=0xB080
total_memory=16841MB
gpu_eu_count=96
```

两个 `1024 × 1024` FP32 张量及结果均位于 `xpu:0`。XPU 内存由 0 增至：

```text
allocated=12,582,912 B
reserved=20,971,520 B
```

与 CPU 参考矩阵乘结果的最大绝对误差为 `0.000244140625`。`PYTORCH_DEBUG_XPU_FALLBACK=1` 未报告回退。

此结果只证明 runtime 与小张量，不证明模型。

## P2：ASR 合成样本诊断

诊断样本：

- Windows 离线 voice：`Microsoft Huihui Desktop`
- 文本：`今天天气很好，我们正在测试语音识别。欢迎使用本地人工智能。`
- WAV：8.106667 秒、PCM S16LE、22,050 Hz、mono
- SHA-256：`969869F31C183CFDAF2B3545A448C6468D631EBFD56E5328954B5992224EC804`

[`run_asr_probe.py`](run_asr_probe.py) 在 `HF_HUB_OFFLINE=1`、`TRANSFORMERS_OFFLINE=1`、`PYTORCH_DEBUG_XPU_FALLBACK=1` 下：

- 断言 782,426,112 个参数和全部 buffers 位于 `xpu:0`。
- 输出与合成原文完全一致的中文文本。
- 保存同时包含 CPU/XPU activity 的 Chrome trace。
- 捕获 XPU device events，包括：
  - `aten::convolution_overrideable` / `gen_conv`
  - `aten::_scaled_dot_product_fused_attention_overrideable`
  - `aten::mm` / `gemm_kernel`
  - `aten::cat`、`aten::mul`、`aten::add`
- `PYTORCH_DEBUG_XPU_FALLBACK=1` 日志未报告 fallback。

单次 profiler 运行：

```text
load_seconds=2.669
inference_seconds=11.791
max_memory_allocated=3,756,767,744 B
max_memory_reserved=3,892,314,112 B
```

这些数字包含 profiler 开销，不是性能基准。

## P3：ForcedAligner 合成样本诊断

[`run_aligner_probe.py`](run_aligner_probe.py) 使用同一音频和文本：

- 断言全部参数和 buffers 位于 `xpu:0`。
- 输出 26 个中文字符的 `text/start_time/end_time`。
- 第一项为 `今: 0.08–0.32 s`，最后一项为 `能: 7.04–7.36 s`。
- 时间序列单调且所有 `end_time >= start_time`。
- profiler 捕获 `gen_conv`、attention、GEMM、GELU、layer norm 等 XPU device events。
- `PYTORCH_DEBUG_XPU_FALLBACK=1` 日志未报告 fallback。

单次 profiler 运行：

```text
load_seconds=2.842
inference_seconds=3.767
max_memory_allocated=3,813,471,232 B
max_memory_reserved=4,024,434,688 B
```

这些数字包含 profiler 开销，不是性能基准。

## 自然普通话验收

私有验收样本是一段 38.741 秒的自然普通话录音，附人工参考文本。输入文件、参考文本、转写全文和 profiler trace 均保留在被 Git 忽略的 `.prototype/`；公开仓库不记录联系人姓名或通话内容。

ASR 验收结果：

- 参考文本与 ASR 输出经去标点、去空白、Latin 小写规范化后均为 114 字符。
- Levenshtein 编辑距离为 10，字符错误率为 **8.77%**。
- 主要错误类型为同音专名、代词和语气词；另有一处删除和一处儿化插入。
- 参数与 buffers 仅位于 `xpu:0`。
- profiler 捕获 `qwen3_asr_audio_encoder`、`qwen3_asr_text_decoder` 及 convolution、attention、GEMM 和生成相关 XPU 事件。
- `PYTORCH_DEBUG_XPU_FALLBACK=1` 未报告 fallback。
- profiler 推理 59.298 秒；峰值分配 3,821,100,032 B、峰值保留 4,227,858,432 B。数字包含 profiler 开销，不是性能基准。

ForcedAligner 验收结果：

- 以本次 ASR 实际文本为对齐输入，输出 111 个结构化时间戳单位，覆盖 0.88–36.80 秒。
- 参数与 buffers 仅位于 `xpu:0`。
- profiler 捕获 `qwen3_aligner_audio_encoder`、`qwen3_aligner_thinker` 及 convolution、attention、GEMM、GELU、layer norm 等 XPU 事件。
- `PYTORCH_DEBUG_XPU_FALLBACK=1` 未报告 fallback。
- profiler 推理 4.972 秒；峰值分配 4,363,491,840 B、峰值保留 4,699,717,632 B。数字包含 profiler 开销，不是性能基准。

因此，自然普通话录音的 ASR 与 ForcedAligner 已按分层验收规则同时形成 B390 GPU 闭环。功能输出正确性、硬件执行和时间戳能力均已取得独立证据。

## CPU 边界

“存在 CPU activity”不等同于关键模型 CPU fallback。本原型允许 CPU 执行文件解码、重采样、processor/tokenizer 控制流、generation 控制流，以及最终 timestamp token 到 NumPy 的后处理。硬件闭环要求关键模型计算具有 XPU device events，且 fallback 诊断没有报告关键模型算子回退；合成诊断与自然录音验收均满足此条件。

## 尚未通过

1. **严格网络审计：**运行时设置了 Hugging Face/Transformers 离线开关并只使用本地模型和本地音频，但没有执行系统级网络封锁、抓包或等价审计，因此不能称端到端离线认证。
2. **wheel 文件哈希：**实际包版本已固定，但原始 wheel 文件 SHA-256 尚未归档。
3. **可共享 trace：**大型 profiler trace 保留在本地 `.prototype/evidence/`，不进入 Git；本报告保留匿名指标，原始 trace 只作受控本地证据。
4. **ASR 与 aligner 共驻：**两条路径分别在独立进程验证；未测试同时持有两套 FP32 模型的峰值内存。
5. **输入覆盖：**M4A/AAC 已通过先转 16 kHz WAV 的路径完成验收；尚未验证 MP3、FLAC、180 秒时间戳边界、长音频切分或多样口音/噪声。

## 正式自然录音验收命令

准备完成本地模型后，在项目根目录运行：

```powershell
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
$env:PYTORCH_DEBUG_XPU_FALLBACK = '1'

.prototype/venv/Scripts/python.exe `
  prototype/b390-xpu-closure/run_asr_probe.py `
  .prototype/samples/acceptance-zh.wav `
  --model .prototype/models/Qwen3-ASR-0.6B `
  --trace .prototype/evidence/acceptance-asr-xpu-trace.json

.prototype/venv/Scripts/python.exe `
  prototype/b390-xpu-closure/run_aligner_probe.py `
  .prototype/samples/acceptance-zh.wav `
  --text '<人工参考文本或保留的 ASR 文本>' `
  --model .prototype/models/Qwen3-ForcedAligner-0.6B `
  --trace .prototype/evidence/acceptance-aligner-xpu-trace.json
```

正式验收必须同时保留音频 SHA-256、人工参考文本、完整 stdout/stderr 和两个 trace。若 ASR 通过而 aligner 失败，按已确认的分层验收规则记录为“ASR B390 闭环成立，时间戳未覆盖”，不能把 ASR 文本当作时间戳。
