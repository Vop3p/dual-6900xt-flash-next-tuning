# AGENTS.md

Notes for an AI assistant (or a person) who wants to reproduce or extend this work. The full story is in `docs/`;
this file is the short, actionable part. Numbers below are measurements from the docs; check the doc before quoting.

## Hardware and software this applies to

- **Linux box:** 2x AMD RX 6900 XT 16 GB (gfx1030, PCIe 4.0 x8 each), Ryzen 5 5600X, 128 GB DDR4-3200, Ubuntu, ROCm 10.0,
  Strata (0.2.11 + patches + on-demand DP + MMQ activation reads + the 11-06 kernel batch, as of 2026-11-07). Model: Qwen3.8-Flash-Next GSQ-RCO IQ3_S (two GGUF shards + Strata pack).
- **Windows PC:** one RX 6900 XT 16 GB, i9-10900K, 64 GB, Windows 11, Strata Terminal 0.2.3.1 with the official
  `windows-x86_64-hip-rdna2` engine package 0.1.59 (release 0.2.13), and a local Windows build of `strata-0211fz`.
- Other RDNA2 cards (6800 / 6800 XT / 6950 XT = gfx1030, 6700 XT = gfx1031) were **not measured**; expect the same
  mechanisms, not the same numbers. RDNA3/RDNA4 differ (WMMA, other packages).

## Reproduce: one RX 6000 card on Windows (easiest)

Use `windows-rx6000/install-rx6000.ps1` (see its README). By default it installs a local build of the Linux production
source (`strata-0211fz`, for gfx1030 and gfx1031) from this repository's releases, checked against a SHA-256, with 40
switches (`$FastEnv` in the script), a rocBLAS table tuned on Windows, `--prefill 8192`, `--vram-reserve-mib 1536`,
`--kv-resident 32768`. Expected with Strata's standard benchmark on an RX 6900 XT: prompt 4K / 16K ≈ 779 / 1,333 tok/s,
decode ≈ 44–46, 12/12 sanity (E840; the released zip). `-Official` uses only the official package and 27 official switches: ≈ 809 / 1,157,
decode ≈ 40–44 (E838). Under Windows do **not** set `STRATA_SIDE_MIXER` (−22% decode), `STRATA_SH_STREAM` (−17 to −19%),
`STRATA_HIP_ADAPT_KERNEL_COPY` (−2.5%) or `STRATA_FUSE_WAIT` (−1%). Check first: ≥55 GB of RAM free before starting
(else the expert arena pages and everything runs at half speed or less), the monitor on the iGPU, a fixed page file about
the size of RAM, the model on local NVMe. The gfx1031 code and 12 GB cards were never run.

## Reproduce: two cards on Linux (the production configuration)

> **Current production (since 2026-12-02):** `strata-0217dec-10260374` = upstream 0.2.17 + `patches/strata/0005`–`0008` (branch `Vop3p/Strata:prod/0217dec`); on top of the 11-30 config: `--lookup-max-t 8`, `STRATA_PIPELINE_LOOKUP_RUN=1`, `STRATA_EXP_TABLE=4` (was 1), `STRATA_GDN_FUSE_PRE=2`. The text below describes the 11-11 build; the switches added since (0005–0008, e.g. `STRATA_DENSE_I8*`, `STRATA_DP_ROOM_ROPE_SHARE=1`, `STRATA_GDN_FUSE_PRE`) are listed with their measurements in [`patches/strata/README.md`](patches/strata/README.md), and the current state is in [`docs/linux-dual-6900xt.md`](docs/linux-dual-6900xt.md).

Production since 2026-11-11 22:3x (`strata-0211fz-72bb0be6`): Strata upstream 0.2.11 + our patches + upstream PR #5002's DP prompt read + `patches/strata/0001`
+ the 11-06 kernel batch `patches/strata/0002` (one diff against `4783921b`, which already contains 0001) + `0003` (slots, hc int8-only, VRAM calibration,
elastic pictures; `git diff 3076edaf d86d3ec6`) + `0004` (decode fusions; one diff against `d86d3ec6`),
built against llama.cpp ggml with `patches/llama.cpp/` 0001–0006 + `extra-mmq-y-scalar-rdna2.diff` (`-DCMAKE_HIP_FLAGS=-DGGML_CUDA_MMQ_Y_SCALAR`).
Engine arguments of the production slot (paths replaced by `<…>`):

