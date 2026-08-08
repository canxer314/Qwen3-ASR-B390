# 原生 Windows 上 Intel Arc B390 的可行 Qwen3-ASR 推理后端

- **Wayfinder ticket：**查清原生 Windows 上 B390 的可行推理后端
- **研究日期：**2026-08-08
- **范围：**Windows 11 原生环境（不将 WSL 计入），Qwen3-ASR 文字转写以及 Qwen3-ForcedAligner 时间戳；不进行安装、实际推理或联网下载。
- **标签：**“文档事实”是来源直接明示；“源码推断”是对固定源码控制流的谨慎结论；“本地事实”是本机提供的盘点；“未知”不得被解释为支持或不支持。

## 决策摘要

**可以立项的不是“已认证 B390 方案”，而是两条有明确验证次序的工程候选。**首选是上游 **PyTorch XPU（Windows wheel）**，先用 legacy `qwen-asr` / Transformers 4.57.6 路线做 B390 GPU 闭环；次选是 **OpenVINO Runtime GPU + Optimum Intel 2.1.0**，只对 legacy checkpoint 的 ASR 文字路径作独立 POC。两者都没有把 `Arc B390`、PCI `8086:B080` 或当前驱动列入正式矩阵，故都不能在原型前称为“支持”。时间戳需要再证明 ForcedAligner；ASR 成功并不代表时间戳成功。

设备枚举、设备管理器或 DirectX 显示 GPU 是**必要但远远不充分**的前提。闭环必须显示模型关键算子确实在 B390 执行、没有关键模型算子静默 CPU 回退，并输出文字；若目标包含时间戳，还必须输出对齐器的时间戳或明确记录其尚未跨越的缺口。

## 本机基线与证据边界

| 项目 | 结论 | 标签与边界 |
|---|---|---|
| 操作系统 | Windows 11 build 26200。 | **本地事实**；满足候选路线所述 Windows 11 前提，不是模型执行证据。 |
| 显卡 | Intel Arc B390，PCI ID `8086:B080`。 | **本地事实**。PCI ID 数据库将 B080 记作 “Panther Lake [Arc B390]” [E1]，但该库不是 Intel 一方资料，只能作身份交叉参照。 |
| 驱动 | `32.0.101.8356`，日期 2025-11-20。 | **本地事实**。本研究没有找到 PyTorch XPU 或 OpenVINO 对 B390/B080 的官方最低驱动或驱动—运行时资格矩阵，故兼容性为**未知**。 |
| PyTorch 硬件措辞 | 2.13 XPU 入门页称 Windows 11 的客户端支持含 generic Arc A/B-Series，另把 Panther Lake 与带 Arc graphics 的 Core Ultra Mobile Series 3 单列。 | **文档事实** [E2]。页面不出现 `B390` 或 `B080`；不能把家族/平台措辞推成具体 SKU、PCI ID、驱动、Qwen3-ASR 或 ForcedAligner 的通过认证。更不能由 Arc B-Series/Battlemage 名称外推 Panther Lake 覆盖。 |

这里有应保留而非抹平的张力：PyTorch 文件含“Arc B-Series”的泛称，同时又专门列 Panther Lake 平台；FlashAttention 的 XPU 源码白名单则只有 PVC、BMG G21/G31，未出现 Panther Lake/B080 [E5]。前者给出候选入口，后者明确不能作为 B390 上 FA2 可用的证据。

## 候选排序与结论

