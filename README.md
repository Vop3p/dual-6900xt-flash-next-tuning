# Two 2020 RX 6900 XT cards: Qwen4-35B-A3B at 6,194 tok/s prompt (128K) and 135–164 tok/s decode, Qwen3.8-Flash-Next at 3,429 tok/s prompt (128K), 81–96 tok/s decode, ~190 on edits

[中文](README.zh-CN.md) · Interactive timelines: [Flash-Next](https://vop3p.github.io/dual-6900xt-flash-next-tuning/?lang=en) · [Qwen4-35B-A3B](https://vop3p.github.io/dual-6900xt-flash-next-tuning/qwen4.html?lang=en) (English / 中文) · For AI assistants: [`llms.txt`](llms.txt), [`AGENTS.md`](AGENTS.md)

Measured tuning of **Qwen3.8-Flash-Next (IQ3_S)** and **Qwen4-35B-A3B** on AMD RX 6900 XT (RDNA2, gfx1030) cards with the [Strata](https://github.com/Niko1221/Strata) engine, plus a dense 27B on llama.cpp. Every number was measured on the machines below; estimates are marked.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/now-en-dark.png">
  <img alt="Production state and speed now" src="docs/now-en-light.png" width="100%">
</picture>

## Pick your path

| You have | Result | Read |
|---|---|---|
| **2x RX 6900 XT, Linux** (Ryzen 5 5600X, 128 GB, PCIe 4.0 x8 each) | **since 12-23: Strata 0.2.38 + our patches** ([`prod/v0238`](https://github.com/Vop3p/Strata/tree/prod/v0238), patch 0018; the same tree as Qwen4; speed within 1% of the build before it, two bugs fixed). Measured on it 12-23 (E1299): prompt **1,344 / 2,901 / 3,160 / 3,429** tok/s at 4K / 16K / 32K / 128K, decode **89 / 96 / 93 / 81** after them, edit / copy-style replies **~190** (142 before the 12-02 build). The 98–113 decode shown here until now was from 11-30; the 12-02 build re-measured on 12-20 gave 89–94, so the build did not slow down, the conditions differ. From llama.cpp: decode ≈4×, 32K prompt ≈11× | [docs/linux-dual-6900xt.md](docs/linux-dual-6900xt.md) (now) · [history](docs/linux-history.md) |
| **One RX 6000 card, Windows** (6800 / 6800 XT / 6900 XT / 6950 XT / 6700 XT) | one PowerShell script installs the fastest measured setup (a local build of the Linux production source): 16K prompt **479 → 1,333** tok/s, decode **28 → 44–46** (official package only: 1,157) | [windows-rx6000/](windows-rx6000/README.md) (the lazy pack) · [docs/windows-one-card.md](docs/windows-one-card.md) (how it was found) |
| **Qwen4-35B-A3B on Strata**, two cards | **since 12-23 a single request decodes on both cards at once** (tensor parallel, [`prod/v0238-tp`](https://github.com/Vop3p/Strata/tree/prod/v0238-tp), patch 0019): 12-turn tool loops take **10.9% less time at 50K context, 5.9% less at 128K**; decode 130 → 148 and 127 → 138 tok/s in them (E1304), and 600-token replies decode 9–13% faster. **A 256-token reply right after a fresh prompt is 2–10% slower.** On Strata 0.2.38 since 12-22 (patch 0018: 4K prompt +8%, 16K +2%, 32K the same). Measured 12-23 on the current build (E1307, Q4_K_S, 256-token replies): prompt **3,693 / 5,846 / 6,020 / 6,194** tok/s at 4K / 16K / 32K / 128K, decode **164 / 161 / 154 / 135** after them; the build before it, same session: 3,862 / 6,206 / 6,311 / 6,286 and 174 / 165 / 161 / 150 (1M context configured; same benchmark.py protocol as the Flash-Next rows, two cold starts x two runs, medians; plain document reads on a 12-17 build: 4,972 at 32K, 5,319 at 128K). One card (12-20): 2,817 / 3,254 / 3,311 / 3,353 at 4K / 16K / 32K / 64K, decode 121–128 (217K context configured, same benchmark.py prompts, **one run per length**). Measured 12-04 on UD-IQ4_XS and not repeated since: against llama.cpp on the same requests prompt 1.0 / 2.0 / 4.1x, decode 1.65–2.7x, real agent requests 2.3–3.6x sooner | [docs/qwen4-35b.md](docs/qwen4-35b.md) · [patches 0009–0019](patches/strata/README.md) |
| **The dense Qwen3.8-27B on llama.cpp**, two cards | prompt 731 tok/s at 32K, decode 62 short / 44 at 32K; eight RDNA2 llama.cpp patches | [docs/27b-llamacpp.md](docs/27b-llamacpp.md) · [patches/llama.cpp/](patches/llama.cpp/README.md) |

## More

- [docs/timeline.md](docs/timeline.md) — every step from 09-21 to 11-13 with its measured effect.
- [docs/mechanisms.md](docs/mechanisms.md) — what limits speed on these cards, and the mistakes made on the way.
- [data/](data/README.md) — the numbers behind every chart as CSV.
- [bench/](bench/) — the A/B scripts (`run_ab.sh`, `benchmark.py`, `ab_compare.py`, `monitor_amd.py`) and raw results per experiment (`bench/results/eNNN/`).
- Upstream, from these machines:
  - benchmark reports: [#10156](https://github.com/Niko1221/Strata/issues/10156) (Qwen4, Q4_K_S and UD-Q4_K_XL; 2026-12-17), [#5997](https://github.com/Niko1221/Strata/pull/5997) (two cards, one card, Windows; 2026-11-14), #5454 (0.2.11 + patches, superseded), #4602 (0.2.7), [#4012](https://github.com/Niko1221/Strata/pull/4012) (Windows), [#3426](https://github.com/Niko1221/Strata/pull/3426) (0.2.0-beta), #1927, #1657;
  - engine PRs: [#5984](https://github.com/Niko1221/Strata/pull/5984) (PcieAuto on by default for gfx103x); drafts [#7519](https://github.com/Niko1221/Strata/pull/7519) (dense prompt GEMMs as W8A8 int8, +20% at 32K), [#7854](https://github.com/Niko1221/Strata/pull/7854) (`STRATA_HC_PERSIST` follows hc_lr, for Qwen4), [#5474](https://github.com/Niko1221/Strata/pull/5474), [#5475](https://github.com/Niko1221/Strata/pull/5475), [#5476](https://github.com/Niko1221/Strata/pull/5476) (the 11-06 kernel batch), [#5691](https://github.com/Niko1221/Strata/pull/5691) (VRAM calibration), [#5698](https://github.com/Niko1221/Strata/pull/5698) (encoder warm-up), [#5897](https://github.com/Niko1221/Strata/pull/5897) (picture encoder environment), #5146; merged or earlier #4006 (in 0.2.12), #4005, #3073, #3095, #3381, #3382;
  - DP findings on [#5002](https://github.com/Niko1221/Strata/pull/5002).

Experiment numbers (E…) refer to the author's lab notebook (not public).

**License:** `patches/` and `bench/` scripts are MIT (as llama.cpp); text, figures and measurement data are CC BY-NC 4.0. See `LICENSE`; `CITATION.cff` has a citation entry.

Developed with an AI coding assistant; every number here was measured on the machines described.
