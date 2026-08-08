# Qwen3-ASR 官方能力与部署约束

- **研究日期：**2026-08-08
- **范围：**仅核查 Qwen 官方 GitHub、Qwen 官方 Hugging Face 模型卡/配置，以及为 vLLM 平台声明所必需的 vLLM 上游文档。本文不判断 Intel Arc B390 是否能运行；那是另一张票。
- **结论标签：**“文档事实”是来源明示；“源码推断”是对固定源码实际控制流的结论；“未验证”不应当被当作能力或限制。

## 执行结论

1. **官方有三种逻辑模型，六个当前官方 HF checkpoint ID。**识别模型是 `Qwen3-ASR-0.6B` 与 `Qwen3-ASR-1.7B`；时间戳是单独的 `Qwen3-ForcedAligner-0.6B`。每种又有一个 `-hf` 的原生 Transformers checkpoint。[E1][E6]
2. 对目标“常见中文音频文件 → 带时间戳文本”，**中文识别、语言识别、离线转写和长音频分段转写属于 ASR 路径；时间戳不属于 ASR 模型的原生生成输出。**官方 `qwen-asr` 在请求 `return_time_stamps=True` 时必须另外装载 ForcedAligner；无该组件会抛错。[E2]
3. 合理的官方能力链是：本地文件解码/归一化为单声道 16 kHz → Qwen3-ASR 文本 → Qwen3-ForcedAligner 以该文本、音频、语言做对齐 → 字/词级起止时间。对中文，aligner 是支持语言；其返回的单位可为 CJK 字符或词，取决于其文本处理，而不是 ASR 本身生成的 token 时间。[E1][E5]
4. 不应为本票编造 VRAM 门槛。官方给出了 0.6B/1.7B 名称、bf16 示例/配置和可下载权重文件，却没有给出按模型、batch、音频长度、后端或时间戳组合的峰值显存表。开启时间戳时两个模型对象同时被 wrapper 持有，故部署容量显然不能只按 ASR 一个 checkpoint 规划；确切峰值须由后续 B390 原型实测。[E2][E8]
5. 官方路径并未声称原生 Windows 支持。Qwen 的 Docker 说明是 NVIDIA Container Toolkit/`--gpus all` 路径；其 vLLM 可选依赖固定为 `0.14.0`，而 vLLM 0.14 上游安装文档明确称只支持 Linux、Windows 不原生支持。**这不等于 Transformers 路径在 Windows 被官方否定，只表示本次证据中没有 Qwen 的原生 Windows 支持声明，且不能把 vLLM 当作原生 Windows 方案。**[E1][E4][E9]

## 证据与版本范围

Qwen GitHub 仓库在研究日没有发布 tag/release 可供固定；以下源码以当时 `main` 的 **`7c6daf77a2421100f5fb066495372c00129d39ff`** 固定。其 `pyproject.toml` 的 `qwen-asr` 版本是 **0.0.6**。[E1][E4]

Hugging Face 是可变资产，因此以下为研究日 API 所见 revision 的固定快照；不要把“当前 main”代替它们：