| 排名 | 后端 / 入口 | 对 B390 的证据强度 | 对 Qwen3-ASR 的适配性 | 决策 |
|---:|---|---|---|---|
| 1 | 上游 PyTorch XPU Windows wheel；legacy `qwen-asr` 0.0.6 | **候选**：PyTorch 2.5 起将 Intel GPU 支持标为 Prototype，并有 Windows 11 客户端路径；不点名 B390/B080/驱动 [E2][E3]。 | legacy 包固定 Transformers 4.57.6，包含 Qwen 自定义类与 ASR/aligner wrapper [E9][E10]。 | **首先 POC**；ASR 与 aligner 分开验收。 |
| 2 | OpenVINO Runtime GPU + Optimum Intel 2.1.0；legacy checkpoint | **候选**：OpenVINO 2026.3.0 列 Windows 10/11 x64 和 Intel Arc GPU Series，但不点名 B390/B080/Panther Lake [E6]。 | 2.1.0 对 `qwen3_asr` 有明确 `OVModelForSpeechSeq2Seq` 分支及音频/生成处理 [E7][E8]。 | **第二 POC**；仅 ASR 先行，aligner 另列缺口。 |
| 3 | CPU-only PyTorch / OpenVINO | 不回答 GPU 目标。 | 可作为正确性、输入和版本对照。 | 仅诊断基线，不能以其成功关闭 B390 票。 |
| — | IPEX XPU | 项目建议转用上游 PyTorch，且不再发 release branch / 官方 wheel [E4]。 | 没有使 B390 或 Qwen ASR 获得资格。 | **不作为新部署选择**。 |
| — | torch-directml、ORT DirectML/OV EP、vLLM、llama.cpp/SYCL、裸 oneAPI | 见“排除/暂缓”。 | 没有本票所需的端到端模型证据。 | **排除或暂缓**。 |

### 1. PyTorch XPU：首个闭环候选，仍属 Prototype

**文档事实。**PyTorch 官方将 Intel GPU 的 Linux/Windows 支持称为从 2.5 起可用的 Prototype，并提供 Windows XPU wheel 安装入口；适用训练与推理、eager 与 `torch.compile`，精度覆盖 FP32、BF16、FP16 与 AMP。Windows 上 Intel GPU 的 `torch.compile` 从 2.7 开始列为支持项 [E2][E3]。这些事实足以把上游 PyTorch，而非 IPEX，列为第一个实验入口；它们不足以认证本机设备或模型。

**版本边界。**`qwen-asr` 0.0.6 的固定源码（Qwen commit `7c6daf77a2421100f5fb066495372c00129d39ff`）pin `transformers==4.57.6`，且为自带/注册的 custom classes 路线 [E9]；原生 `-hf` checkpoint 要求 `transformers>=5.13.0` [E10]。两条路线不是可随意混装的同一环境。PyTorch 2.11 官方 XPU 入门页以同一 XPU index 安装 `torch`、`torchvision`、`torchaudio`，故 **torch 2.11 / torchvision 0.26 / torchaudio 2.11** 可作为研究导出的 matched-wheel 隔离基线候选 [E14]；它不是本报告的最终版本选择，更不是 B390 合格证明，仍须由 POC manifest 固定实际 wheel hash。

**源码推断（固定 Qwen commit）。**Qwen ASR 不是纯文本 `generate()`：需音频预处理与 encoder、ragged attention、`masked_scatter`、Qwen3 GQA/RoPE 的生成/KV cache。ForcedAligner 在 legacy 路线中包裹 `Qwen3ASRForConditionalGeneration`，从 thinker logits 取得时间戳 token 并由 Python 解码；`Qwen3ASRForTokenClassification` 是 native `-hf` ForcedAligner 的架构术语，不能移植到 legacy 路线 [E12][E22]。因此运行时必须分别证明 ASR 与 aligner。Qwen 仅把 FlashAttention 2 写成可选、且 CUDA 取向的 fp16/bf16 优化建议 [E11]；PyTorch 固定提交中的 XPU FA 路径只列 `intel_gpu_pvc`、`intel_gpu_pvc_vg`、`intel_gpu_bmg_g21`、`intel_gpu_bmg_g31` [E5]。**不得假定 B390 有 FA2**，首个正确性 POC 也不得以 FA2 为依赖。

