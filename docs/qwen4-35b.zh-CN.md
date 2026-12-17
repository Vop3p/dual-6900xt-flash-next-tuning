# 双 RX 6900 XT 上用 Strata 跑 Qwen4-35B-A3B

[English](qwen4-35b.md) · [← README](../README.zh-CN.md)

**结论（2026-12-04）：** Unsloth 的 Qwen4-35B-A3B UD-IQ4_XS，跑在 Strata 上（我们的生产树加上游 PR #7774 的 Qwen4 支持）：读 prompt 4K / 32K / 128K 分别为 **2,400 / 4,222 / 4,772 tok/s**，解码 **149 / 136 / 128 tok/s**。同一批请求，llama.cpp 读 2,410 / 2,088 / 1,163，解码 91 / 78 / 47。重放 3 条 49K–107K token 的真实 agent 请求，总耗时快 2.3–3.6 倍。128K 没有停转；12 题门 11/12，没过的两题答案都对，只是被包进了 JSON 代码块。这个构建已经替换 llama.cpp，成为本机的 Qwen4 槽。

| 负载（同一批请求，parallel 1） | Strata 读 / 解码 | llama.cpp 读 / 解码 | Strata 快多少 |
|---|---|---|---|
| 4K 合成 | 2,384–2,413 / 148–150 | 2,400–2,416 / 89–93 | 读 1.0×，解码 1.65× |
| 32K 合成 | 4,220–4,224 / 131–141 | 2,086–2,091 / 76–79 | 2.0× / 1.75× |
| 128K 合成 | 4,764–4,779 / 125–131 | 1,162–1,164 / 46–49 | 4.1× / 2.7× |
| 真实请求 107K token、24 个工具 | 总耗时 24.6 s | 89.7 s | 3.6× |
| 真实请求 67K token、21 个工具 | 17.1 s | 46.7 s | 2.7× |
| 真实请求 49K token、生成 16,384 | 108.4 s | 250.2 s | 2.3× |

这里的 llama.cpp 是支持 Qwen4 的 59b716523 版：`-sm layer`、q8_0 KV、MTP 草稿 2 个 token，n-gram 表从磁盘懒加载。数据见 [`data/qwen4-35b-vs-llamacpp-e1009.csv`](../data/qwen4-35b-vs-llamacpp-e1009.csv)，逐步提速见 [`data/qwen4-35b-steps.csv`](../data/qwen4-35b-steps.csv)。

## 更新（2026-12-17）：草稿层的 prompt K/V，两张卡各自批量算

**结论：** 打开 `STRATA_SPLIT_MTP_BATCH=2` 和 `STRATA_DP_MTP_PEER=1` 后，32K 读**快 8.0%**（4,604 → 4,972 tok/s），生成前的 16K、32K 读快 6.3%，128K 快 0.8%。主模型的 logits 逐字节不变；变的只是草稿层缓存的算法，草稿接受率同档（82.7–83.2% 对 83.2–83.3%）。

| 读（tok/s，parallel 1，各 4 次） | 之前 | `SPLIT_MTP_BATCH=2` | + `DP_MTP_PEER=1` |
|---|--:|--:|--:|
| 32K | 4,604 | 4,684（+1.7%） | **4,972（+8.0%）** |
| 128K | 5,276 | 5,307（+0.6%） | 5,319（+0.8%） |
| 16K，随后生成 400 token | 4,401 | 4,541（+3.2%） | **4,679（+6.3%）** |
| 32K，随后生成 400 token | 4,775 | 4,937（+3.4%） | **5,075（+6.3%）** |
| 16K，生产配置（两路），68 次中位数 | 4,143 | 未配对 | **4,361（+5.3%）** |

**慢在哪。** 双卡交替读时两张卡各读一半的块。草稿层只在其中一张卡上，而它需要每一行 prompt 的 K/V。另一张卡读的那些块，这份活原先放在草稿层那张卡上做（16K 行的块约 0.5 秒），正好和那张卡自己读块的时间重叠，而那张卡是整个读的关键路径。只开上游的批量 K/V（"E-9"）帮助不大（32K +1.7%），因为它只覆盖草稿层自己那张卡。