| 逻辑模型/发布形式 | 官方 HF ID | 固定 revision |
|---|---|---|
| ASR 0.6B，Qwen package 格式 | `Qwen/Qwen3-ASR-0.6B` | [`5eb144179a02acc5e5ba31e748d22b0cf3e303b0`](https://huggingface.co/Qwen/Qwen3-ASR-0.6B/tree/5eb144179a02acc5e5ba31e748d22b0cf3e303b0) |
| ASR 1.7B，Qwen package 格式 | `Qwen/Qwen3-ASR-1.7B` | [`7278e1e70fe206f11671096ffdd38061171dd6e5`](https://huggingface.co/Qwen/Qwen3-ASR-1.7B/tree/7278e1e70fe206f11671096ffdd38061171dd6e5) |
| ForcedAligner 0.6B，Qwen package 格式 | `Qwen/Qwen3-ForcedAligner-0.6B` | [`c7cbfc2048c462b0d63a45797104fc9db3ad62b7`](https://huggingface.co/Qwen/Qwen3-ForcedAligner-0.6B/tree/c7cbfc2048c462b0d63a45797104fc9db3ad62b7) |
| ASR 0.6B，原生 Transformers | `Qwen/Qwen3-ASR-0.6B-hf` | [`7f1569a48a89f3e3f4dc3a5c9d28bddd903bc76c`](https://huggingface.co/Qwen/Qwen3-ASR-0.6B-hf/tree/7f1569a48a89f3e3f4dc3a5c9d28bddd903bc76c) |
| ASR 1.7B，原生 Transformers | `Qwen/Qwen3-ASR-1.7B-hf` | [`bcd2b5b7f32b480ab5790554cfa8347f246a14f3`](https://huggingface.co/Qwen/Qwen3-ASR-1.7B-hf/tree/bcd2b5b7f32b480ab5790554cfa8347f246a14f3) |
| ForcedAligner 0.6B，原生 Transformers | `Qwen/Qwen3-ForcedAligner-0.6B-hf` | [`c07281df297b9905d24a508279258cccf987a064`](https://huggingface.co/Qwen/Qwen3-ForcedAligner-0.6B-hf/tree/c07281df297b9905d24a508279258cccf987a064) |

“`-hf`”是 Qwen 2026-06-26 宣布的 native Transformers support，不是新增的第四种 ASR 功能模型；但其权重文件、入口和依赖路线应视为独立可部署 artifact，不能在没有验证的情况下与旧格式混用。[E1][E6]

### ModelScope 交叉核查（同为官方一手资产）

研究日交叉检查的 ModelScope 官方资产为旧格式的 `Qwen/Qwen3-ASR-1.7B`、`Qwen/Qwen3-ASR-0.6B` 和 `Qwen/Qwen3-ForcedAligner-0.6B`。其 API 的 `ModelRevisions` 为 `null`，没有可用 tag/不可变 revision；因此不像 HF revision 那样可固定到 SHA。此结论只描述研究日检查到的三个 ModelScope 资产，**不**表示 Hugging Face 的三个 `-hf` artifact 不存在。[E12][E13][E14]

ModelScope 将两个 ASR 资产标作 `Qwen3ASRForConditionalGeneration` / `qwen3_asr`、PyTorch/safetensors、BF16、Apache-2.0；其页面元数据显示 1.7B 为两个 shard、4.70 GB、**2,349,217,408** parameters，0.6B 为一个 safetensors、1.876 GB、**938,008,576** parameters；aligner 是 BF16 PyTorch/safetensors、一个 1.836 GB 文件（NAR 是 Qwen README 对该 aligner 的功能说明）。[E1][E12][E13][E14] 这里有一个未解释的命名/元数据差异：模型 ID 后缀是 `1.7B`/`0.6B`，但 ModelScope 报告的参数计数是 2.349B/0.938B。官方来源未说明计数口径，故本文将后缀作为**官方型号名称**，不将它当作可相互换算的精确 parameter/VRAM 值。

ModelScope 页面未显示原生托管 API inference、demo/experience 或 vLLM/LMDeploy/Ollama/SGLang 集成配置；1.7B/0.6B 页面可见需登录的 Alibaba PAI Model Gallery Deploy 链接。这是**该页元数据的缺项**，不能反推这些后端或第三方部署绝对不存在。[E12][E13]

## 官方模型能力清单

| 模型 | 文档事实：用途与语言 | 与本目标的关系 |
|---|---|---|
| Qwen3-ASR-0.6B | 语言识别与 ASR；30 种语言加 22 种中文方言；离线/流式；语音、歌声、带 BGM 歌曲。[E1] | 可将普通话 `Chinese`（或自动识别）转为文本。较小的名义规格不代表已证实的某个 VRAM 值。 |
| Qwen3-ASR-1.7B | 与 0.6B 相同的支持语言/方言和推理模式。[E1] | 同上；选择质量/容量取舍是后续原型问题，不把 README 的基准成绩外推为本机表现。 |
| Qwen3-ForcedAligner-0.6B | 非自回归文本–语音强制对齐；中文、英语、粤语、法语、德语、意大利语、日语、韩语、葡语、俄语、西语；语音输入。[E1] | 这是官方时间戳补件，接受 ASR 文本（也可来自别的 ASR）和音频。 |

官方把 ASR 的“52”拆成 **30 languages + 22 Chinese dialects**；其中中文/粤语均在支持表中。它列出的 30 个语言是 Chinese、English、Cantonese、Arabic、German、French、Spanish、Portuguese、Indonesian、Italian、Korean、Russian、Thai、Vietnamese、Japanese、Turkish、Hindi、Malay、Dutch、Swedish、Danish、Finnish、Polish、Czech、Filipino、Persian、Greek、Hungarian、Macedonian、Romanian；22 个方言/变体在 [E1] 的发布表中逐项列出。[E1]

## 官方推理入口与输入契约

### 入口

| 入口 | 文档事实/源码事实 | 时间戳状态 |
|---|---|---|
| `qwen-asr` Transformers wrapper | `Qwen3ASRModel.from_pretrained(...)` 后调用 `.transcribe(...)`；内部是 `AutoModel` + `AutoProcessor`，再调用 `.generate(...)`。[E2] | 初始化时另传 `forced_aligner`，并在 `.transcribe(..., return_time_stamps=True)` 启用。[E1][E2] |
| `qwen-asr` vLLM wrapper | `Qwen3ASRModel.LLM(...)`；内部 `vllm.LLM(...).generate(...)`。`qwen-asr-serve` 是 `vllm serve` wrapper；README 也给出 OpenAI-compatible chat completions / transcription API。[E1][E2][E4] | 批量离线 wrapper 可接 aligner；**流式**只在 vLLM，且不支持 batch 或 timestamps。[E1][E2] |
| 官方 CLI/demo | package 暴露 `qwen-asr-demo`、`qwen-asr-demo-streaming`、`qwen-asr-serve`；README 为 demo 提供 Transformers/vLLM 与可选 aligner 参数。[E1][E4] | demo 仅在提供 `--aligner-checkpoint` 时显示/产生 timestamps；流式 demo 没有 timestamps。[E1] |
| 原生 Transformers `-hf` checkpoint | 模型卡要求 `transformers>=5.13.0`；示例为 `AutoProcessor` + `AutoModelForMultimodalLM`，以 `apply_transcription_request(...)` 准备输入后 `.generate(...)`；也展示 pipeline/chat template。[E6] | ASR 模型卡只给识别输出；带时间戳仍是单独 ForcedAligner 模型卡所述对齐路径。[E6][E7] |
| ForcedAligner 直接入口 | `Qwen3ForcedAligner.from_pretrained(...).align(audio, text, language)`；`-hf` 模型卡也给 Transformers token-classification 对齐入口。[E1][E5][E7] | 返回每项 `text`、`start_time`、`end_time`。 |

### 音频、语言和批处理

`qwen-asr` 的单个 `audio` 元素接受：本地路径、`http/https` URL、base64（含 `data:audio...`）或 `(np.ndarray, sample_rate)`；列表表示 batch。源码把所有输入下混为 mono、重采样为 **16,000 Hz**、转 float32，峰值超过 1 时按峰值归一化，再夹到 `[-1, 1]`。URL/base64 用 `soundfile` 解码，本地路径走 `librosa.load`；因此官方**没有**承诺一个按扩展名列出的“所有常见文件格式”清单，实际可解码格式仍取决于随环境可用的 `soundfile`/`librosa` 解码器。已解码 array 是接口最明确的规避格式路径。[E1][E3]

原生 `-hf` 模型卡演示 path/URL/chat audio 和 list batch；它没有在该卡中声明 legacy wrapper 的 base64 或 `(np.ndarray, sr)` 输入契约。因此这些输入形式只应归属 `qwen-asr` legacy wrapper，不能无证外推给 native Transformers entry point。[E6]

批处理是**多条独立单音频请求**：源码构造的每个 request 恰有一个 audio payload，`audio=[...]` 仅把多样本并行/分块处理；`context` 与 `language` 可为标量广播或等长列表。`language="Chinese"` 是允许的规范名称；`None` 是自动语言识别。传了 language 时 wrapper 修改 prompt，要求文本型输出。[E2][E3]

这意味着离线目标的输入可完全使用本地路径或已解码数组；不要向 URL 入口传真实音频。模型权重/依赖的首次获取与离线转写阶段需在实施时分开控制，官方 wrapper 的 URL 功能本身会联网。[E2][E3]

### 长度与上下文

- **文档事实：**ASR 文档称支持 long audio，ForcedAligner 对“up to 5 minutes of speech”预测 arbitrary units 的时间戳。[E1][E7]
- **源码推断（固定 main）：**`.transcribe()` 在无时间戳时按 `MAX_ASR_INPUT_SECONDS=1200`（20 分钟）切片；启用时间戳时按 `MAX_FORCE_ALIGN_INPUT_SECONDS=180`（3 分钟）切片，寻找低能量边界、无重叠/无缺口，并给后续对齐结果加回 offset。它不是“拒绝长音频”的检查，而是 wrapper 分段行为。[E2][E3]
- **冲突，不能抹平：**同一官方 README/model card 的 aligner 说 **5 分钟**，而当前官方 wrapper 集成时间戳路径选择 **180 秒** chunk。源码中的直接 `.align()` 没有显式时长拒绝。故“aligner 的已文档化能力”是最多 5 分钟；“当前集成 ASR→timestamps wrapper 的实际单对齐 chunk”是 180 秒。超过 180 秒的本地结果如何在词边界、文本拼接上保持最佳质量，未由官方验收或基准证明。[E1][E2][E3][E5]
- **生成/上下文：**wrapper 默认 `max_new_tokens` 为 Transformers 512、vLLM 4096，且 README 示范长音频时增大该值；它不是音频时长保证。1.7B-hf 配置有 `max_position_embeddings=65536`，但其音频窗口字段的单位/是否构成用户可依赖的秒数上限没有在配置中说明，不能换算出时长限制。[E2][E8]

## 时间戳：模型原生与额外组件的边界

**ASR 原生提供：**语言和文本。`ASRTranscription.time_stamps` 的源码注释明确是 ForcedAligner output；当 `return_time_stamps=True` 而没有装载 aligner 时 wrapper 抛 `ValueError`。因此不能把 `generate()` 或 ASR text marker 误称为内建 word timestamps。[E2]

**ForcedAligner 提供：**给定音频、文本和语言的对齐，官方文档称“word or character level”；源码的单位分词是语言相关的：中文/混合 CJK 为字符（连续 Latin/数字/撇号串保留），日文用 `nagisa`、韩文用 `soynlp`，其他语言按空白切词后仍拆嵌入的 CJK。它输出每个单位的秒级 `start_time`/`end_time`。固定配置的 `timestamp_segment_time=80`，源码把 timestamp ID 乘此值（毫秒）后除以 1000，并把输出 round 到 3 位小数：这是**源码推断的 80 ms 时间栅格**，不是官方承诺的 1 ms 精度、准确度或每段可返回 token 数上限。[E1][E5][E10]

对中文的推荐能力组合因而是：ASR 以 `Chinese`（或自动识别）转写，随后把该段文本连同相同音频送给 `Qwen3-ForcedAligner-0.6B`、语言 `Chinese`。文本错误会成为 forced alignment 的输入条件；官方来源没有给出本机中文文件的端到端时间戳准确率承诺。[E1][E2][E5]

## 后端、精度、模型规格与内存事实

- `qwen-asr` **0.0.6** 的固定源码依赖 `transformers==4.57.6`、`accelerate==1.12.0`、`nagisa==0.2.11`、`soynlp==0.0.493`，可选依赖 `vllm==0.14.0`；其余如 `qwen-omni-utils`、`librosa`、`soundfile` 等在 metadata 未 pin。Python 元数据声明 `>=3.9`；同一 README 建议建立 Python 3.12 环境。[E4][E1]
- `-hf` ASR 模型卡反而写明原生 Transformers 从 **`transformers>=5.13.0`** 开始。它与 qwen-asr 自带自定义 backend 的 `4.57.6` pin 是两条官方入口的版本约束；官方未在这些来源中声明它们可安全装入同一环境。应分别锁定/验证，不能把二者拼成未经验证的依赖组合。[E4][E6]
- Qwen README 推荐（非强制）FlashAttention 2 来降低 GPU memory/加速，要求兼容硬件且仅在 fp16/bf16 使用；示例把 `attn_implementation="flash_attention_2"` 注释为可选。模型卡没有把特定 attention 实现列为 ASR 的必需条件；`-hf` 配置 dtype 是 bf16。[E1][E6][E8]
- Qwen README 的 vLLM 部署节又推荐 pre-release/nightly cu129 wheel，和 package pin 的 `vllm==0.14.0` 并存。前者是部署指引，后者是 package metadata；官方未给出本票目标平台的已验证组合，需记录为**版本/路径冲突待原型解析**，而不是擅自选择一个。[E1][E4]
- 研究日 HF 文件清单的 safetensors **磁盘**大小：旧格式 ASR 0.6B **1,876,091,704 B**、ASR 1.7B **4,698,521,512 B**、ForcedAligner **1,835,544,544 B**；`-hf` 分别 **1,564,928,088 B**、**4,076,193,080 B**、**1,835,545,960 B**。这是下载/存储事实，**不是 VRAM 数字**。[E11]
- 源码会在同一 `Qwen3ASRModel` 实例保留 ASR model 和可选 forced aligner，并按 batch、长度、dtype/attention 后端执行；所以 timestamp 方案的运行内存还受两套权重、激活、生成 KV/填充、解码和 batch 影响。官方没有提供可据此换算的峰值测量，任何“需要 X GB VRAM”的说法在本票证据范围内都是未验证。[E2][E5]

## 给后续 B390 原型的硬约束（不作后端结论）

1. 验收“带时间戳”时，必须实际加载官方 `Qwen3-ForcedAligner-0.6B`/`-hf` 并输出 item 的 `text/start_time/end_time`；只运行 Qwen3-ASR text 不满足目标。[E2][E5]
2. 测试输入必须覆盖本地中文文件解码、mono/16 kHz 归一化后的识别，以及 180 秒边界附近和超过 180 秒的带时间戳路径；不得把 README 的 5 分钟说明当作当前 wrapper 的 300 秒单块行为。[E1][E2][E3]
3. 选择“qwen-asr 4.57.6 custom backend”或“`-hf` + Transformers >=5.13.0 native backend”之一，并把版本、checkpoint revision、dtype、attention backend、batch、`max_new_tokens` 记录到可复现日志；它们不是已证明可互换的同一环境。[E4][E6]
4. vLLM 0.14 不能作为“原生 Windows”假设；官方 Qwen 文档也未给出 Intel/Windows 受支持矩阵。若评估 Transformers 路径，必须单独实测并以可观察的设备证据证明执行，且拒绝静默 CPU 回退；不能从“未声明不支持”推导“已支持”。[E1][E4][E9]
5. 先下载并固定模型/依赖，转写时只传本地路径/数组、禁用 URL 输入；记录是否有任何网络请求，满足离线音频边界。[E2][E3]

## 未解决问题

- Qwen 官方没有给出原生 Windows 11 + Intel GPU 的支持声明、最低驱动或正式 backend 矩阵；本报告不作 B390 可运行性判断。
- 官方没有按 checkpoint、精度、batch、音频长度和“ASR + aligner”组合公布峰值 VRAM/RAM、速度或吞吐门槛。
- 未公布“常见中文 MP3/M4A/AAC/WAV/FLAC”逐格式的端到端认证矩阵；本地路径能否解码依赖运行时 decoder。
- 5 分钟 aligner 文档与 180 秒 integrated-wrapper chunk 的差异没有官方解释；长文件分段后的文本合并、边界词时间与准确度需要原型验收。
- 本次未验证任何运行、安装、下载或推理，也未访问/修改 GitHub issue；结论仅为静态官方证据。

## 主张—一手证据表

| ID | 证据（固定版本） | 支撑的主张 |
|---|---|---|
| E1 | [QwenLM/Qwen3-ASR README @ `7c6daf7`](https://github.com/QwenLM/Qwen3-ASR/blob/7c6daf77a2421100f5fb066495372c00129d39ff/README.md) | 官方模型家族、语言/方言、audio types、入口、FA2、5 分钟声明、Docker/vLLM 指引。 |
| E2 | [qwen3_asr.py @ `7c6daf7`](https://github.com/QwenLM/Qwen3-ASR/blob/7c6daf77a2421100f5fb066495372c00129d39ff/qwen_asr/inference/qwen3_asr.py) | `from_pretrained`/`LLM`/`transcribe`、单 audio payload、batch、时间戳必须 aligner、切片和流式限制。 |
| E3 | [utils.py @ `7c6daf7`](https://github.com/QwenLM/Qwen3-ASR/blob/7c6daf77a2421100f5fb066495372c00129d39ff/qwen_asr/inference/utils.py) | 输入形式、URL/base64/本地解码、mono 16 kHz、20 分钟/180 秒常量、分块。 |
| E4 | [pyproject.toml @ `7c6daf7`](https://github.com/QwenLM/Qwen3-ASR/blob/7c6daf77a2421100f5fb066495372c00129d39ff/pyproject.toml) | qwen-asr 0.0.6、Python、Transformers/vLLM pin 和 CLI。 |
| E5 | [qwen3_forced_aligner.py @ `7c6daf7`](https://github.com/QwenLM/Qwen3-ASR/blob/7c6daf77a2421100f5fb066495372c00129d39ff/qwen_asr/inference/qwen3_forced_aligner.py) | `.align` 输入/批量、structured items、80 ms config conversion、秒级 serialization。 |
| E6 | [Qwen/Qwen3-ASR-1.7B-hf model card @ `bcd2b5b`](https://huggingface.co/Qwen/Qwen3-ASR-1.7B-hf/blob/bcd2b5b7f32b480ab5790554cfa8347f246a14f3/README.md) | 原生 Transformers `>=5.13.0`、模型入口与 ASR 文档能力。 |
| E7 | [Qwen/Qwen3-ForcedAligner-0.6B-hf model card @ `c07281d`](https://huggingface.co/Qwen/Qwen3-ForcedAligner-0.6B-hf/blob/c07281df297b9905d24a508279258cccf987a064/README.md) | 11 种 aligner 语言、文本–音频对齐、word/character、5 分钟。 |
| E8 | [Qwen3-ASR-1.7B-hf config @ `bcd2b5b`](https://huggingface.co/Qwen/Qwen3-ASR-1.7B-hf/blob/bcd2b5b7f32b480ab5790554cfa8347f246a14f3/config.json) | 1.7B-hf 架构字段、bf16、文本 position 上限；未标注音频窗口单位。 |
| E9 | [vLLM 0.14 GPU installation documentation](https://docs.vllm.ai/en/v0.14.0/getting_started/installation/gpu.html) | vLLM 0.14 的 Linux/Windows 原生支持声明。 |
| E10 | [ForcedAligner `-hf` config @ `c07281d`](https://huggingface.co/Qwen/Qwen3-ForcedAligner-0.6B-hf/blob/c07281df297b9905d24a508279258cccf987a064/config.json) | `timestamp_segment_time=80`、timestamp token、bf16 与音频配置字段。 |
| E11 | [HF legacy 1.7B revision-pinned file metadata](https://huggingface.co/api/models/Qwen/Qwen3-ASR-1.7B/revision/7278e1e70fe206f11671096ffdd38061171dd6e5?blobs=true)；其余五项也以版本表的 revision 路径查询 | safetensors 文件大小仅作为磁盘大小事实；对应不可变 revision 已列于版本表。 |
| E12 | [ModelScope: Qwen/Qwen3-ASR-1.7B](https://www.modelscope.cn/models/Qwen/Qwen3-ASR-1.7B)（研究日仅见 `master`，无可用 tag/revision） | ModelScope 列表、模型格式/精度/参数与文件元数据、PAI 链接/集成元数据缺项。 |
| E13 | [ModelScope: Qwen/Qwen3-ASR-0.6B](https://www.modelscope.cn/models/Qwen/Qwen3-ASR-0.6B)（研究日仅见 `master`，无可用 tag/revision） | ModelScope 列表、模型格式/精度/参数与文件元数据、PAI 链接/集成元数据缺项。 |
| E14 | [ModelScope: Qwen/Qwen3-ForcedAligner-0.6B](https://www.modelscope.cn/models/Qwen/Qwen3-ForcedAligner-0.6B)（研究日仅见 `master`，无可用 tag/revision） | ModelScope aligner 列表、BF16/NAR/文件元数据。 |