### 2. OpenVINO：有 Qwen3-ASR 专门代码的第二候选

**文档事实。**OpenVINO Runtime 2026.3.0 的 GPU 系统要求覆盖 Windows 10/11 x64 和 generic Intel Arc GPU Series，GPU driver 需另装；同页没有 B390、B080、Panther Lake 或精确 driver minimum [E6]。因此“OpenVINO 能看见 Intel GPU”不等于“B390 运行此模型已资格化”。

Optimum Intel 2.1.0（PyPI 发布于 2026-08-05）要求 `openvino>=2026.0`、`transformers>=4.51,<5.6` [E7]。其 v2.1.0 源码在 `OVModelForSpeechSeq2Seq` 对 `model_type == "qwen3_asr"` 专门处理：把它作为 encoder-decoder，按窗口 chunk audio encoder，调整 prompt/audio token 对齐，并处理生成时 decoder prompt 和 cache [E8]。这是把 **legacy Qwen checkpoint + qwen-asr/Transformers 4.57.6 生态**列为严肃第二 ASR POC 的充分理由。

**保留的不确定性。**同一源码没有 Qwen3-ASR checkpoint 名称、专用端到端测试或 GPU compile 成功样例；custom registration、导出、processor/tokenizer/prompt、运行时 GPU 编译和质量仍需实测 [E8]。`-hf` 路线的 `transformers>=5.13.0` 与 Optimum Intel 的 `<5.6` 约束不能共存 [E7][E10]，所以不能用该组合评价 native `-hf`。检索到的 Optimum Intel v2.1.0 代码没有 Qwen3 ForcedAligner 的明确 export/registration；“generic token classification 也许能跑”只是**无支持证据的推测**，不得作为第二候选的时间戳能力。OpenVINO GenAI 的文档虽罗列 Qwen 与 speech 类模型，但未列 Qwen3-ASR/ForcedAligner，不是本票候选入口 [E15]。

精度顺序是：先以 **FP32 正确性**固定输出和观测，再做 **FP16 GPU**。INT8 只可在有校准集、逐样本回归与性能/内存证据后考虑；没有 INT4 的主张或验收依据。

### 3. 明确排除或暂缓的路径

| 路径 | 结论 | 原因与证据 |
|---|---|---|
| Intel Extension for PyTorch (IPEX) | 暂停/淘汰为新选择 | 2.8.10+xpu 宣布 active development、季度发布结束；不再建 release branch 或发官方 binary wheel，预计只维持关键修复/安全维护至 2026-03，推荐直接用 PyTorch [E4]。 |
| `torch-directml` | 暂缓 | Microsoft 文档明确最多支持 PyTorch 2.3.1，当前为 PrivateUse1/preview 式入口；无 Qwen3-ASR 或 ForcedAligner 验证 [E16]。DirectML/DX12 能驱动设备不证明 XPU 或 OpenVINO 的模型执行。 |
| ONNX Runtime DirectML / OpenVINO EP | 暂缓 | 两个 EP 均以 ONNX 模型图为前提 [E17][E18]；官方 Qwen checkpoint 是 Transformers/PyTorch 资产，未提供本票可用 ONNX 导出。自定义 export、生成 cache、音频 encoder 与数值回归是另一项未支持工作。 |
| vLLM | 排除（原生 Windows） | 官方安装页要求 Linux；Windows 只能经 WSL，而 WSL 不属于本票范围 [E19]。即使其列 Intel XPU，也不能改写“无 native Windows”限制。 |
| llama.cpp / SYCL | 暂缓 | 未发现官方 Qwen3-ASR/ForcedAligner 的 GGUF、架构与端到端支持证据；不得把 SYCL 后端的一般性当作这两个模型可跑。 |
| 裸 oneAPI/SYCL | 排除为模型后端 | 它是编程/加速栈，不是携带 Qwen3-ASR audio、生成 cache、aligner 模型语义的部署 runtime。 |