```
--pack <iq3_s> --native <...IQ3_S-00001-of-00002.gguf> --ple-gguf <...IQ3_S-00002-of-00002.gguf>
--expert-profile <expert-profile.bin> --expert-cache auto --prefill 16384 --spec 3 --spec-min-p 0.6 --mtp <rt>
--max-context 262144 --kv int8 --kv-resident 32768 --ple-io ram --vision --vram-reserve-mib 340
--pipeline-windows 2 --batch-mtp --conversation-cache-mib 0 --prefill-pipe 1600 --vram-reserve-later-mib 564 --mtp-q4 head
```

(With `STRATA_VRAM_CALIB=1` the two reserves only apply to a start that has no calibration yet; afterwards each card keeps what it measured
after its cache plus 192 MiB free. Delete `~/.cache/strata/vram-calib/` after changing the build or the config by hand. A config with
`STRATA_HC_I8ONLY=1` and fixed reserves needs 340 / 564.)

Run config: `"backend": "hip"`, `"gpu": [1, 0]`, `"layer_split": 27`, `"parallel": 2`, `"vram_elastic": true`, vision `"elastic": true, "elastic_no_warmup": true, "cuda_device": 0`
with `vision.exe` pointing to a wrapper that runs `strata-vision` under `GPU_MAX_HW_QUEUES=1` (two lines: `export GPU_MAX_HW_QUEUES=1` and `exec <dir>/strata-vision "$@"`; without it the two processes oversubscribe the hardware queues of card 0 and a request with pictures can stall, #267), sampling temperature 0 and
presence penalty 0 (the pipelined decode needs greedy sampling; a model card's presence penalty silently turns it off - E528, logged as "decodes serially").

Environment (beyond the earlier set `STRATA_HIP_PROMPT_F16=1 STRATA_HIP_ADAPT_KERNEL_COPY=1 STRATA_HC_PERSIST=1 STRATA_IO_THREADS=128
STRATA_PIPED_CONCURRENT=1 STRATA_PREFILL_CPU_SHARE=auto STRATA_PREFILL_STREAM_MIN=2048 STRATA_SH_STREAM=1 STRATA_SPLIT_MTP_BATCH=0
STRATA_PIPED_MTP=2 STRATA_SELECT_SIMT=2 STRATA_PREFILL_CPU_SHARE_BATCH=1 STRATA_ROCBLAS_TUNING=<dir>`):
`STRATA_STAGE_TRIM=1 STRATA_PREFILL_PIPE_FLOOR=4096`, the GDN group `STRATA_GDN_HEAD=1 STRATA_GDN_PP=2 STRATA_GDN_CONVL2=1 STRATA_GDN_NOY=1`,
`STRATA_DEQUANT_WIDE=1`, the slot copy `STRATA_SLOT_COPY_DIRECT=1 STRATA_SLOT_COPY_BATCHSYNC=1 STRATA_SLOT_CKPT_MOVE=1`, `STRATA_SIDE_MIXER=2`,
and the DP read `STRATA_DP_PREFILL=1 STRATA_KV_HOST_DMA=1 STRATA_DP_MIN=9216 (12288 until 11-07; E712) STRATA_DP_PEER_RES=0` (PR #5002 + its `dp-followups`) plus the switches
that only exist with `patches/strata/`: `STRATA_DP_BATCH=1 STRATA_DP_LAZY=1 STRATA_DP_STAGE_W=3 STRATA_DP_STAGE_MIN=0 STRATA_DP_MTP_ALL=1`. Local patches still
not upstream: `STRATA_PW_WITH_BATCH=1` (#3095), `STRATA_PROMPT_ATTN_RDNA2=1` (#3381). On a stock build unknown switches are ignored
silently; confirm each from the engine log. The production json is the reference; `docs/linux-dual-6900xt.md` has the current state and `docs/linux-history.md` the reason for each switch.

Kernel-batch switches on top of the env above (they only exist with `patches/strata/0002` or 0.2.8+):
`STRATA_F16_NOWIDEN=1 STRATA_HC_PERSIST_Q8=2 STRATA_MMVQ_NW1=1 STRATA_EXP_TABLE=1 STRATA_SWIGLU_Q8=1 STRATA_ATTN_MERGE_V2=1 STRATA_FUSE_HITS=1
STRATA_IQ_STAGE_TABLES=1 STRATA_PLE_COMPACT=1 STRATA_PLE_COPY_STREAM=1`. `STRATA_HC_PERSIST_Q8=2` (int8 hc copies on Q8_0's grid, one fp16
scale per 32 values) is not bitwise: top-10 overlap with a double reference −0.7 points, KL within noise (E708); `=1` is a coarser grid (−1.3 points).
Card 0 then has ~430 MiB free after loading. On **one** card the copies take 641 MiB and the draft head did not fit in one of two cold starts
(E706): leave `STRATA_HC_PERSIST_Q8` off there, or free VRAM first.

Switches of `0003` / `0004` on top (11-07 – 11-11): `STRATA_SLOT_LAZY=1 STRATA_HC_I8ONLY=1 STRATA_VRAM_CALIB=1 STRATA_DP_YIELD=2 STRATA_DP_YIELD_SMALL=4096`
and the six decode fusions `STRATA_ROUTE_BELL=1 STRATA_HCP_Q81=1 STRATA_FUSE_WAIT=2 STRATA_FETCH_REBASE=1 STRATA_GU_SWIGLU=1 STRATA_GDN_Q81=1`.
Card 0 has ~300–380 MiB free after loading (the calibration's design: growth + 192 MiB).

Expected (this config): gate run 4K / 16K prompt 1,235 / 2,104 tok/s, 128K / 250K 2,652 / 2,645 with decode 82.9 / 84.4, 12/12 (E772);
`bench/benchmark.py` 4K / 32K, parallel 1, two runs each (E799, three cold starts): prompt 1,248–1,252 / 2,393–2,398, decode 93.6–98.6 / 102.7–108.3,
22.0–22.2 ms per verify window. The 11-07 numbers (0211wl2) are in `docs/linux-history.md`.
Rollback build: `strata-0211vx-006a704b` (no `0004`, no fusion switches): +1.3% per window (E772).

**Card-to-card copies:** bidirectional P2P collapses to 3–4 GB/s a direction unless the cards are awake (display, or SMU deep sleep off)
*and* BIOS Preferred IO = Manual. It only matters for idle copy-only loads. Never write `/sys/.../pp_features` while the driver runs
(a full mask during GFXOFF hung the SMU and rebooted the box, E668).

## Qwen4-35B-A3B (second model, since 2026-12-04)

`docs/qwen4-35b.md` has the steps. In short: branch `Vop3p/Strata:prod/q4dec` (`prod/0217dec` + `patches/strata/0009`), built with
`-DSTRATA_GEOMETRY=q4_lite`; Unsloth UD-IQ4_XS converted with PR #7774's `qwen4_split_gguf.py` / `iq_pack.py` / `mtp_qwen4_rt.py`
plus Flash-Next's `draft_vocab.bin`; a uniform expert profile (`tools/uniform_expert_profile.py`); config
`patches/strata/configs/qwen4-35b.json` (production switches + `STRATA_HC_PERSIST=1` + `STRATA_I8_Q4K_DOWN=1`). Measured: prompt
2,400 / 4,222 / 4,772 tok/s at 4K / 32K / 128K, decode 149 / 136 / 128, 11/12. Pitfalls: without `STRATA_I8_Q4K_DOWN=1` (or upstream
#7617) the Q4_K down layers take the FP16 path and 4K prompts read at ~1,390; the data-parallel read only starts at ~8,450 tokens;
the drafter belongs on the last card (`STRATA_MTP_STAGE0=1` −11%); on Qwen4 a teacher-forced KL mean reacts to any numeric change
(~0.2 even for a more precise one), so judge precision by the mean NLL of the real tokens.

Since 12-17 production is `Vop3p/Strata:prod/q4dec-dppeer` (= the above + `patches/strata/0010` + `0011`, built with
`-DSTRATA_I8_FOLD=ON`), a Q4_K_S quant, plus `STRATA_DP_KV_RESET=2` (required with the data-parallel read: without it reused
prefixes answer wrong), `STRATA_MTP_PREFILL_WIDE=128`, `STRATA_SPLIT_RING_DP=192`, `STRATA_SPLIT_MTP_BATCH=2` and
`STRATA_DP_MTP_PEER=1`: prompt 2,582 / 4,358 / 4,881 / 5,272 at 4K / 16K / 32K / 128K, decode 170 / 166 / 155 / 142 (benchmark.py protocol, E1130; plain document reads 4,972 / 5,319 at 32K / 128K, E1124). `patches/strata/configs/qwen4-35b.json` is still the
12-04 config. Do not retry: `STRATA_SPLIT_MTP_BATCH=3` (no gain, those chunks are 256-512 rows), `STRATA_DP_MTP_ALL=0` (as fast,
but fewer drafts accepted), handing the other path's chunks to the drafter's thread (-2.6% at 128K).

Since 12-18 production is `Vop3p/Strata:prod/q4dec-pa8` (= `prod/q4dec-dppeer` + `patches/strata/0012`) with
`STRATA_PROMPT_ATTN_RDNA2=8`: upstream PR #10118's prompt attention with q and p stored in two parts, unit error 4.4e-6 to 6.7e-6,
prompt +4.6% / +6.8% / +8.1% at 4K / 16K / 32K (E1168, benchmark.py protocol: 2,678 / 4,633 / 5,258), decode unchanged.
Do not use mode 3 (#10118 unchanged, FP16-level error) or 9 (spills).

Since 12-18 night production is `Vop3p/Strata:prod/q4dec-batch` (= `prod/q4dec-pa8` + `patches/strata/0013`), adding
`STRATA_MAIN_CACHE_PAD=1 STRATA_HC_QF=1 STRATA_DENSE_I8_SPLITK=1 STRATA_DENSE_I8_QV3=1`. Benchmark protocol (E1187): prompt
3,607 / 5,268 / 5,810 / 6,104 at 4K / 16K / 32K / 128K, decode 168 / 166 / 156 / 142. The main-card pad keeps the auto sizing's whole
reserve; with parallel 2 the conversation slots take part of its room (about 1,350 spare slots instead of 2,300). Do not retry:
`STRATA_DP_MIN_LAST` (a shorter DP last chunk so 4K/8K split across both cards: 4K -21%, the read stages 735-968 MiB of the other
card's weights per card).

Since 12-19 production is `Vop3p/Strata:prod/q4dec-parkidle` (= `prod/q4dec-batch` + `patches/strata/0014`), adding
`STRATA_DP_HEAD_WIN=1 STRATA_DP_LOAN_STEP=1 STRATA_CKPT_AT_RESTORE=1 STRATA_PARK_IDLE_MS=300` and `--prompt-cache-spread`. Benchmark
protocol (E1216): prompt 3,634 / 5,907 / 6,135 / 6,280 at 4K / 16K / 32K / 128K, decode 168 / 162 / 152 / 145. Current production is
0.2.42 (`prod/v0242`, patch 0020, since 12-25), level with 0.2.38 (E1316), where these were measured (E1299): Qwen4 prompt 3,850 / 6,173 / 6,290 / 6,265, decode 174 / 165 / 161 / 150; Flash-Next prompt 1,344 / 2,901 / 3,160 / 3,429, decode 89 / 96 / 93 / 81, edits ~190. Since 12-30 Qwen4 also sets `STRATA_DENSE_I8_WPAD=1` (`patches/strata/0023`, E1475): prompt 4,025 / 6,296 / 6,400 / 6,371, the same text byte for byte; on Flash-Next the switch changed nothing (within 0.2%) and is off, cause not looked into. `STRATA_PCIE_SIDE=1` (an upstream 0.2.46 RDNA2 default) wrote 4 to 8% slower on Flash-Next and changed nothing on Qwen4 here (E1482): leave it off. When benchmarking with
`--conversation-spill-persist`, give every cold start an empty spill directory: benchmark.py repeats its prompts by label, and a second
start adopts the first start's conversations from the SSD (4K "10,375 tok/s"). Do not retry: a layer split of 21/19 or 20/20 (4K -2%,
8K/16K 1-4% slower, E1212); `STRATA_DP_MIN_LAST` (non-finite logits).

On a gfx1030 card with fewer than 40 WGPs (V620, W6800, RX 6800 / 6800 XT) use `Vop3p/Strata:prod/v0242` (`patches/strata/0020`, upstream 0.2.42), not `prod/v0238`: there `STRATA_HC_I8ONLY=1` ends the engine at start. Same speed as `prod/v0238` on 2x RX 6900 XT (E1316); production uses it since 12-25. `prod/v0238` can answer HTTP 400 to a long prompt right after a picture (E1318).

Muse-Glimmer 1.5 30B (dense) uses its own engine and source tree: `Vop3p/Strata:glimmer-rdna2` = `patches/strata/0021` on upstream `464a7bde8`,
config `patches/strata/configs/muse-glimmer.json`, numbers in `docs/muse-glimmer.md`. Check the engine log for the `STRATA_GLIMMER_DP` and
`STRATA_GLIMMER_TP` lines: a line with "is off" means one card does the work. Do not retry: 15 drafts a round (slower than 7 on every text, E1329),
int8 queries in the prompt attention (7% faster on the kernel, 13 times the error, E1324).

Mistral 5 NemoChonk Nano 95B-A7B uses the `strata-nemochonk` engine: `Vop3p/Strata:nemochonk-rdna2` = `patches/strata/0022` on upstream `464a7bde8`,
config `patches/strata/configs/mistral-5-nano.json`, numbers in `docs/mistral-5-nano.md`. Check the engine log: `KV cache type: q8_0` twice (once per card)
and one `NCX_MQA_R2` and one `NCX_IDX_R2` line per card; without `--kv q8` both kernels stay off. Do not retry: deeper drafts (acceptance 33 to 50%, E1357),
`NCX_TMAX=4096` (slower than 2048, E1352), experts on the idle card for decode (handover costs what it saves, E1366). `NCX_COPY_MERGE` / `NCX_RQ_FUSE` give +2% together (E1362). Since 12-30 (`4721ee8c2`) the prompt path sets `NCX_PP_AUTO=1`, `NCX_PF_CPU=4` and the lossy int8 trunk (`NCX_TRUNK_I8=1`, `STRATA_DENSE_I8_SKIP_K=1536,4096,12288`): prompt 2,725 / 3,452 / 3,601 / 3,669 at 4K / 16K / 32K / 128K (E1485), NLL +0.00006 (z 0.30) on 36 pieces. Since the evening of 12-30 the production build is `ee8ae2138` with `-DCMAKE_HIP_FLAGS="-DNCX_AQ_STRIDE=4224u -DNCX_ZQ_STRIDE=896u"` (same output byte for byte, prompt 2,753 / 3,545 / 3,694 / 3,754, about 2% faster, E1492); 4160 / 832 measured the same. Since 12-31 production sets `STRATA_DENSE_I8_SKIP_K=4096` (K = 1536 and 12288 also int8): prompt 2,783 / 3,598 / 3,739 / 3,800, +1.3 to +1.5%, KL to the all-FP16 run 0.00276 against 0.00236 (E1505). Do not move K = 4096 to int8 as well (all three: KL 0.0033, over the 0.0031 gate; `STRATA_DENSE_I8_ROT_BLOCK=512` is worse and `STRATA_DENSE_I8_CLIP=1` changes nothing on this model) and do not raise `NCX_PF_CPU` to 16 (slower, E1483).

Several Qwen4 requests at once: keep `"parallel": 2`. With 4, agent chats were not faster (E1342). First-token probabilities depend on the
prompt chunk length, also in unpatched upstream (E1344 to E1347): compare answers only between runs with the same settings. `STRATA_SLOT_READ`, `_WIDE`, `_AHEAD` make the first token two to three times later (E1340).

## Do not retry (measured, closed on this hardware)

- Decode knobs alone: `--kv-resident` shrink, `--pipeline-windows 2` alone, other `--spec` / `--spec-min-p` pairs
  (the combination `--spec 3 --spec-min-p 0.7 --pipeline-windows 2` is what works).
- Tensor-parallel decode on Qwen4 (`prod/v0238-tp`, in production 12-23 to 12-24, E1303–E1313): 600-token replies +9 to +13%, but recorded agent sessions 2.7% slower in total and the first token 7% later, because the pipelined windows overlap when drafts are right. Test loads must match real draft acceptance (about 0.8 there; the synthetic one had 0.58). gfx1030 has room for 8 compute queues per card; with more, every window took ~30 ms (E1298). `DEBUG_HIP_GRAPH_SEGMENT_SCHEDULING=1`: no effect (E1308).
- MMQ tile / stream-K changes for IQ3_S experts; `--prefill` chunks other than 8192 on Linux; tensor parallel (E234 +6%; E660–E664 decode 6–7% slower a window on 16 GB cards, cannot run beside `--parallel 2`); DFlash2 on two cards (E646/E647); draft-side switches under `--pipeline-windows 2` (the draft is off the critical path, E664).
- Kernel ideas closed on 11-06: prompt attention with dot2 scores (`STRATA_PROMPT_ATTN_RDNA2=2`, output error 3e-3 vs 2e-6, E702); MMQ IQ2_S / Q2_0 at
  fewer VGPRs (E700, no faster); the hc read without barriers (E691, an atomic barrier 22% slower); prefetch inside the int8 hc read (E693c, 0.4 µs);
  a second guess on the bonus token (E694b, +1.9 ms a row on card 0 eats the gain).
- PCIe x16+x4 instead of x8/x8 for long prompts (long prompts wait on PCIe only 0.2–0.7% of the time).
- GPU core / memory overclock (decode does not follow the clock, E507–E512); CPU and RAM speed (decode is GPU-bound: 6 → 4 CPU expert threads did not slow it, E524; not written up in docs/).
- Windows: `STRATA_SH_STREAM` and `STRATA_SIDE_MIXER` (decode −17 to −22%; the KV-streaming fault of 0.1.48 no longer reproduces on 0.1.59), large pages (error 1450 with 64 GB),
  a rocBLAS table made under Linux (refused), a VRAM reserve below ~1 GiB left free (pages, answers go wrong).
- Closed 11-09 – 11-13: engine `GPU_MAX_HW_QUEUES=5` (−4.1% per window, E799; 4 is best, 2 deadlocks with pictures); the draft model on the first card
  (`STRATA_MTP_STAGE0=1`, −13.4%, E798); MEC/SDMA firmware 0x86/0x58 against the #267 stall (still stalls, E797); KV window 8192 (E747);
  asynchronous refill after a prompt read (E751, PCIe is zero-sum); lending the draft model's experts to the prompt ring (`STRATA_MTP_ROOM_MIN`: two cards E661i, one card E822, no gain); the CPU activation quantised like the GPU's (`STRATA_CPU_ACT_Q81`, no end-to-end gain, E735–E737).
- Foresight swap space (`STRATA_FS_SLOTS`, upstream) - closed after E803–E820, see `docs/linux-history.md` (11-13). Two traps worth knowing even
  without FS: threads created after the host pins itself stay on the host's one CPU unless `STRATA_PIPED_CONCURRENT` is on (FS turns it off),
  and `STRATA_FS_VERIFY=1` deadlocks the pipelined decode.
- Full list with reasons: `docs/linux-history.md` ("Closed directions"), `docs/windows-one-card.md`,
  `docs/mechanisms.md` (mistakes).

## How measurements here were made (follow the same rules)

- One cold server start per arm; arms interleaved (A B B A …); at least two pairs in the same direction before calling
  a difference; the 32K case is the main criterion, 4K decode is noisy.
- Compare output text before speed: only identical outputs make decode speeds comparable (`bench/ab_compare.py`).
- Confirm every switch from the engine's own log line; a switch that is set is not a switch that is on.
- Report medians with the range, and name every non-default setting of a run.
- Bandwidth only from kernel-level timing (not a profiled phase divided by bytes); a two-point fit only between points that differ in the one
  quantity fitted; decode differences below ~3% only from whole-run totals of real requests, with the baseline interleaved and interpolated.
- Scripts: `bench/run_ab.sh` (skeleton), `bench/benchmark.py` (4K/32K/128K prompts, fresh nonce each),
  `bench/monitor_amd.py` (telemetry). Paths in them are placeholders.

## Repository map

- `README.md` / `README.zh-CN.md` — overview. `docs/linux-dual-6900xt.md` — current two-card state (short); `docs/linux-history.md` — every experiment, newest first. `docs/*.md` (English) and `docs/*.zh-CN.md` (Chinese) — the same content.
- `data/*.csv` — numbers behind the charts (`data/README.md` describes the columns).
- `patches/llama.cpp/` — eight patches on llama.cpp `159c651f5` plus `extra-mmq-y-scalar-rdna2.diff` (on 0001–0006); `patches/strata/` — the on-demand DP
  patch (0001) and the 11-06 kernel batch (0002); `bench/results/eNNN/` — raw results.
- `index.html` — interactive timeline (English and Chinese) and chart source; `tools/render_charts.py` renders `docs/*.png`.
- License: code MIT, text and data CC BY-NC 4.0.
