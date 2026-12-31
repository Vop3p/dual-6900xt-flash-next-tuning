# 两张 2020 年的 RX 6900 XT：Qwen4-35B-A3B 128K 读 prompt 6,371 tok/s、解码 150–174 tok/s；Qwen3.8-Flash-Next 128K 读 3,429 tok/s，解码 81–96 tok/s，改写类约 190

[English](README.md) · 交互版时间线：[Flash-Next](https://vop3p.github.io/dual-6900xt-flash-next-tuning/?lang=zh) · [Qwen4-35B-A3B](https://vop3p.github.io/dual-6900xt-flash-next-tuning/qwen4.html?lang=zh) · [Muse-Glimmer 30B](https://vop3p.github.io/dual-6900xt-flash-next-tuning/glimmer.html?lang=zh) · [Mistral 5 Nano](https://vop3p.github.io/dual-6900xt-flash-next-tuning/mistral.html?lang=zh)（中文 / English） · 给 AI 助手看的：[`llms.txt`](llms.txt)、[`AGENTS.md`](AGENTS.md)

在 AMD RX 6900 XT（RDNA2，gfx1030）上用 [Strata](https://github.com/Niko1221/Strata) 引擎跑 **Qwen3.8-Flash-Next（IQ3_S）**、**Qwen4-35B-A3B**、**Muse-Glimmer 1.5 30B** 和 **Mistral 5 NemoChonk Nano** 的实测调优，另有 llama.cpp 跑稠密 27B 的一条线。所有数字都是下面这些机器上实测的，推算的会单独标明。

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/now-zh-dark.png">
  <img alt="当前生产状态与速度" src="docs/now-zh-light.png" width="100%">
</picture>

## 四个模型，同一个口径

两张 RX 6900 XT，`bench/benchmark.py` 合成 prompt，温度 0、不思考、每条生成 256 token、parallel 1，两次冷启动 × 每档两次取中位。单位 tok/s。

| 模型 | 读 4K | 16K | 32K | 128K | 4K 之后解码 | 16K | 32K | 128K |
|---|---|---|---|---|---|---|---|---|
| Qwen3.8 Flash-Next（Q4_K_S，12-23） | 1,344 | 2,901 | 3,160 | 3,429 | 89 | 96 | 93 | 81 |
| Qwen4-35B-A3B（Q4_K_S，12-30） | 4,025 | 6,296 | 6,400 | 6,371 | 174 | 165 | 161 | 150 |
| Muse-Glimmer 1.5 30B（稠密，IQ3_S，12-29） | 972 | 982 | 932 | 750 | 66 | 65 | 64 | 63 |
| Mistral 5 NemoChonk Nano（IQ3_S，12-31，读 prompt 的一部分走 int8） | 2,783 | 3,598 | 3,739 | 3,800 | 113 | 110 | 107 | 101 |

数据：后两行见 [data/same-protocol-4k-16k-32k-128k-e1447.csv](data/same-protocol-4k-16k-32k-128k-e1447.csv)（Muse-Glimmer 是 E1447；Nano 是 12-31 的 E1505，取两次冷启动的平均）；Qwen4 见 [data/qwen4-35b-dense-i8-wpad-e1475.csv](data/qwen4-35b-dense-i8-wpad-e1475.csv)（12-30 的 E1475，取开着开关的两臂平均）；Flash-Next 是它页面上的 E1299。12-29 时 Nano 读 2,216 / 2,950 / 3,046 / 3,091，12-30 上午是 2,725 / 3,452 / 3,601 / 3,669，当晚是 2,753 / 3,545 / 3,694 / 3,754；12-23 时 Qwen4 读 3,850 / 6,173 / 6,290 / 6,265。

## 按你的情况选

| 你的机器 | 结果 | 看这里 |
|---|---|---|
| **2× RX 6900 XT，Linux**（Ryzen 5 5600X、128 GB、各 PCIe 4.0 x8） | **12-25 起：Strata 0.2.42 + 我们的补丁**（[`prod/v0242`](https://github.com/Vop3p/Strata/tree/prod/v0242)，补丁 0020；和 Qwen4 同一棵树）。以下是 12-23 在 0.2.38 版上测的（E1299），0.2.42 与它持平（E1316）：读 prompt 4K / 16K / 32K / 128K **1,344 / 2,901 / 3,160 / 3,429** tok/s，其后解码 **89 / 96 / 93 / 81**，改代码 / 改文档这类回复约 **190**（12-02 之前是 142）。此前这里写的解码 98–113 是 11-30 测的；12-02 版在 12-20 重测只有 89–94，所以不是版本变慢，是测试条件不同。相对 llama.cpp：解码约 4 倍、32K 读 prompt 约 11 倍 | [docs/linux-dual-6900xt.zh-CN.md](docs/linux-dual-6900xt.zh-CN.md)（现状）· [历史](docs/linux-history.zh-CN.md) |
| **一张 RX 6000，Windows**（6800 / 6800 XT / 6900 XT / 6950 XT / 6700 XT） | 一个 PowerShell 脚本装好实测最快的配置（本机 Linux 生产源码的自编版）：16K 读 prompt **479 → 1,333**，解码 **28 → 44–46**（只用官方包：1,157） | [windows-rx6000/](windows-rx6000/README.md)（懒人包，英文）· [docs/windows-one-card.zh-CN.md](docs/windows-one-card.zh-CN.md)（怎么调出来的） |
| **Strata 跑 Qwen4-35B-A3B**，双卡 | 12-25 起生产用 Strata 0.2.42（补丁 0020），12-30 起加 `STRATA_DENSE_I8_WPAD=1`（补丁 0023：稠密 W8A8 乘法的 int8 权重行另存到旁路缓冲；读 +1.5 到 +3.9%，输出逐字节相同，E1475）。12-30 实测（Q4_K_S）：读 prompt 4K / 16K / 32K / 128K **4,025 / 6,296 / 6,400 / 6,371** tok/s，其后解码 **174 / 165 / 161 / 150**（12-23 是 3,850 / 6,173 / 6,290 / 6,265，E1299；上下文窗口开 1M；和 Flash-Next 各行同一个 benchmark.py 口径，两次冷启动 × 每档两次；12-17 版读纯文档：32K 4,972、128K 5,319）。**两个请求同时写合计 205 tok/s**（E1342）。单卡（12-20）：4K / 16K / 32K / 64K 2,817 / 3,254 / 3,311 / 3,353，解码 121–128（上下文窗口开 217K，同一套 benchmark.py prompt，**每档只测一次**）。以下是 12-04 在 UD-IQ4_XS 上测的，之后没有重测：同一批请求对 llama.cpp 读 1.0 / 2.0 / 4.1 倍、解码 1.65–2.7 倍，真实 agent 请求快 2.3–3.6 倍 | [docs/qwen4-35b.zh-CN.md](docs/qwen4-35b.zh-CN.md) · [补丁 0009–0020、0023](patches/strata/README.md) |
| **Strata 跑 Muse-Glimmer 1.5 30B**（稠密，IQ3_S），双卡 | 12-25 新增，Strata 标准基准（E1331）：读 4K / 16K **748 / 925** tok/s，其后写 **57 / 59**；上游 `main` 默认设置是 129 / 127 和 15 / 16，关草稿是 132 / 129 和 25 / 25。单卡：454 / 447 和 42 / 41。读 128K 764 tok/s（自己的测试，E1325）；一张截图编码 8.5 秒 | [docs/muse-glimmer.zh-CN.md](docs/muse-glimmer.zh-CN.md) · [补丁 0021](patches/strata/README.md) |
| **Strata 跑 Mistral 5 NemoChonk Nano（95B-A7B）**（IQ3_S），双卡 | 12-31 更新（读 prompt 的一部分走 int8，是有损的；12-31 起又多两种形状走 int8，读快 1.3% 到 1.5%，对全 FP16 的 KL 从 0.00236 到 0.00276，首选相同 97.14%，NLL 分不出；12-30 晚的构建多两个构建选项，输出逐字节不变，读快约 2%）。Strata 标准基准，温度 1（E1507，也就是 [#11962](https://github.com/Niko1221/Strata/pull/11962) 里的数）：读 4K / 16K **2,844 / 3,427** tok/s，写 **104 / 95 / 92**（短 / 4K 后 / 16K 后）；单卡 1,949 / 1,880，写 74 / 71 / 70。自己的测试，温度 0（E1505）：读 4K / 16K / 32K / 128K **2,783 / 3,598 / 3,739 / 3,800**，写 98 到 118。12-28 的版本读 47.5 万 token 的资料平均 **2,553**（上下文 512K，int8 K/V）；12-26 的版本读 98.2 万 token **1,758**（上下文 1M）；720p 图 3.9 s 出首字。上游 0.2.44 在 AMD 上只能单卡跑：读 4K / 16K 618 / 575，写 59 到 61。由别人未合并的 PR 加我们两个 RDNA2 内核拼成（这两个内核现已是上游 PR [#12017](https://github.com/Niko1221/Strata/pull/12017)、[#12018](https://github.com/Niko1221/Strata/pull/12018)；冷专家留给处理器算的那条是 [#12658](https://github.com/Niko1221/Strata/pull/12658)） | [docs/mistral-5-nano.zh-CN.md](docs/mistral-5-nano.zh-CN.md) · [补丁 0022](patches/strata/README.md) |
| **llama.cpp 跑稠密 Qwen3.8-27B**，双卡 | 32K 读 prompt 731，解码短上下文 62 / 32K 44；8 个 RDNA2 llama.cpp 补丁 | [docs/27b-llamacpp.zh-CN.md](docs/27b-llamacpp.zh-CN.md) · [patches/llama.cpp/](patches/llama.cpp/README.md) |

## 其他

- [docs/timeline.zh-CN.md](docs/timeline.zh-CN.md)：09-21 到 11-13 的每一步和实测效果。
- [docs/mechanisms.zh-CN.md](docs/mechanisms.zh-CN.md)：这几张卡上速度卡在哪里，以及我在这上面犯过的错。
- [data/](data/README.md)：每张图背后的数字（CSV）。
- [bench/](bench/)：A/B 脚本（`run_ab.sh`、`benchmark.py`、`ab_compare.py`、`monitor_amd.py`），以及按实验编号存放的原始结果（`bench/results/eNNN/`）。
- 这些机器发到上游的：
  - Muse-Glimmer（2026-12-25）：[#11688](https://github.com/Niko1221/Strata/pull/11688)（基准）、[#11689](https://github.com/Niko1221/Strata/pull/11689)（`--draft-k 7`）、[#11690](https://github.com/Niko1221/Strata/pull/11690)（RDNA2 注意力）、[#11691](https://github.com/Niko1221/Strata/issues/11691)（双卡模式，先问要不要）；
  - 基准报告：[#10156](https://github.com/Niko1221/Strata/issues/10156)（Qwen4，Q4_K_S 与 UD-Q4_K_XL；2026-12-17）、[#5997](https://github.com/Niko1221/Strata/pull/5997)（双卡、单卡、Windows；2026-11-14）、#5454（0.2.11 + 补丁，已被取代）、#4602（0.2.7）、[#4012](https://github.com/Niko1221/Strata/pull/4012)（Windows）、[#3426](https://github.com/Niko1221/Strata/pull/3426)（0.2.0-beta）、#1927、#1657；
  - 引擎 PR：[#5984](https://github.com/Niko1221/Strata/pull/5984)（gfx103x 默认开 PcieAuto）；草稿 [#7519](https://github.com/Niko1221/Strata/pull/7519)（稠密读 prompt 改 W8A8 int8，32K +20%）、[#7854](https://github.com/Niko1221/Strata/pull/7854)（`STRATA_HC_PERSIST` 按 hc_lr 推导，给 Qwen4 用）、[#5474](https://github.com/Niko1221/Strata/pull/5474)、[#5475](https://github.com/Niko1221/Strata/pull/5475)、[#5476](https://github.com/Niko1221/Strata/pull/5476)（11-06 内核批）、[#5691](https://github.com/Niko1221/Strata/pull/5691)（显存校准）、[#5698](https://github.com/Niko1221/Strata/pull/5698)（编码器跳过预热）、[#5897](https://github.com/Niko1221/Strata/pull/5897)（看图编码器环境变量）、#5146；已合入或更早的 #4006（进了 0.2.12）、#4005、#3073、#3095、#3381、#3382；
  - DP 的发现贴在 [#5002](https://github.com/Niko1221/Strata/pull/5002)。

实验编号（E…）对应作者的实验日志（未公开）。

**许可**：`patches/` 和 `bench/` 里的脚本是 MIT（与 llama.cpp 相同）；文字、图和测量数据是 CC BY-NC 4.0。见 `LICENSE`；`CITATION.cff` 可直接引用。

Developed with an AI coding assistant; every number here was measured on the machines described.
