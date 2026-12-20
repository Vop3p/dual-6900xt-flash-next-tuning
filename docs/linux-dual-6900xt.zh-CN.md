# Linux 双 RX 6900 XT：Strata 上的 Qwen3.8-Flash-Next

[← README](../README.zh-CN.md) · [English](linux-dual-6900xt.md) · [完整历史](linux-history.zh-CN.md)

在一台家用机上跑 **Qwen3.8-Flash-Next（GSQ-RCO IQ3_S）**：2× AMD RX 6900 XT（gfx1030，16 GB，各 PCIe 4.0 x8）、Ryzen 5 5600X、128 GB DDR4-3200、Ubuntu 26.04、ROCm 10.0，引擎 [Strata](https://github.com/Niko1221/Strata)。本页是简版：现在跑的是什么、多快、怎么复现、哪些步骤起了作用。每个实验的细节在[完整历史](linux-history.zh-CN.md)里。实验编号（E…）指作者的实验日志（未公开）。除非标明是估算，所有数字都在这台机器上实测。

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="speed-chart-dark.png">
  <img alt="每一版生产的读 prompt 与解码速度" src="speed-chart-light.png" width="100%">
</picture>

## 更新（2026-12-20）：Qwen4 那棵树按 Flash-Next 编译

**结果：** 读 prompt 4K / 16K / 32K **1,354 / 2,929 / 3,184 tok/s**，对同一天同口径测的 12-02 版（1,275 / 2,560 / 2,868）**+6% / +14% / +11%**。解码不变（88 / 94 / 93 对 89 / 94 / 90）。8 段对话 4,067 个位置的平均 NLL 低 0.22；16K 检索 30/30；0 停转。

最近两周读 prompt 的改动都是在 Qwen4-35B-A3B 上做的（见 [docs/qwen4-35b.zh-CN.md](qwen4-35b.zh-CN.md)），按它的形状写。把单遍激活量化（QV3）推广到任意 K 之后，整棵树就能按 Flash-Next 编译（`-DSTRATA_GEOMETRY=flash_next -DSTRATA_I8_FOLD=ON`）。按开关拆开：

| 步骤 | 效果 |
|---|---|
| 双卡读旧 K/V 修复（`STRATA_DP_KV_RESET=2`） | 这里逐字节不变 |
| 借用组（`CONC_READ_CHUNK`、`DP_LOAN_STEP`、`LOAN_FIT`、`FP16_LAZY`、`EMB_REUSE_ACCOUNT`） | 读更快，逐字节不变 |
| int8 组（`HC_QF`、`DENSE_I8_SPLITK`、`DENSE_I8_QV3`） | 读更快；NLL +0.16，不显著 |
| 读 prompt 注意力模式 1 → 8（`STRATA_PROMPT_ATTN_RDNA2=8`） | 读更快；**NLL −0.36，8 段全部变好（t −4.4）** |
| 草稿层宽组（`STRATA_MTP_PREFILL_WIDE=128`） | +3.5~4.1%，主输出逐字节不变 |

模式 8 带来的 NLL 改善出乎意料：合成单测里模式 1 对 FP64 的误差反而更小（2.2e-6 对 5.4e-6），真实文本上却是模式 8 每段都更好，原因还没查。模式 10（q 低位作为一个 int8 数字走 `v_dot4`，单核 −18%，整段读 +1.1~1.9%）编进去了但没开：它对模式 8 的 NLL（+0.17，t 0.75）落在这套协议在 Flash-Next 上的分辨率（±0.2~0.4）以内。

**配置：** 分支 [`Vop3p/Strata:prod/a2fn`](https://github.com/Vop3p/Strata/tree/prod/a2fn)，补丁 [`0015`](../patches/strata/README.md)；json = 12-02 生产 json 加上表里的开关。口径：bench/benchmark.py 合成 prompt，生产 256k json（开看图），两次冷启动 × 每档两次取中位（E1249；数据 [`data/flash-next-a2fn-e1249.csv`](../data/flash-next-a2fn-e1249.csv)）。128K 和改写类这次没测。

## 现在（2026-12-02）

| | |
|---|---|
| 引擎 | `strata-0217dec-10260374`（12-02 起）：Strata 上游 **0.2.17** + 我们的补丁（[`patches/strata/`](../patches/strata/README.md)：0005 = 0001–0004 移植到 0.2.17（按需 DP 读、11-06 内核批、槽懒借 / hc 只存 int8 / 显存校准 / 弹性看图、解码融合）加两个 int8 专家开关，0006 稠密读 prompt W8A8 int8，0007 双卡 DP 读直接共享本卡的 RoPE 表、不再每次在主机上重建，0008 解码：mode 9 专家核与 GDN 前置步融合，都逐位不变）；不再用 llama.cpp ggml（上游 0.2.16 起去掉 MMQ）；分支 `Vop3p/Strata:prod/0217dec` |
| 模型 | GSQ-RCO IQ3_S，上下文 262,144，KV int8 |
| 两张卡 | 分层 27 / 21，稠密权重裁剪；**9,216 token 及以上**的 prompt 两张卡一起读（按需 DP）；看图编码器只在读图时借显存，并且只用一个硬件队列 |
| 解码 | `--spec 3 --spec-min-p 0.6 --pipeline-windows 2 --lookup-max-t 8` + `STRATA_PIPELINE_LOOKUP_RUN=1`，两个槽（`--parallel 2 --batch-mtp`），贪心采样 |
| 检查 | Strata 标准门 12/12、0 停转（本版 E995b；E958、E970；之前 E772）；连续 27 张图 0 停转、OCR 不变（E796） |

**读 prompt 速度（tok/s）**

| 长度 | tok/s | 来源 |
|---|---|---|
| 4K | 1,332 | `bench/benchmark.py`，parallel 1，生产 256k json，每档两次 × 两次冷启动（E970） |
| 16K | 2,631 | 同上（E970） |
| 32K | 2,928 | 同上（E970） |
| 128K | 3,294 | 同上（E970） |
| 250K | 2,645 | 0006 之前的生产配置（E772，未重测） |

**解码：**4K 98.4–102.3 tok/s、16K 109.2–112.9、32K 102.5–105.5，128K prompt 之后 95–98（`bench/benchmark.py`，parallel 1，E970）；250K prompt 之后 84.4（E772）。一个验证窗 22.0–22.2 ms（11-06 内核批之前 25.0，11-07 开看图时 23.5）。

**改写类（12-02 起，E996）：**大段改写或照抄 prompt 的回复（改代码、改文档、重命名）对 11-30 版解码 **+31.7%**（四条编辑任务合计 142.5 → 187.7 tok/s，交替两对 +31.6 / +31.7%，文本逐字相同）：查找窗口从最长 5 token 加到 8，查找窗口整窗接受后直接提下一窗。24 条真实请求回放 +1.6%，普通生成约 +1%，读 prompt 不变。

**从头算：**同一个模型，解码 26 → 98–113 tok/s（09-21 的 llama.cpp → 现在，短 prompt），32K 读 prompt 274 → 约 2,930 tok/s。

## 复现

参数、环境变量和编译步骤在 [`AGENTS.md`](../AGENTS.md)（"Reproduce: two cards on Linux"），与生产同步维护。三件容易做错的事：

- **必须贪心采样。**模型卡的 `presence_penalty` 一生效，流水线解码就会自己关掉，日志写 "decodes serially"（E528）。运行配置里把采样温度和 presence penalty 都设成 0。
- **每个开关都要在引擎日志里确认。**原版引擎遇到不认识的 `STRATA_*` 开关会静默忽略。
- **显存很紧。**开 `STRATA_VRAM_CALIB=1` 时，每张卡只留自己测到的缓存后需求 + 192 MiB（装完约 300–380 MiB）。校准没见过的显存占用（加了新功能、手改了配置）会直接吃掉这点余量；改动后删掉校准文件。单张 16 GB 卡上不要开 `STRATA_HC_PERSIST_Q8`（副本占 641 MiB，E706）。
- **看图编码器只给一个硬件队列**（只对 `strata-vision` 设 `GPU_MAX_HW_QUEUES=1`）。否则引擎加编码器会超出卡 0 的硬件队列槽位，带图请求可能永久停住（#267，E795/E796）。

## 单卡（2026-11-29，E961 / E962）

生产版 `strata-0217i8`（v0.2.17 + 补丁 0005 / 0006）只用**一张** RX 6900 XT（GPU 0，另一张闲着），生产 json 关看图、`parallel 1`，上下文 262,144。专家缓存 5,028 槽（9.57 GiB）。

| | 4K | 16K | 32K | 解码 4K / 16K / 32K |
|---|---|---|---|---|
| `bench/benchmark.py`，每档两次（E961） | 1,052 | 1,732 | 1,752 | 57.2 / 58.6 / 56.9 |
| Strata 标准基准（E962，run `cc92b433`） | 1,079 | 1,726 | 协议不含 | 4K / 16K 51.1 / 55.4 |

单卡读 prompt 到 16K 左右就到顶（16K 与 32K 一样快）。双卡读 4K / 16K / 32K 分别快 1.27× / 1.52× / 1.67×（E970：1,332 / 2,631 / 2,928），解码快 1.73×（4K）/ 1.88×（32K）。

**标准基准，同一晚六次（E962，上游 [#7543](https://github.com/Niko1221/Strata/pull/7543)，文件在 [`bench/results/e962/`](../bench/results/e962/)）：**上游 main 8db8753d5 原样、main 加 draft #7519（稠密读 prompt 由 FP16 改 int8）、以及本机这版。全部 12/12、0 停转；补丁版两次标 "nonconforming"，唯一原因是本地版本没有上游提交号。

| 配置 | 读 4K / 16K | 解码 short / 4K / 16K |
|---|---|---|
| 双卡，main（FP16） | 1,161 / 1,703 | 91.8 / 80.2 / 76.0 |
| 双卡，main + #7519（int8） | 1,318 / 1,896 | 87.7 / 85.3 / 85.3 |
| 双卡，本机这版（0217i8） | 1,388 / 2,403 | 88.2 / 86.6 / 94.4 |
| 双卡，本机这版 + 0007（0217i8r，同日稍后，E970） | 1,395 / 2,623 | 92.7 / 83.1 / 85.4 |
| 单卡，main（FP16） | 1,043 / 1,344 | 51.5 / 47.4 / 48.1 |
| 单卡，main + #7519（int8） | 1,055 / 1,636 | 51.5 / 48.8 / 49.9 |
| 单卡，本机这版 | 1,079 / 1,726 | 55.5 / 51.1 / 55.4 |

每种配置跑一次，不是交替对：行间几个百分点的差距在本机不同时段的噪声内。main 那几次只保留了生产开关里 main 也有的 35 个（再加 `STRATA_HIP_DYNAMIC_QUEUES=1`，共 36 个）。第七次在 [`bench/results/e970/`](../bench/results/e970/)。

### 11-13 的单卡（E821）

同一版本只用**一张** RX 6900 XT（另一张卡闲着，`parallel 1`，上下文 131,072，不开看图）。新开关里对单卡有用的是三个：`STRATA_HC_I8ONLY=1`（hc 副本显存减半，草稿头不再装不下）、`STRATA_VRAM_CALIB=1`（先启动一次写校准）和六个解码融合。DP 和槽懒借需要两张卡 / 两个槽。

| | 11-06 版（0211wl2） | 现在（0211fz + 这三项） |
|---|---|---|
| 专家槽 | 4,718 | 5,156（+9%） |
| 读 5.6K / 16K / 31K / 62K / 128K | 1,301 / 1,488 / 1,479 / 1,461 / 1,461 | 1,308 / 1,485 / 1,469 / 1,461 / 1,457 |
| 解码 4K / 32K（`bench/benchmark.py`） | 51.5 / 53.9 | **54.6 / 58.4**（+6% / +8%） |

W F F W 交替，两对同向；现在版的解码取两个时段共四次的均值（32K 56.4–60.1：同一配置换个时段就能差约 5%）；读 prompt 持平。Strata 标准基准单卡：读 4K / 16K **1,083 / 1,484**，解码 short / 4K / 16K 52.8 / 51.5 / 54.0，21/21（11-06：1,058 / 1,434，解码 49.8 / 48.6）。

**双卡对单卡**（同语料、同版本）：读 128K 2,628 / 1,461 = **1.80×**（0211wl2），2,652 / 1,457 = 1.82×（0211fz）。短 prompt 解码 94–108 对 52–60。DP 读时离理想 2× 还差的约 10% 花在哪（拷对方卡的稠密行、两半之间同步状态、缓存主要放本卡层的专家）是估算，没测。

单卡上同样不值：把草稿模型的 512 个专家借给读 prompt 环（`STRATA_MTP_ROOM_MIN=8192`，环 +265 槽）：16K −3%（进程第一次借出 325 ms），31K–128K ±0.6%（E822）。`--prefill-head-alias` 用不上：单卡自动分块已经是 8,192。

## 哪些步骤起了作用

按效果排序。数字都是当时同时段交替 A/B 的实测。

| 步骤 | 效果 | 时间（实验） |
|---|---|---|
| llama.cpp → Strata | 全程的大头：解码约 3 倍，长 prompt 约 6 倍 | 10-04 |
| `--spec 3` + `--pipeline-windows 2`（min-p 0.7，后改 0.6） | 解码 4K +10–16%、32K +8–11%；min-p 0.6 再 +1.5% | 10-09（E387）、11-03（E651） |
| 流水线 MTP（#2985，已进上游） | 解码约 +20% | 10-18 |
| 按需 DP：两张卡一起读一个长 prompt | 0.2.10 上 +8~10%；现在的版本 16K–256K 比分层 +10~26% | 11-06（E675、E705b） |
| DP 门槛 12,288 → 9,216 | 9.2K–12.3K 的 prompt +7~21% | 11-07（E712） |
| 11-06 内核批（FP16 不展宽、int8 hc 副本、单 warp GEMV、专家布局表、融合 SwiGLU） | 读 8K +4.3%、32K +7.3%；解码 +8.5% | 11-06（E703） |
| 解码融合（`0004`：路由器写门铃、合并等待、拷贝里改指针、gate/up 并 SwiGLU、GDN/hc 输入用 q8_1） | 每窗 −1.3% | 11-11（E765、E772） |
| hc 只存 int8 + 弹性看图编码器 + 显存校准（`0003`） | 开看图时每窗 −5.6%，专家槽 +410 / +1,160 | 11-09（E719、E739） |
| 槽会话懒借（`STRATA_SLOT_LAZY=1`） | 单请求解码每窗 −4.7% | 11-07（E717） |
| `--prefill-pipe` + 分块下限 | 8K +16%、12K +8%，之后 7K–20K 再 +3~8% | 10-29（E613、E617） |
| GDN 组 + `STRATA_DEQUANT_WIDE=1` | 读 prompt +5~12% | 10-30（E621–E624） |
| MMQ 激活按 wave 统一读（ggml 补丁） | 4K 到 128K 读 +2.8~4.9% | 11-06（E685） |
| 分层上的稠密权重裁剪 | 2K 读 +8%、解码 +1~3% | 10-29（E618、E619） |
| `STRATA_SIDE_MIXER=2` | 解码 +3% | 11-03（E649） |
| 槽复制三开关 | 长请求被第二个请求打断时解码 +28% | 11-02（E637） |

## 已否决

在这台机器上实测后关闭的：张量并行、双卡 DFlash2、把第二张卡当专家缓存（`--peer-device`）、PCIe x16+x4、GPU 与 CPU 超频、单独调解码参数，11-06 那批没回本的内核想法，以及（11-09 – 11-13）给引擎加硬件队列、把草稿模型挪到第一张卡、用新固件对付 #267、上游的 Foresight 换入区（把专家提前拷进额外的显存槽：排掉一个绑核陷阱后净 +0.5% 到 −2.6%；槽和专家缓存抢同一块显存，见[历史](linux-history.zh-CN.md)）。带原因的清单在 [`AGENTS.md`](../AGENTS.md)（"Do not retry"）；其中一些背后的错误在 [mechanisms.zh-CN.md](mechanisms.zh-CN.md)。

## 待办

- **Strata 0.2.12（11-07）和 0.2.13（11-09）还没评估。**对本机有意义的：按 stage 复制 hyper-connection 行（#3559），以及两张 AMD 卡在 `--pipeline-windows 2` 下首个请求卡死的修复（#5149）。
- **上游的线程绑核：**不开 `STRATA_PIPED_CONCURRENT` 时，主机线程绑核之后建的线程（stage、watchdog、Foresight 填充线程）全都和主机线程共用它那一个 CPU。它们闲着时无害；这里因此白测了一整串 Foresight 实验。尚未报上游。
- 上游草稿：[#5474](https://github.com/Niko1221/Strata/pull/5474)、[#5475](https://github.com/Niko1221/Strata/pull/5475)、[#5476](https://github.com/Niko1221/Strata/pull/5476)（11-06 内核批）、[#5691](https://github.com/Niko1221/Strata/pull/5691)（显存校准）、[#5698](https://github.com/Niko1221/Strata/pull/5698)（编码器跳过预热）、[#5897](https://github.com/Niko1221/Strata/pull/5897)（看图编码器环境变量，用于单队列修复）。

## 历史

[linux-history.zh-CN.md](linux-history.zh-CN.md)，新的在前：槽懒借、0211vx、解码融合、#267 看图停转与 Foresight（11-07 – 11-13）；DP 门槛（11-07）；0.2.11、MMQ 激活读法与内核批（11-06）；0.2.10 与按需 DP 读（11-03 – 11-06）；0.2.8 → 0.2.9（10-30 – 11-02）；读 prompt 随长度、SH_STREAM / KVA、稠密权重裁剪（10-29）；时间花在哪：原版对比调优后（E505）；单卡、helper 与分层。每一步的日期清单在 [timeline.zh-CN.md](timeline.zh-CN.md)。