## 与模型交叉的最低事实

固定 Qwen commit `7c6daf77…` 的 legacy wrapper 以 `AutoModel`/`AutoProcessor` 后执行 `.generate()`；请求 `return_time_stamps=True` 时必须有 ForcedAligner，否则报错 [E11]。ForcedAligner 的 `.align(audio, text, language)` 是单独模型调用，返回 `text`、`start_time`、`end_time` [E12]。固定模型应以 `repo_id@revision` 记录而不是使用浮动 `main`：legacy 为 `Qwen/Qwen3-ASR-0.6B@5eb144179a02acc5e5ba31e748d22b0cf3e303b0`、`Qwen/Qwen3-ASR-1.7B@7278e1e70fe206f11671096ffdd38061171dd6e5`、`Qwen/Qwen3-ForcedAligner-0.6B@c7cbfc2048c462b0d63a45797104fc9db3ad62b7`；对应 native `-hf` 为 `Qwen/Qwen3-ASR-0.6B-hf@7f1569a48a89f3e3f4dc3a5c9d28bddd903bc76c`、`Qwen/Qwen3-ASR-1.7B-hf@bcd2b5b7f32b480ab5790554cfa8347f246a14f3`、`Qwen/Qwen3-ForcedAligner-0.6B-hf@c07281df297b9905d24a508279258cccf987a064` [E13]。

允许把**文件解码、重采样和必要的文本/时间戳后处理**有边界地放在 CPU，并记录它们；不允许以关键模型算子（audio encoder、attention/decoder、legacy aligner 的 Qwen3ASR conditional-generation / thinker-logits 路径）CPU 回退来宣称 “B390 GPU 推理”。

## 给 issue “验证 Qwen3-ASR 的 B390 GPU 推理闭环” 的阶段矩阵

此表规定验证次序与判定，不提供安装配方；每一行失败均记录版本/日志后再走下一行，不能用较弱证据跳关。

| 阶段 | 首先尝试 | 输入与范围 | 必须得到的证据 | 失败后的有序回退 |
|---|---|---|---|---|
| P0：身份与离线前提 | 记录 Windows build、`8086:B080`、驱动、runtime/wheel 与模型 revision/hash；预取资产后隔离网络。 | 不推理。 | 完整可重现 manifest；无网络期尚未宣称离线成功。 | 缺任一 hash/identity 时停止结论。 |
| P1：XPU 最小模型 | 上游 PyTorch XPU 在 B390 枚举并执行小张量。 | FP32，小算子。 | XPU device name/架构、张量 device 与可复现输出。 | 只说明 runtime 可见；不可升格为模型成功。 |
| P2：首选 ASR | legacy `qwen-asr` 0.0.6 + fixed legacy ASR 0.6B；FP32，禁用/不依赖 FA2。 | 固定短中文本地音频；CPU 仅可做有记录的 decode/pre/post。 | ASR encoder、decoder/generate 关键路径在 XPU；有文字输出；无关键 fallback。 | OpenVINO ASR POC（P4），而非 DirectML/WSL。 |
| P3：首选时间戳 | 同一固定音频/ASR 文本加载 legacy ForcedAligner。 | 先短音频，再边界样本。 | legacy aligner 的 Qwen3ASR conditional-generation / thinker-logits 路径在 XPU，且输出每项 `text/start_time/end_time`。 | 标记“ASR GPU 成功、时间戳未覆盖”；不得把文本当时间戳。 |
| P4：第二 ASR | OV Runtime 2026.3.0 GPU + Optimum Intel 2.1.0，对 legacy Qwen3-ASR。先 FP32。 | 同 P2 的固定音频。 | Qwen3-ASR 导出/加载、GPU compile、`EXECUTION_DEVICES` 与 per-op 执行证据、文字输出。 | CPU baseline 仅作诊断；若失败，结论为第二候选未证实。 |
| P5：OV 性能/精度 | 仅在 P4 正确性通过后 FP16 GPU。 | 相同样本集。 | 与 FP32 的文本/错误回归、性能/内存证据。 | 保持 FP32；INT8 要单独校准和回归，不主张 INT4。 |
| P6：离线验收 | 两个已证明的模型路径各一次。 | 本地模型、wheel、音频与 decoder 资源；无外部 URL。 | 网络封锁/抓包或等价审计显示推理期间无外连，并完成文字（以及若覆盖则时间戳）输出。 | 只能称“资产已预取”，不能称端到端离线认证。 |