**改了什么。** 没有草稿层的那张卡现在自己给自己读的块算 K/V：用同一套批量乘法、自己空闲的工作区，权重是草稿层十个张量的副本（18.7 MiB）。算出的行每批 4,096 行送到草稿层那张卡（那边 16 MiB 暂存），在草稿层的流上写入。它每块之后的主机时间从约 540 ms 降到 70 ms；32K 时草稿层那张卡的读从 6.4–6.5 秒降到 6.0–6.1 秒。这个想法是机器主人提的："两张卡都开一个草稿区"。

**限制。** 两路配置下每个槽只有一对干净的配对（另一对被我的脚本错误毁了）。旁边有槽在生成时的读不变（3,813 对 3,812）：改动只管整段读。自由生成的文本可能不同，因为草稿不同。

**同一版按基准口径（12-17，E1130）：** `benchmark.py`（合成 prompt，生成 256 token，parallel 1），两次冷启动 × 每档两次，取中位数：读 prompt 4K / 16K / 32K / 128K 为 2,582 / 4,358 / 4,881 / 5,272 tok/s，解码 170 / 166 / 155 / 142 tok/s（范围 169–171 / 151–170 / 149–158 / 138–146），草稿接受率 74–75%。这是现状测量，不是 A/B；同口径 12-04 的数（UD-IQ4_XS：读 2,398 / 4,222 / 4,772，解码 149 / 136 / 128）和现在差着量化、草稿头和二进制。上面那张表读的是纯文档，所以 32K、128K 略高。

**同一版里的另一项（12-16 晚）：** 主槽换成 Q4_K_S 量化（GSQ-RCO），让读 prompt 的每个专家层都走 int8 内核，加 `STRATA_MTP_PREFILL_WIDE=128` 和 `STRATA_SPLIT_RING_DP=192`：读 4K / 16K / 32K / 128K 为 2,782 / 4,402 / 4,657 / 5,258，之前约 2,560 / 3,880 / 4,050 / 4,760。准确度同档，不是更准：4,051 个位置的平均 NLL 4.285 对 4.235–4.267（噪声地板 0.06），16K 检索 30 题 0 错；12 题门从 10 变 8，没过的是值对但包在代码块里。

