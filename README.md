# Two 2020 RX 6900 XT cards: Qwen4-35B-A3B at 6,371 tok/s prompt (128K) and 150–174 tok/s decode, Qwen3.8-Flash-Next at 3,429 tok/s prompt (128K), 81–96 tok/s decode, ~190 on edits

[中文](README.zh-CN.md) · Interactive timelines: [Flash-Next](https://vop3p.github.io/dual-6900xt-flash-next-tuning/?lang=en) · [Qwen4-35B-A3B](https://vop3p.github.io/dual-6900xt-flash-next-tuning/qwen4.html?lang=en) · [Muse-Glimmer 30B](https://vop3p.github.io/dual-6900xt-flash-next-tuning/glimmer.html?lang=en) · [Mistral 5 Nano](https://vop3p.github.io/dual-6900xt-flash-next-tuning/mistral.html?lang=en) (English / 中文) · For AI assistants: [`llms.txt`](llms.txt), [`AGENTS.md`](AGENTS.md)

Measured tuning of **Qwen3.8-Flash-Next (IQ3_S)**, **Qwen4-35B-A3B**, **Muse-Glimmer 1.5 30B** and **Mistral 5 NemoChonk Nano** on AMD RX 6900 XT (RDNA2, gfx1030) cards with the [Strata](https://github.com/Niko1221/Strata) engine, plus a dense 27B on llama.cpp. Every number was measured on the machines below; estimates are marked.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/now-en-dark.png">
  <img alt="Production state and speed now" src="docs/now-en-light.png" width="100%">
</picture>

## Four models, one protocol

Two RX 6900 XT, `bench/benchmark.py` synthetic prompts, temperature 0, no thinking, 256 generated tokens per request, parallel 1, two cold starts with two requests per size, medians. tok/s.

| Model | Prompt 4K | 16K | 32K | 128K | Decode after 4K | 16K | 32K | 128K |
|---|---|---|---|---|---|---|---|---|
| Qwen3.8 Flash-Next (Q4_K_S, 12-23) | 1,344 | 2,901 | 3,160 | 3,429 | 89 | 96 | 93 | 81 |
| Qwen4-35B-A3B (Q4_K_S, 12-30) | 4,025 | 6,296 | 6,400 | 6,371 | 174 | 165 | 161 | 150 |
| Muse-Glimmer 1.5 30B (dense, IQ3_S, 12-29) | 972 | 982 | 932 | 750 | 66 | 65 | 64 | 63 |
| Mistral 5 NemoChonk Nano (IQ3_S, 12-31, part of the prompt path int8) | 2,783 | 3,598 | 3,739 | 3,800 | 113 | 110 | 107 | 101 |

Data: [data/same-protocol-4k-16k-32k-128k-e1447.csv](data/same-protocol-4k-16k-32k-128k-e1447.csv) for the last two rows (Muse-Glimmer E1447; Nano E1505, 12-31, means of the two cold starts) and [data/qwen4-35b-dense-i8-wpad-e1475.csv](data/qwen4-35b-dense-i8-wpad-e1475.csv) for Qwen4 (E1475, 12-30, means of the two runs with the switch on); Flash-Next is the E1299 run on its page. On 12-29 Nano read 2,216 / 2,950 / 3,046 / 3,091 on the morning of 12-30 2,725 / 3,452 / 3,601 / 3,669 and that evening 2,753 / 3,545 / 3,694 / 3,754; on 12-23 Qwen4 read 3,850 / 6,173 / 6,290 / 6,265.

## Pick your path

| You have | Result | Read |
|---|---|---|
| **2x RX 6900 XT, Linux** (Ryzen 5 5600X, 128 GB, PCIe 4.0 x8 each) | **since 12-25: Strata 0.2.42 + our patches** ([`prod/v0242`](https://github.com/Vop3p/Strata/tree/prod/v0242), patch 0020; the same tree as Qwen4). Measured 12-23 on the 0.2.38 build (E1299); 0.2.42 runs level with it (E1316): prompt **1,344 / 2,901 / 3,160 / 3,429** tok/s at 4K / 16K / 32K / 128K, decode **89 / 96 / 93 / 81** after them, edit / copy-style replies **~190** (142 before the 12-02 build). The 98–113 decode shown here until now was from 11-30; the 12-02 build re-measured on 12-20 gave 89–94, so the build did not slow down, the conditions differ. From llama.cpp: decode ≈4×, 32K prompt ≈11× | [docs/linux-dual-6900xt.md](docs/linux-dual-6900xt.md) (now) · [history](docs/linux-history.md) |
| **One RX 6000 card, Windows** (6800 / 6800 XT / 6900 XT / 6950 XT / 6700 XT) | one PowerShell script installs the fastest measured setup (a local build of the Linux production source): 16K prompt **479 → 1,333** tok/s, decode **28 → 44–46** (official package only: 1,157) | [windows-rx6000/](windows-rx6000/README.md) (the lazy pack) · [docs/windows-one-card.md](docs/windows-one-card.md) (how it was found) |
| **Qwen4-35B-A3B on Strata**, two cards | in production since 12-25 on Strata 0.2.42 (patch 0020), since 12-30 with `STRATA_DENSE_I8_WPAD=1` (patch 0023: the int8 weight rows of the dense W8A8 products in a side buffer; prompt +1.5 to +3.9%, the same text byte for byte, E1475). Measured 12-30 (Q4_K_S): prompt **4,025 / 6,296 / 6,400 / 6,371** tok/s at 4K / 16K / 32K / 128K, decode **174 / 165 / 161 / 150** after them (3,850 / 6,173 / 6,290 / 6,265 on 12-23, E1299; 1M context configured; same benchmark.py protocol as the Flash-Next rows, two cold starts x two runs; plain document reads on a 12-17 build: 4,972 at 32K, 5,319 at 128K). **Two requests at once write 205 tok/s together** (E1342). One card (12-20): 2,817 / 3,254 / 3,311 / 3,353 at 4K / 16K / 32K / 64K, decode 121–128 (217K context configured, same benchmark.py prompts, **one run per length**). Measured 12-04 on UD-IQ4_XS and not repeated since: against llama.cpp on the same requests prompt 1.0 / 2.0 / 4.1x, decode 1.65–2.7x, real agent requests 2.3–3.6x sooner | [docs/qwen4-35b.md](docs/qwen4-35b.md) · [patches 0009–0020, 0023](patches/strata/README.md) |
| **Muse-Glimmer 1.5 30B on Strata** (dense, IQ3_S), two cards | new on 12-25, Strata's standard benchmark (E1331): prompt **748 / 925** tok/s at 4K / 16K, decode **57 / 59** after them; upstream `main`: 129 / 127 and 15 / 16 with its defaults, 132 / 129 and 25 / 25 without its drafter. One card: 454 / 447 and 42 / 41. 128K prompt 764 tok/s (our own test, E1325); a screenshot is encoded in 8.5 s | [docs/muse-glimmer.md](docs/muse-glimmer.md) · [patch 0021](patches/strata/README.md) |
| **Mistral 5 NemoChonk Nano (95B-A7B) on Strata** (IQ3_S), two cards | updated 12-31 (part of the prompt path runs as int8, which is lossy; since 12-31 two more shapes of it do, which reads 1.3 to 1.5% faster and moves the KL to the all-FP16 run from 0.00236 to 0.00276, same first choice 97.14%, NLL not distinguishable; the build of the evening of 12-30 has two build options that keep the output byte for byte and read about 2% faster). Strata's standard benchmark at temperature 1 (E1507, the numbers of [#11962](https://github.com/Niko1221/Strata/pull/11962)): prompt **2,844 / 3,427** tok/s at 4K / 16K, written **104 / 95 / 92** (short / after 4K / after 16K); one card 1,949 / 1,880 and 74 / 71 / 70. Our own tests at temperature 0 (E1505): 4K / 16K / 32K / 128K **2,783 / 3,598 / 3,739 / 3,800**, written 98 to 118. On the 12-28 build: a 475K-token document **2,553** on average (512K context, int8 K/V); on the 12-26 build **1,758** on 982K tokens (1M context); a 720p picture answers in 3.9 s. Upstream 0.2.44 runs it on one AMD card: 618 / 575 at 4K / 16K, 59 to 61 written. Built from other people's open PRs plus two RDNA2 kernels of ours (now upstream PRs [#12017](https://github.com/Niko1221/Strata/pull/12017) and [#12018](https://github.com/Niko1221/Strata/pull/12018); the CPU path for cold experts is [#12658](https://github.com/Niko1221/Strata/pull/12658)) | [docs/mistral-5-nano.md](docs/mistral-5-nano.md) · [patch 0022](patches/strata/README.md) |
| **The dense Qwen3.8-27B on llama.cpp**, two cards | prompt 731 tok/s at 32K, decode 62 short / 44 at 32K; eight RDNA2 llama.cpp patches | [docs/27b-llamacpp.md](docs/27b-llamacpp.md) · [patches/llama.cpp/](patches/llama.cpp/README.md) |

## More

- [docs/timeline.md](docs/timeline.md) — every step from 09-21 to 11-13 with its measured effect.
- [docs/mechanisms.md](docs/mechanisms.md) — what limits speed on these cards, and the mistakes made on the way.
- [data/](data/README.md) — the numbers behind every chart as CSV.
- [bench/](bench/) — the A/B scripts (`run_ab.sh`, `benchmark.py`, `ab_compare.py`, `monitor_amd.py`) and raw results per experiment (`bench/results/eNNN/`).
- Upstream, from these machines:
  - Muse-Glimmer (2026-12-25): [#11688](https://github.com/Niko1221/Strata/pull/11688) (benchmark), [#11689](https://github.com/Niko1221/Strata/pull/11689) (`--draft-k 7`), [#11690](https://github.com/Niko1221/Strata/pull/11690) (RDNA2 attention), [#11691](https://github.com/Niko1221/Strata/issues/11691) (two-card modes, scope question);
  - benchmark reports: [#10156](https://github.com/Niko1221/Strata/issues/10156) (Qwen4, Q4_K_S and UD-Q4_K_XL; 2026-12-17), [#5997](https://github.com/Niko1221/Strata/pull/5997) (two cards, one card, Windows; 2026-11-14), #5454 (0.2.11 + patches, superseded), #4602 (0.2.7), [#4012](https://github.com/Niko1221/Strata/pull/4012) (Windows), [#3426](https://github.com/Niko1221/Strata/pull/3426) (0.2.0-beta), #1927, #1657;
  - engine PRs: [#5984](https://github.com/Niko1221/Strata/pull/5984) (PcieAuto on by default for gfx103x); drafts [#7519](https://github.com/Niko1221/Strata/pull/7519) (dense prompt GEMMs as W8A8 int8, +20% at 32K), [#7854](https://github.com/Niko1221/Strata/pull/7854) (`STRATA_HC_PERSIST` follows hc_lr, for Qwen4), [#5474](https://github.com/Niko1221/Strata/pull/5474), [#5475](https://github.com/Niko1221/Strata/pull/5475), [#5476](https://github.com/Niko1221/Strata/pull/5476) (the 11-06 kernel batch), [#5691](https://github.com/Niko1221/Strata/pull/5691) (VRAM calibration), [#5698](https://github.com/Niko1221/Strata/pull/5698) (encoder warm-up), [#5897](https://github.com/Niko1221/Strata/pull/5897) (picture encoder environment), #5146; merged or earlier #4006 (in 0.2.12), #4005, #3073, #3095, #3381, #3382;
  - DP findings on [#5002](https://github.com/Niko1221/Strata/pull/5002).

Experiment numbers (E…) refer to the author's lab notebook (not public).

**License:** `patches/` and `bench/` scripts are MIT (as llama.cpp); text, figures and measurement data are CC BY-NC 4.0. See `LICENSE`; `CITATION.cff` has a citation entry.

Developed with an AI coding assistant; every number here was measured on the machines described.