## 硬验收证据（任一路径都必须满足）

1. **可复现身份：**包版本、wheel 文件 hash、Python、Qwen commit/revision、模型文件 hash、dtype、attention 后端、输入音频 hash；Windows build、PCI ID、驱动和 `FULL_DEVICE_NAME`/XPU device identity 一并保存。
2. **PyTorch XPU：**模型参数/关键输入的 device 记录；不开启关键 fallback 的结果；再以 `PYTORCH_DEBUG_XPU_FALLBACK=1` 进行 fallback 诊断并保存 stderr，记录不支持算子与 CPU 回退；提供同时含 CPU 与 XPU activity 的 `torch.profiler` trace，能把 audio encoder、生成/attention、aligner（若验）定位到实际执行。`torch.xpu.is_available()`、设备管理器或 DirectX 枚举输出都不够。
3. **OpenVINO：**保存 `Core.available_devices`、`FULL_DEVICE_NAME`、compiled model 的 `EXECUTION_DEVICES`；开启 `ov::enable_profiling`（属性键为 `PERF_COUNT`），并对实际 `InferRequest` 调用 `get_profiling_info()` 取得逐层性能资料 [E20]。若 execution device 为 CPU、AUTO/HETERO 混合却无逐算子归因，不能宣称全模型 GPU。
4. **资源交叉验证：**运行中 GPU 专用内存/engine/利用率的系统遥测与 runtime 证据时间对齐；系统计数器只能佐证，不能替代 XPU/OV per-op 证据。
5. **功能输出：**固定中文样本产生可检查的 ASR 文本；若宣称 timestamps，必须保留 aligner 项目的 `text/start_time/end_time`。文本正确不补偿设备执行证据，设备执行也不补偿功能输出。
6. **离线：**预取 wheel、模型、tokenizer/processor 和音频 decoder 资源后，受控无网络重跑的审计证据。所有路径目前只可称为“预取后待工程验证的离线候选”；没有官方端到端离线认证可援引。

## 决策结论与未决项

为缩短决策路径，应先投资 P2/P3 的**上游 PyTorch XPU legacy**闭环；它是唯一同时保留 Qwen 官方 legacy wrapper/aligner 语义与 Windows XPU 入口的首选实验。若 P2 在关键算子或 B390 驱动处失败，再做 P4 的 **OpenVINO/Optimum Intel legacy ASR**，而不是把 generic DirectML、设备枚举或 CPU 结果当替代证据。P4 成功也只关闭 ASR 文字路径，ForcedAligner 仍需单独资格化。

当前不能作出的结论包括：B390/B080 对任一后端的官方支持、最低合格驱动、FA2 可用、峰值显存/吞吐、INT8/INT4、OV aligner export、所有格式解码，以及端到端离线认证。只有上述硬证据齐全后，才可以把“工程候选”升级为该机器上的可用后端。

## 一手证据表