**本节的源码：** 分支 [`Vop3p/Strata:prod/q4dec-dppeer`](https://github.com/Vop3p/Strata/tree/prod/q4dec-dppeer) = `prod/q4dec-pleq8` + [`patches/strata/0011-q4dec-dppeer-qwen4-2x6900xt.patch`](../patches/strata/0011-q4dec-dppeer-qwen4-2x6900xt.patch)。前四行的每条请求：[`data/qwen4-35b-dp-draft-kv-e1124.csv`](../data/qwen4-35b-dp-draft-kv-e1124.csv)。这些测量期间有一张卡的电源管理控制器（SMU）从前一天起就挂死了；重启后稳态读速与之前相差不到 1%。

## 更新（2026-12-16）：对上游自己的 RDNA2 路径，以及一个正确性修复

**结论：** 同一窗口、同一批请求，调优树读 4K / 8K / 16K / 32K 比上游 main 开 `STRATA_RDNA23=1` **快 4% / 14% / 45% / 33%**，解码快 6–22%。准确度同档，不是更准：30 题 16K 检索两边都是 0 错。16K 的差距一半来自双卡交替读，另一半不开它也在。

| 读 prompt（中位数，tok/s） | 调优树 | 调优树，只用层流水 | 上游 + `STRATA_RDNA23=1` | 上游默认 |
|---|--:|--:|--:|--:|
| 4K | 2,544 | 2,547 | 2,440 | 1,199 |
| 8K | 3,048 | 3,059 | 2,684 | 1,540 |
| 16K | **3,920** | 3,271 | 2,708 | 1,771 |
| 32K | **4,091** | 3,773 | 3,073 | 2,052 |
| 解码，3 条 | 209 / 157 / 202 | 209 / 157 / 202 | 197 / 128 / 172 | 186 / 127 / 165 |
| 16K 检索，30 题答错 | 0 | 未测 | 0 | 未测 |
| 12 题门 | 10 | 未测 | 11 | 10 |

UD-IQ4_XS，双卡，parallel 1，上游 main `51c71e19b`（RDNA23 的显卡判断里加了 RX 6900 XT）。12 题门差的那一题，答案的值是对的，只是包在 JSON 代码块里。每条请求：[`data/qwen4-35b-vs-upstream-e1098.csv`](../data/qwen4-35b-vs-upstream-e1098.csv)。

**修复。** 双卡交替读有一个 bug，本仓库和它的来源上游 PR [#5002](https://github.com/Niko1221/Strata/pull/5002) 都有：请求只要复用了上一条的任何前缀，层的主人显存里的常驻块就还留着上一条请求的 K/V，而这些块刚由另一张卡读过。本机 30 题 16K 检索有 12–15 题答错。`STRATA_DP_KV_RESET=2` 在每次读完后只清这些块：30 题 0 错，读速不变。用交替读的话，请用下面的分支并打开它。

**本节的源码：** 分支 [`Vop3p/Strata:prod/q4dec-pleq8`](https://github.com/Vop3p/Strata/tree/prod/q4dec-pleq8) = `prod/q4dec` + [`patches/strata/0010-q4dec-pleq8-qwen4-2x6900xt.patch`](../patches/strata/0010-q4dec-pleq8-qwen4-2x6900xt.patch)。本页其余数字是 12-04 在 `prod/q4dec` 上测的，没有重测。

## 需要什么

- 两张 16 GB 的 RDNA2 卡。实测配置：2× RX 6900 XT（gfx1030，各 PCIe 4.0 x8），Ryzen 5 5600X，128 GB 内存，ROCm 10.0。专家约 16 GB，两张卡可以让全部专家常驻显存。
- Unsloth 的三个文件：`Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf`（模型和 MTP 层）、`-00002-of-00002.gguf`（11.5 GB 的 n-gram/PLE 表，从内存读）、MTP 附带文件 `mtp-Qwen4-35B-A3B-Q8_0.gguf`。
- Strata 源码：分支 [`Vop3p/Strata:prod/q4dec`](https://github.com/Vop3p/Strata/tree/prod/q4dec)，即 `prod/0217dec` 加 [`patches/strata/0009-q4dec-qwen4-2x6900xt.patch`](../patches/strata/0009-q4dec-qwen4-2x6900xt.patch)。

## 步骤

1. **编译**，几何选 Qwen4 的 `q4_lite`，其余选项和本机生产构建一样：
   ```
   cmake -S engine -B build-q4lite -DCMAKE_BUILD_TYPE=Release -DCMAKE_HIP_ARCHITECTURES=gfx1030 -DSTRATA_ENABLE_HIP=ON \
     -DSTRATA_GEOMETRY=q4_lite -DSTRATA_NATIVE_EXPERTS=ON -DSTRATA_AMD_COMMUNITY_TUNING=ON
   cmake --build build-q4lite -j --target strata
   ```
2. **生成主干 GGUF**（40 个主层，用 PR #7774 的工具）：`python terminal/tools/qwen4_split_gguf.py --gguf ...-00001-of-00002.gguf --out qwen4-35b-a3b-iq4xs-trunk40.gguf`。它用于 `--native` 和 `--native-dense-gguf`；`--ple-gguf` 用原来的第 2 片。
3. **打 pack**：对主干 GGUF 跑 `python terminal/tools/iq_pack.py`，和其他原生专家 pack 一样。
4. **MTP 运行时**：`python terminal/tools/mtp_qwen4_rt.py --gguf mtp-Qwen4-35B-A3B-Q8_0.gguf --out mtp/qwen4-35b-rt`，然后把 Strata Flash-Next MTP 运行时里的 `draft_vocab.bin` 复制进去。两个模型的词表完全相同（248,320 个 id 全部一致），复制后解码快 12%（4K 从 126 到 141）。
5. **专家 profile**：层切分模式即使全部专家常驻，也要求 `--expert-profile`。用 [`tools/uniform_expert_profile.py`](../tools/uniform_expert_profile.py) `--layers 40 --experts 256` 生成一个均匀的即可。
6. **聊天模板**：只有像本树这样基于 0.2.17 的服务端需要改。它的 jinja 不认识 `{% generation %}` / `{% endgeneration %}`，这是 Hugging Face 用来做助手掩码的标签，本身不输出任何内容。把 pack 里 `tokenizer/chat_template.jinja` 的这两个标签删掉，渲染结果完全不变，我们用 4 段对话验证过。
7. **运行**：用 [`patches/strata/configs/qwen4-35b.json`](../patches/strata/configs/qwen4-35b.json)（路径已替换为 `<…>`）。内容是本机生产的 67 个开关，加上 `STRATA_HC_PERSIST=1` 和 `STRATA_I8_Q4K_DOWN=1`；参数为 `--spec 3 --spec-min-p 0.6 --pipeline-windows 2 --lookup-max-t 8 --prefill-pipe 1600`、`--kv int8 --kv-resident 32768`，层切分 20/20，parallel 1。默认采样用 Qwen 官方推荐值（temperature 1.0、top-p 0.95、top-k 20）。

## 哪些改动起了作用

| 步骤 | 读 4K / 32K | 解码 4K / 32K |
|---|---|---|
| PR #7774，只用上游开关 | 1,289 / 2,341 | 73 / 71 |
| + Flash-Next 生产的调度和内核开关 | 1,339 / 2,453 | 84 / 84 |
| + MTP 草稿器、`--spec 3`、两个流水线窗口 | 1,288 / 2,289 | 121 / 113 |
| + `draft_vocab.bin`（以及修好的 `STRATA_HC_PERSIST=1`） | 1,290 / 2,290 | 141 / 132 |
| 移植到生产树 + 双卡 DP 读 prompt | 1,289 / 3,232 | 141 / 132 |
| + 稠密层 W8A8 int8、其余本地开关 | 1,387 / 3,720 | 149 / 143 |
| + Q4_K down 走 int8 专家内核 | **2,405 / 4,206** | 149 / 137 |

- **4K 读 prompt 的瓶颈是 Q4_K down 层。** UD-IQ4_XS 每个专家层都是 IQ4_XS gate/up 配 **Q4_K down**。Strata 的 int8 专家内核只接受 Q4_K 作 gate/up，于是整层专家退回"反量化 + 每个专家一次 FP16 GEMM"。在 4K 下，这占每张卡读 prompt 时间的 64%，算力只用到约 0.28 TFLOPS。把 Q4_K 加进 down 格式只要几行，因为解码逻辑本来就有。上游 [#7617](https://github.com/Niko1221/Strata/pull/7617) 做了同样的改动，我们这边是 opt-in 开关 `STRATA_I8_Q4K_DOWN=1`。效果：单层专家快 4.7–6.2 倍，读 4K/8K 快 70%。
- **双卡 DP 读 prompt**（两张卡交替读块）在这里 32K 快 41%，Flash-Next 上只有 14~17%。它要 prompt 达到约 8,450 token 才会启用，因为最后一块至少要 4,224 token 留给草稿器。把 `STRATA_DP_MIN` 设得更低不会有任何变化。
- **草稿器要放在最后一张卡上。** `STRATA_MTP_STAGE0=1`（草稿器放第一张卡）慢 11%。没有草稿器时，`--pipeline-windows 2` 会自动关闭。
- **张量并行解码**：这个模型每 token 只激活 3B 参数，卡间是 PCIe 4.0 x8，纸面估算最多 +3%，所以没有做。

## int8 专家路径的精度

int8 专家内核会把激活量化成 q8_1。这和 llama.cpp 的 MMQ、Flash-Next 生产的专家读 prompt 路径、Strata 自己的解码都是同一精度档。单层专家对 FP32 的相对误差从 6.7e-4（FP16 路径）升到 1.5e-2。所以我们用 8 段 teacher-forced 对话（共 4,042 个打分位置）测了整模型：

| 臂 | 原文下一个 token 的平均 NLL |
|---|---|
| FP16 专家、int8 稠密（A） | 4.3376 |
| FP16 专家、FP16 稠密（D，最精确） | 4.3199 |
| int8 专家、int8 稠密（K，生产） | 4.3053 |

同一臂跑两遍，logits 逐字节相同。三臂只差 ±0.03，而且高低顺序和精度对不上。两种改动带来的臂间 KL 都约为 0.2，**包括**更精确的那一种（A → D）：约 1% 的位置会在几乎并列的 token 之间翻转。所以在这个模型上，KL 均值反映的是敏感度，不是质量。

## 写死了 Flash-Next 形状的本地开关

本机自己写的开关里，有三处写死了 Flash-Next 的形状，在 Qwen4 上出了问题。三处都已在 `prod/q4dec` 和上游修好；在 Flash-Next 上逐字节不变（逐个文件对比了改前改后的 gfx1030 `.text`）：

- `STRATA_HC_PERSIST`：up 投影写死了 hc_lr 320，q4_lite（256）上报 `HSA_STATUS_ERROR_MEMORY_FAULT`。上游 draft [#7854](https://github.com/Niko1221/Strata/pull/7854)；int8 副本的修复在 [#5475](https://github.com/Niko1221/Strata/pull/5475)。
- `STRATA_PROMPT_ATTN_RDNA2`：每格权重写死了每个 KV 头对应 12 个头，G = 8 时编译失败。修复在 [#3381](https://github.com/Niko1221/Strata/pull/3381)。

`prod/q4dec` 编出的 Flash-Next 版本，logits 和 `prod/0217dec` 逐字节相同（固定槽 KL 协议，4,067 个位置）。

## 我在这个题目上犯的错

- **我报过"每次请求约 1.6 秒固定开销"。** 这个数来自 4K 和 32K 两点拟合，但 32K 走了 DP、4K 没走。实际上 48 token 的 prompt 只要 106 ms，真正的原因是 Q4_K down 层。拟合只能用走同一条路径的点。
- **写 Q4_K down 之前没有先搜上游。** #7617 里已经有一模一样的代码。
- **没读开关的生效条件就跑了实验**：`STRATA_DP_MIN=4096` 按设计本来就不会生效。精度测量时又从协议里漏掉了 `--short-read 640`，只打分了 64 个位置，而不是 4,042 个。
- **把约 0.2 的 KL 当成"疑似内核 bug"。** 结果更精确的对照臂 KL 也一样大。先有对照臂，再下结论。
- **把 int8 路径当成单纯的提速提了出来**，没有说明它会改变精度。用户要求先做上面的 NLL 测量，看过数据才同意。
- **一开始建议请 #7774 的作者修 `STRATA_HC_PERSIST`。** 那是我们自己的开关，应该我们自己修（#7854）。
- **把自己的错算到上游头上（12-17）。** 打开批量草稿 K/V 后两路崩溃，我在一个 draft PR 里写"上游这条路径和交替读并用不安全"。实际是我自己的本地改动在另一条读路径的线程上调用了草稿层的块回调。主干跑下来 0 崩溃。PR 正文已更正。
- **在一个正在写坏内存的版本上报了"+5~7%"**，后来只能撤回。出错时测到的数不是数。
- **没先看块有多大就去做"旁边有槽在生成时的读"那个变体。** 那些块只有 256–512 行，批量没有收益；45 分钟 GPU 换来一个日志里早就写着的结论。
- **一张卡的 SMU 挂了一天我才去看内核日志。** 这期间它的温度读不出、风扇不受控。每次开工先看 `journalctl -k` 和两张卡的传感器。

## Changelog

- 2026-12-04：第一版。依据 E999–E1010：llama.cpp 槽、PR #7774 在 gfx1030 上的表现、开关移植、Q4_K down、精度验证、与 llama.cpp 的对比、上游修复。
- 2026-12-17：加 12-16 晚和 12-17 两版的更新一节（E1110–E1128）：Q4_K_S 全 int8 读 prompt 专家、草稿层 prompt K/V 两张卡各自批量算；补丁 0011；新增四条我犯的错。