| ID | 固定/直接主来源 | 用途 |
|---|---|---|
| E1 | [PCI ID Repository: 8086:B080](https://admin.pci-ids.ucw.cz/read/PC/8086/b080) | **非 Intel 一方**的 B080 → Panther Lake [Arc B390] 交叉参照；不作支持矩阵。 |
| E2 | [PyTorch 2.13 Getting Started on Intel GPU](https://docs.pytorch.org/docs/2.13/notes/get_start_xpu.html) | Prototype、Windows/client 平台、wheel、训练/推理、dtype、Windows `torch.compile` 版本。 |
| E3 | [PyTorch 2.13 XPU API](https://docs.pytorch.org/docs/2.13/xpu.html) | XPU device/API 边界；不含 B390/driver 型号的事实。 |
| E4 | [Intel Extension for PyTorch XPU 2.8.10+xpu](https://intel.github.io/intel-extension-for-pytorch/xpu/latest/) | 停止 active development/release/wheel 与迁移建议。 |
| E5 | [PyTorch XPU SDP/FlashAttention eligibility @ `dd2c039`](https://github.com/pytorch/pytorch/blob/dd2c0399850bb10c148c59dbc3fb00453cd8d7e9/aten/src/ATen/native/transformers/xpu/sdp_utils.cpp) | PVC/BMG G21/G31 allowlist；无 Panther Lake/B080。 |
| E6 | [OpenVINO 2026.3.0 System Requirements](https://raw.githubusercontent.com/openvinotoolkit/openvino/2026.3.0/docs/articles_en/about-openvino/release-notes-openvino/system-requirements.rst) | Windows x64、generic Arc GPU、driver 外置，且无 B390 矩阵。 |
| E7 | [PyPI optimum-intel 2.1.0 JSON](https://pypi.org/pypi/optimum-intel/2.1.0/json) | 2026-08-05 发布和 `transformers>=4.51,<5.6`、OpenVINO 等依赖。 |
| E8 | [Optimum Intel v2.1.0 `modeling_seq2seq.py`](https://raw.githubusercontent.com/huggingface/optimum-intel/v2.1.0/optimum/intel/openvino/modeling_seq2seq.py)；[`modeling_base.py`](https://raw.githubusercontent.com/huggingface/optimum-intel/v2.1.0/optimum/intel/openvino/modeling_base.py) | `qwen3_asr` 分支、encoder chunk、prompt/audio 对齐、cache；未见专测/aligner 注册。 |
| E9 | [Qwen3-ASR `pyproject.toml` @ `7c6daf77`](https://github.com/QwenLM/Qwen3-ASR/blob/7c6daf77a2421100f5fb066495372c00129d39ff/pyproject.toml) | `qwen-asr` 0.0.6 与 Transformers 4.57.6 pin。 |
| E10 | [Qwen3-ASR 1.7B-hf card @ `bcd2b5b`](https://huggingface.co/Qwen/Qwen3-ASR-1.7B-hf/blob/bcd2b5b7f32b480ab5790554cfa8347f246a14f3/README.md) | native `-hf` Transformers >=5.13.0。 |
| E11 | [Qwen ASR wrapper @ `7c6daf77`](https://github.com/QwenLM/Qwen3-ASR/blob/7c6daf77a2421100f5fb066495372c00129d39ff/qwen_asr/inference/qwen3_asr.py)；[README](https://github.com/QwenLM/Qwen3-ASR/blob/7c6daf77a2421100f5fb066495372c00129d39ff/README.md) | ASR/aligner 分离、生成、FA2 可选/CUDA 指向说明。 |
| E12 | [Qwen ForcedAligner wrapper @ `7c6daf77`](https://github.com/QwenLM/Qwen3-ASR/blob/7c6daf77a2421100f5fb066495372c00129d39ff/qwen_asr/inference/qwen3_forced_aligner.py) | `align`、token classification 输出及 Python 时间戳解码。 |
| E13 | HF revision APIs：[legacy ASR 0.6B](https://huggingface.co/api/models/Qwen/Qwen3-ASR-0.6B/revision/5eb144179a02acc5e5ba31e748d22b0cf3e303b0?blobs=true)、[legacy ASR 1.7B](https://huggingface.co/api/models/Qwen/Qwen3-ASR-1.7B/revision/7278e1e70fe206f11671096ffdd38061171dd6e5?blobs=true)、[legacy ForcedAligner](https://huggingface.co/api/models/Qwen/Qwen3-ForcedAligner-0.6B/revision/c7cbfc2048c462b0d63a45797104fc9db3ad62b7?blobs=true)、[native ASR 0.6B-hf](https://huggingface.co/api/models/Qwen/Qwen3-ASR-0.6B-hf/revision/7f1569a48a89f3e3f4dc3a5c9d28bddd903bc76c?blobs=true)、[native ASR 1.7B-hf](https://huggingface.co/api/models/Qwen/Qwen3-ASR-1.7B-hf/revision/bcd2b5b7f32b480ab5790554cfa8347f246a14f3?blobs=true)、[native ForcedAligner-hf](https://huggingface.co/api/models/Qwen/Qwen3-ForcedAligner-0.6B-hf/revision/c07281df297b9905d24a508279258cccf987a064?blobs=true) | 六个固定 checkpoint 的 `repo_id@revision` 与文件快照。 |
| E14 | [PyTorch 2.11 Getting Started on Intel GPU](https://docs.pytorch.org/docs/2.11/notes/get_start_xpu.html) | 同一 XPU index 的 torch/vision/audio 安装基线；仅作研究候选，最终版本仍须由 POC manifest 固定。 |
| E15 | [OpenVINO GenAI documentation](https://docs.openvino.ai/2026/openvino-workflow-generative/inference-with-genai.html) | GenAI 的模型类别/示例边界；未列 Qwen3-ASR/ForcedAligner。 |
| E16 | [Microsoft: PyTorch with DirectML](https://learn.microsoft.com/en-us/windows/ai/directml/pytorch-windows) | PyTorch 2.3.1 上限与 PrivateUse1 入口。 |
| E17 | [ONNX Runtime DirectML EP](https://onnxruntime.ai/docs/execution-providers/DirectML-ExecutionProvider.html) | DirectML EP 的 ONNX Runtime/ONNX 图前提。 |
| E18 | [ONNX Runtime OpenVINO EP](https://onnxruntime.ai/docs/execution-providers/OpenVINO-ExecutionProvider.html) | OpenVINO EP 的 ONNX Runtime/ONNX 图前提。 |
| E19 | [vLLM GPU installation](https://docs.vllm.ai/en/latest/getting_started/installation/gpu/) | Linux 要求、Windows 经 WSL 与 Intel XPU 条目。 |
| E20 | [OpenVINO 2026.3.0 profiling property](https://raw.githubusercontent.com/openvinotoolkit/openvino/2026.3.0/src/inference/include/openvino/runtime/properties.hpp)；[InferRequest profiling API](https://raw.githubusercontent.com/openvinotoolkit/openvino/2026.3.0/src/inference/include/openvino/runtime/infer_request.hpp) | `ov::enable_profiling` / `PERF_COUNT` 与逐层 `get_profiling_info()` 观测路径。 |
| E21 | [Qwen3-ASR model implementation @ `7c6daf77`](https://github.com/QwenLM/Qwen3-ASR/blob/7c6daf77a2421100f5fb066495372c00129d39ff/qwen_asr/core/transformers_backend/modeling_qwen3_asr.py) | 固定源码中 audio encoder、attention、`masked_scatter`、GQA/RoPE 与 generation/cache 的实现依据。 |
| E22 | [Native ForcedAligner config @ `c07281d`](https://huggingface.co/Qwen/Qwen3-ForcedAligner-0.6B-hf/blob/c07281df297b9905d24a508279258cccf987a064/config.json)；[native model card](https://huggingface.co/Qwen/Qwen3-ForcedAligner-0.6B-hf/blob/c07281df297b9905d24a508279258cccf987a064/README.md) | native `Qwen3ASRForTokenClassification` 与 legacy aligner 路径的架构边界。 |
