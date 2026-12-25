# Two RX 6900 XT under Linux: Qwen3.8-Flash-Next on Strata

[← README](../README.md) · [中文](linux-dual-6900xt.zh-CN.md) · [Full history](linux-history.md)

**Qwen3.8-Flash-Next (GSQ-RCO IQ3_S)** on a home box: 2x AMD RX 6900 XT (gfx1030, 16 GB, PCIe 4.0 x8 each), Ryzen 5 5600X, 128 GB DDR4-3200, Ubuntu 26.04, ROCm 10.0, the [Strata](https://github.com/Niko1221/Strata) engine. This page is the short version: what runs now, how fast, how to reproduce it, and which steps mattered. Every experiment is in [the full history](linux-history.md). Experiment numbers (E…) refer to the author's lab notebook (not public). Every number is measured on this machine unless marked as an estimate.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="speed-chart-en-dark.png">
  <img alt="Prompt and decode speed at each production state" src="speed-chart-en-light.png" width="100%">
</picture>

## Update (2026-12-25): production on Strata 0.2.42, and smaller gfx1030 cards

**Result:** the same patches on upstream **v0.2.42** (branch [`Vop3p/Strata:prod/v0242`](https://github.com/Vop3p/Strata/tree/prod/v0242), patch [`0020`](../patches/strata/README.md)) run at the speed of the 0.2.38 build, and they now start on gfx1030 cards with fewer than 40 WGPs. Both models moved to it on 12-25. On two RX 6900 XT it is not faster.

**One bug of ours fixed on the way.** A long prompt that arrived about a second after a picture could be refused with HTTP 400 (`not enough values to unpack`). Our picture reader puts a waiting entry in the server's list when it gives its VRAM back, and that entry was one field short. The 0.2.38 build (patch 0018) has the bug too. In a test aimed at that moment, Qwen4 on 0.2.38 refused 14 of 24 requests and the fixed 0.2.42 none; Flash-Next refused none on either (E1318).

**Answers are the same.** 40 look-ups in a 1,500-line list, one at a time: Qwen4 misses 3 and Flash-Next 5 on both builds, the same questions with the same wrong answers. Two at a time: Qwen4 3 and 3, Flash-Next 3 on 0.2.38 and 2 on 0.2.42.

**What was wrong.** With `STRATA_HC_PERSIST_Q8=2` and `STRATA_HC_I8ONLY=1` the engine stopped at start on a V620 ([report](https://github.com/Niko1221/Strata/issues/10117)). All blocks of that kernel must be on the card at once, and the 8-token version needs 176 or more vector registers where a smaller card has room for 168. One version that did not fit turned the whole read off, and there were no other weights to use. Now the read keeps the widest token count that fits and splits wider reads. If none fits, the BF16 weights are loaded. The log says which of the two happened.

| Flash-Next IQ3_S / Qwen4 Q4_K_S, our cards limited with `HSA_CU_MASK` | int8 read | starts | 12 questions |
|---|---|---|---|
| 40 WGPs (RX 6900 XT, no limit) | all 8 token counts | yes | 12 / 9 |
| 36 WGPs (as V620, RX 6800 XT), Flash-Next only | at most 7 tokens at a time | yes | 12 |
| 30 WGPs (as RX 6800, W6800) | at most 7 | yes | 12 / 9 |
| 8 WGPs (forces the fallback), Flash-Next only | off, BF16 weights loaded | yes | 12 |

The three Qwen4 misses are the picture questions, the same ones as on the full card. **No smaller card was tested, only ours with compute units masked.** A split read is not bit-identical: the token that runs alone differs in the last float bit (at most 1.3e-7 relative).

**Against the 0.2.38 build (E1316, two cold starts each, interleaved):**

| | 4K | 16K | 32K |
|---|--:|--:|--:|
| Qwen4 prompt | −1.3% | +0.9% | −0.5% |
| Qwen4 decode | 0% | 0% | 0% |
| Flash-Next prompt | −4.6% | −0.2% | −0.1% |
| Flash-Next decode | +2.0% | −0.6% | −3.0% |

The −4.6% comes from one request, the first after the first start; the second start is level. The Flash-Next texts differ between the builds; per decode window it is 0.4 to 1.6% slower. On a fixed text both models give bit-identical results to 0.2.38 when the expert slots are equal. A first start has about 140 fewer Flash-Next slots, because 0.2.42 reserves 256 MiB more until it has measured the card. 0 stalls.

## Update (2026-12-23): production on Strata 0.2.38

**Result:** Flash-Next now runs on upstream **v0.2.38** plus our patches (branch [`Vop3p/Strata:prod/v0238`](https://github.com/Vop3p/Strata/tree/prod/v0238), patch [`0018`](../patches/strata/README.md)), the same source tree as Qwen4. It is not faster. It fixes two bugs and ends the split between two old trees.

| | before (0.2.17 + patches) | 0.2.38 + patches |
|---|---:|---:|
| prompt 4K, tok/s | 1,294–1,387 | 1,293–1,407 |
| prompt 16K | 2,907–2,933 | 2,883–2,913 |
| prompt 32K | 3,146–3,192 | 3,162–3,164 |
| decode, ms per window | 21.7–22.1 | 21.6–21.9 |
| 12 sanity questions | 12/12 | 12/12 |
| two fresh 8K prompts at once, both done | 15.1 s | 15.0–15.2 s |
| a fresh 15K prompt while the other slot writes, both done | 17.9 s (one start) | 17.9–18.6 s |

Two cold starts per build for the speed rows, order old / new / new / old, one request at a time. The two-slot rows are one start of the old build and three of the new one. 0 stalls in all of them.

**Full curve on the new build (E1299, 12-23):**

| | 4K | 16K | 32K | 128K |
|---|--:|--:|--:|--:|
| prompt tok/s, median | **1,344** | **2,901** | **3,160** | **3,429** |
| prompt, range | 1,291–1,402 | 2,880–2,911 | 3,143–3,165 | 3,352–3,496 |
| decode tok/s, median | 89 | 96 | 93 | 81 |

Two cold starts × two runs, one request at a time, 256 generated tokens. Four editing tasks decode at 191.1 / 189.4 tok/s. Data: [`data/flash-next-benchmark-e1299.csv`](../data/flash-next-benchmark-e1299.csv).

**What it fixes:**
- **Empty answers.** When the model's thoughts held an unclosed quote or code fence, the server took the whole answer for thoughts and returned nothing. Of 14 such shapes the old server failed 7, the new one 0. The fix is upstream's.
- **A 60 s hang on the first request after a cold start.** The first upload of the expert table waited forever while a decode window was in flight. It now has its own stream (sent upstream as [#11025](https://github.com/Niko1221/Strata/pull/11025)). This one was already in the 12-22 build.

**Quality:** on 36 documents (about 2K scored tokens each) mean NLL is 0.081 lower than before, 95% interval −0.203 to +0.041, so no difference can be shown. A first check with only 8 chats had said +0.17 worse. That was noise: with half of the experts on the CPU, changing one unrelated switch on the *same* build moves a single chat by ±0.12. The 0.06 floor quoted below was measured on Qwen4 and is too tight for Flash-Next.

**Settings 0.2.38 needs here:** `STRATA_HIP_DYNAMIC_QUEUES=1`, `STRATA_GFX103_DEFAULTS=0`, `STRATA_RDNA2_PERF=0`, `STRATA_HIP_VMM=1` (without it `--vram-elastic` turns itself off), and `STRATA_FP16_LAZY=0`. Full json: [`flash-next-256k.json`](../patches/strata/configs/flash-next-256k.json).

## Update (2026-12-21): the production patches on Strata 0.2.36 (superseded by 0.2.38, above)

**Result:** both production engines, replayed onto upstream **v0.2.36** (99 commits, branch [`Vop3p/Strata:prod/v0236`](https://github.com/Vop3p/Strata/tree/prod/v0236), patch [`0017`](../patches/strata/README.md)), match the current production build. Flash-Next prompt at 4K / 16K / 32K, two pairs (production P / migrated M, cold start each, parallel 1): P 1,296–1,424 / 2,915–2,941 / 3,167–3,199, M 1,294–1,418 / 2,838–2,928 / 3,186–3,190, **within 1%**, same direction in both pairs. The probe (8 chats, 4,072 scored positions) is **byte-identical** to production. 12/12 sanity, 0 stalls in four arms. Qwen4 numbers are in [qwen4-35b.md](qwen4-35b.md).

**Three things the migration needs, each found by measuring:**
- **`STRATA_HIP_DYNAMIC_QUEUES=1`.** 0.2.36 starts HIP with dynamic hardware queues off. With the two-card DP read, card 1's copies and kernels then share one hardware queue and the prompt read loses 11–19%. Setting the switch back restores it; turning it off on the old build reproduces the loss.
- **`STRATA_RDNA2_PERF=0` for Flash-Next.** The new RDNA2 preset changes Flash-Next's numerics (NLL +0.108 on the probe, outside the 0.06 noise floor). With the preset off the output is byte-identical to production. Switching the preset on or off made no speed difference here (E1265, E1271ze).
- **The expert refill after a read copies on stream 0 without a sync per copy.** The replayed refill had picked up a per-copy sync; that alone cost Flash-Next 6% of prompt speed at 32K (the gap sat between the end of the read and the first token). `STRATA_REFILL_KC_STREAM=1` keeps the old behaviour for comparison.

A hang found on the way: the replayed resident-table upload had become a copy kernel plus a sync, which waited on the compute queue while a pipelined decode window's spin kernel was in flight (both sides waiting). Reverted to a plain `cudaMemcpy`; 0 stalls since.

**This version never went live:** the branch was rebased onto 0.2.37 and 0.2.38 first.

## Update (2026-12-20, afternoon): slot sessions take only the cache slots they write; the picture encoder returns its VRAM after 1 s

**Result:** with two requests at once, each slot session now borrows only the expert-cache slots its written cells reach. For two concurrent 8K requests the borrow moves **278–332 cache slots instead of 936**, the release takes **41–66 ms instead of 138 ms**, and the request that carries on after the other one finishes resumes **85–105 ms sooner** (about −33%). Single requests are unchanged (an 8K prompt reads in 4.1–4.2 s in both arms). The byte-by-byte check of every resident cache slot after each refill found 0 differing slots in 24 checks; 0 faults, 0 stalls.

**Slot sessions (`STRATA_SLOT_LAZY_FIT=1`, on).** A slot session is sized for `--kv-resident` 32,768 cells: 467.7 MiB per session on card 0, of which about 74 MiB is fixed and the rest grows with the cells. The lazy slot borrow (`STRATA_SLOT_LAZY`) cleared that whole region of the expert cache every time two requests ran together, although an 8K conversation writes only about 130 MiB (28%) of it. With the switch the engine moves only the cache slots that overlap the written byte range (rounded up to 4,096 cells). It grows the range in place as the conversation gets longer (4,096 → 8,192 cells: +54 slots in 2.0 ms; 8,192 → 16,384: +115 slots in 3.2 ms), and on release it refills only the slots it moved. Conversation saves and checkpoints copy up to the conversation length, so they are not affected.

The engine's batch line during the concurrent stretch (tokens decoded by both slots per second, with slot moves and releases counted in the time) rose **3–8%**: 39.2–41.3 → 40.5–44.5 rows/s in the first two segments. The third segment is left out because its two baseline runs differed by 33% from each other. This is a throughput figure for the whole concurrent stretch, not the speed of two slots decoding side by side. While one slot reads its prompt, the other slot decoded at 32.8–44.0 rows/s instead of 23.6–36.6.

**Picture encoder: started per picture, gone 1 s after the answer.** The encoder runs on HIP device 0, which is the engine's second card (CUDA1), and borrows 2 GiB of that card's expert cache (11,635 → 9,808 MiB, 16%). With six different 1600×1200 pictures (E1264b), a picture with the encoder stopped answered its first token in 14.8–15.1 s, and one with the encoder running in 14.0 s. The cold path frees the VRAM in 0.05 s and starts the encoder in 0.4–0.8 s, so it costs 0.8–1.2 s more. Encoding a new picture is the large part: about 10.9 s (14.0 s minus 3.1 s for the 4,046-token prompt). Taking the VRAM back after the encoder stops takes 0.30 s. Text requests read while the encoder held its 2 GiB showed no difference within the noise of one round (not enough to rule out up to 5%). The first load of the day took 4.7 s because the files were not in the page cache; that is a one-time cost. Both ways of running it cost little, and pictures are rare here, so the production json now sets `vision.elastic_idle_s` to 1 (default 120). The encoder starts for each picture and stops within about 1 s of the answer. `0` does not work: the server reads the value with `or 120`, so 0 becomes 120. On the production path the log confirms "stops after 1 s", the encoder starts in 0.4 s, and the whole cache comes back after each answer (11,635 of 11,635 MiB); 0 faults (E1264c).

**Built in, not enabled:**
- **Copy arbiter (`STRATA_COPY_ARBITER=1`).** It refills in the background one expert at a time and yields to foreground copies. It is correct (0 differing slots), but the next request was about 190 ms slower: the experts it defers are the ones that request needs (E1262c/d).
- **Interleaved GEMV (`STRATA_HIP_MMVQ_IL=1030`).** Edit-style decode +1.7%, texts identical (E1260), below the 3% bar.

**Setup:** branch [`Vop3p/Strata:prod/a2fn-fit`](https://github.com/Vop3p/Strata/tree/prod/a2fn-fit), patch [`0016`](../patches/strata/README.md); config = the 12-20 morning json + `STRATA_SLOT_LAZY_FIT=1`, and `vision.elastic_idle_s` 1. Protocol for the slot switch (E1263): one engine with the production 256k json, three rounds of (two concurrent ~8K requests → one request right after → one 3 s later), arms off / on / on / off with a cold start each. Production check: two starts plus the second slot: correct answers, 332 slots moved in 6.3–6.6 ms, release 49.3–49.5 ms, 0 faults.

## Update (2026-12-20): the Qwen4 tree, built for Flash-Next

**Result:** prompt **1,354 / 2,929 / 3,184 tok/s** at 4K / 16K / 32K, **+6% / +14% / +11%** against the 12-02 build measured the same day with the same protocol (1,275 / 2,560 / 2,868). Decode is unchanged (88 / 94 / 93 against 89 / 94 / 90). Mean NLL on 8 chats (4,067 positions) is 0.22 lower; 16K retrieval 30/30; 0 stalls.

The prompt-path work of the last two weeks was done on Qwen4-35B-A3B (see [docs/qwen4-35b.md](qwen4-35b.md)) and written for its shapes. Generalising the one-read activation quantization (QV3) to any K made the whole tree build for Flash-Next (`-DSTRATA_GEOMETRY=flash_next -DSTRATA_I8_FOLD=ON`). Splitting the gain by switch:

| Step | Effect |
|---|---|
| stale K/V fix for the two-card read (`STRATA_DP_KV_RESET=2`) | byte-identical here |
| loan group (`CONC_READ_CHUNK`, `DP_LOAN_STEP`, `LOAN_FIT`, `FP16_LAZY`, `EMB_REUSE_ACCOUNT`) | faster reads, byte-identical. **12-22: `FP16_LAZY` is off again**, it ends the engine when little VRAM is free |
| int8 group (`HC_QF`, `DENSE_I8_SPLITK`, `DENSE_I8_QV3`) | faster reads; NLL +0.16, not significant |
| prompt attention mode 1 → 8 (`STRATA_PROMPT_ATTN_RDNA2=8`) | faster reads; **NLL −0.36, all 8 chats better (t −4.4)** |
| wide draft-layer groups (`STRATA_MTP_PREFILL_WIDE=128`) | +3.5–4.1%, main output byte-identical |

The NLL gain from mode 8 is a surprise: on the synthetic parity test mode 1's error against FP64 is the smaller one (2.2e-6 against 5.4e-6), yet on real text mode 8 is better on every chat. Not explained yet. Mode 10 (q's low part as one int8 digit on `v_dot4`, single kernel −18%, whole read +1.1–1.9%) is built in but not enabled: its NLL against mode 8 (+0.17, t 0.75) is inside this protocol's resolution on Flash-Next (±0.2–0.4).

**Setup:** branch [`Vop3p/Strata:prod/a2fn`](https://github.com/Vop3p/Strata/tree/prod/a2fn), patch [`0015`](../patches/strata/README.md); config = the 12-02 production json plus the switches above. Protocol: bench/benchmark.py, synthetic prompts, production 256k json (pictures on), two runs × two cold starts, medians (E1249; data [`data/flash-next-a2fn-e1249.csv`](../data/flash-next-a2fn-e1249.csv)). 128K and the edit-style replies were not run this time.

## Now (2026-12-02)

| | |
|---|---|
| Engine | Since 12-25: upstream **0.2.42** + patch 0020 (see the update above). The rest of this row describes the 12-02 build it grew from, `strata-0217dec-10260374`: Strata upstream **0.2.17** + our patches ([`patches/strata/`](../patches/strata/README.md): 0005 = 0001–0004 ported to 0.2.17 (on-demand DP read, the 11-06 kernel batch, slots / hc int8-only / VRAM calibration / elastic pictures, decode fusions) plus two int8 expert switches, 0006 dense prompt GEMMs as W8A8 int8, 0007 the DP read shares each card's RoPE table instead of rebuilding it on the host, 0008 decode: mode 9 expert kernels and a fused GDN pre-step, both bitwise); no llama.cpp ggml any more (upstream dropped MMQ in 0.2.16); branch `Vop3p/Strata:prod/0217dec` |
| Model | GSQ-RCO IQ3_S, 262,144 context, KV int8 |
| Cards | layer split 27 / 21 with dense-weight trim; prompts of **9,216 tokens and more** are read by both cards together (on-demand DP); the picture encoder borrows VRAM only while it reads a picture and runs with one hardware queue |
| Decode | `--spec 3 --spec-min-p 0.6 --pipeline-windows 2 --lookup-max-t 8` + `STRATA_PIPELINE_LOOKUP_RUN=1`, two slots (`--parallel 2 --batch-mtp`), greedy sampling |
| Checks | Strata's standard gate 12/12, 0 stalls (E995b on this build; E958, E970; before: E772); 27 pictures in a row 0 stalls, OCR unchanged (E796) |

**Prompt speed (tok/s)**

| Length | tok/s | Source |
|---|---|---|
| 4K | 1,344 | `bench/benchmark.py`, parallel 1, production 256k json, two runs × two cold starts (E1299, 12-23) |
| 16K | 2,901 | same (E1299) |
| 32K | 3,160 | same (E1299) |
| 128K | 3,429 | same (E1299) |
| 250K | 2,645 | production config before 0006 (E772, not re-measured) |

**Decode (E1299, 12-23):** 89 / 96 / 93 / 81 tok/s after 4K / 16K / 32K / 128K, about 190 on edits. Earlier, on the 11-30 build: 98.4–102.3 tok/s at 4K, 109.2–112.9 at 16K, 102.5–105.5 at 32K, 95–98 after a 128K prompt (`bench/benchmark.py`, parallel 1, E970); 84.4 after a 250K prompt (E772). A verify window takes 22.0–22.2 ms (25.0 before the 11-06 kernel batch, 23.5 on 11-07 with pictures enabled).

**Edits (since 12-02, E996):** replies that rewrite or copy large parts of the prompt (edit code, fix a document, rename) decode **+31.7%** against the 11-30 build (142.5 → 187.7 tok/s over four edit tasks, two interleaved pairs +31.6 / +31.7%, texts identical): lookup windows up to 8 tokens instead of 5, and a fully accepted lookup window proposes the next one right away. 24 replayed real requests +1.6%, plain generation ~+1%, prompt reading unchanged.

**From the start:** same model, decode 26 → 81–96 tok/s (llama.cpp on 09-21 → today), 32K prompt 274 → ~3,160 tok/s.

## Reproduce

Arguments, environment and build steps are in [`AGENTS.md`](../AGENTS.md) ("Reproduce: two cards on Linux"), kept in sync with production. Three things that are easy to get wrong:

- **Greedy sampling is required.** The pipelined decode turns itself off when a model card's `presence_penalty` is applied; the log says "decodes serially" (E528). Set sampling temperature 0 and presence penalty 0 in the run config.
- **Confirm every switch in the engine log.** On a stock build, unknown `STRATA_*` switches are ignored silently.
- **VRAM is tight.** With `STRATA_VRAM_CALIB=1` each card keeps what it measured after its cache plus 192 MiB free (~300–380 MiB after loading). Anything that allocates VRAM the calibration did not see (an extra feature, a changed config) eats that margin; delete the calibration files after a change. On one 16 GB card, leave `STRATA_HC_PERSIST_Q8` off (its copies take 641 MiB, E706).
- **Run the picture encoder with one hardware queue** (`GPU_MAX_HW_QUEUES=1` for `strata-vision` only). Engine plus encoder otherwise oversubscribe card 0's hardware queues and a request with pictures can stall for good (#267, E795/E796).

## One card (2026-11-29, E961 / E962)

The production build `strata-0217i8` (v0.2.17 + patches 0005 / 0006) on **one** RX 6900 XT (GPU 0, the other card idle), the production json with vision off and `parallel 1`, 262,144 context. Expert cache 5,028 slots (9.57 GiB).

| | 4K | 16K | 32K | decode 4K / 16K / 32K |
|---|---|---|---|---|
| `bench/benchmark.py`, two runs each (E961) | 1,052 | 1,732 | 1,752 | 57.2 / 58.6 / 56.9 |
| Strata standard benchmark (E962, run `cc92b433`) | 1,079 | 1,726 | not in the protocol | 51.1 / 55.4 at 4K / 16K |

One card saturates around 16K (16K and 32K read at the same speed). Two cards read 1.27× / 1.52× / 1.67× faster at 4K / 16K / 32K (E970: 1,332 / 2,631 / 2,928) and decode 1.73× (4K) / 1.88× (32K) faster.

**Standard benchmark, six runs on one evening (E962, upstream [#7543](https://github.com/Niko1221/Strata/pull/7543), files in [`bench/results/e962/`](../bench/results/e962/)):** upstream main 8db8753d5 as it is, main with draft #7519 (dense prompt GEMMs as int8 instead of FP16), and this build. All 12/12, 0 stalls; the patch-stack runs are "nonconforming" only because a local build has no upstream commit.

| Configuration | prompt 4K / 16K | decode short / 4K / 16K |
|---|---|---|
| two cards, main (FP16) | 1,161 / 1,703 | 91.8 / 80.2 / 76.0 |
| two cards, main + #7519 (int8) | 1,318 / 1,896 | 87.7 / 85.3 / 85.3 |
| two cards, this build (0217i8) | 1,388 / 2,403 | 88.2 / 86.6 / 94.4 |
| two cards, this build + 0007 (0217i8r, later the same day, E970) | 1,395 / 2,623 | 92.7 / 83.1 / 85.4 |
| one card, main (FP16) | 1,043 / 1,344 | 51.5 / 47.4 / 48.1 |
| one card, main + #7519 (int8) | 1,055 / 1,636 | 51.5 / 48.8 / 49.9 |
| one card, this build | 1,079 / 1,726 | 55.5 / 51.1 / 55.4 |

Single runs, not interleaved pairs: a few percent between rows is session noise on this box. The main runs keep only the 35 production switches that exist on main (plus `STRATA_HIP_DYNAMIC_QUEUES=1`, 36 in all). The seventh run is in [`bench/results/e970/`](../bench/results/e970/).

### One card on 11-13 (E821)

The same build on **one** RX 6900 XT (the other card idle, `parallel 1`, 131,072 context, no pictures). Of the newer switches, three apply to one card: `STRATA_HC_I8ONLY=1` (the hc copies take half the VRAM; the draft head no longer misses the fit), `STRATA_VRAM_CALIB=1` (start once to write the calibration) and the six decode fusions. DP and lazy slots need two cards / two slots.

| | 11-06 build (0211wl2) | today (0211fz + the three) |
|---|---|---|
| expert slots | 4,718 | 5,156 (+9%) |
| prompt 5.6K / 16K / 31K / 62K / 128K | 1,301 / 1,488 / 1,479 / 1,461 / 1,461 | 1,308 / 1,485 / 1,469 / 1,461 / 1,457 |
| decode 4K / 32K (`bench/benchmark.py`) | 51.5 / 53.9 | **54.6 / 58.4** (+6% / +8%) |

Interleaved W F F W, two pairs in the same direction; today's decode is the mean of four runs over two sessions (32K 56.4–60.1: the same config moves ~5% between sessions); prompt is flat. Strata's standard benchmark on one card: prompt 4K / 16K **1,083 / 1,484**, decode short / 4K / 16K 52.8 / 51.5 / 54.0, 21/21 (11-06: 1,058 / 1,434, decode 49.8 / 48.6).

**Two cards against one** (same corpus, same build): 128K prompt 2,628 / 1,461 = **1.80×** (0211wl2), 2,652 / 1,457 = 1.82× (0211fz). Short-prompt decode 94–108 against 52–60. Where the remaining ~10% of an ideal 2× goes during a DP read (copying the other card's dense rows, publishing state between the halves, a cache that mostly holds the card's own layers) is an estimate, not measured.

Not worth it on one card either: lending the draft model's 512 experts to the prompt ring (`STRATA_MTP_ROOM_MIN=8192`, +265 ring slots): 16K −3% (the first loan of a process takes 325 ms), 31K–128K ±0.6% (E822). `--prefill-head-alias` does not apply: the automatic prompt chunk is already 8,192 on one card.

## What mattered

Ranked by effect. Numbers are from same-session interleaved A/B runs at the time of each step.

| Step | Effect | When (exp.) |
|---|---|---|
| llama.cpp → Strata | most of the journey: decode ≈3×, long prompts ≈6× | 10-04 |
| `--spec 3` + `--pipeline-windows 2` (min-p 0.7, later 0.6) | decode +10–16% at 4K, +8–11% at 32K; min-p 0.6 another +1.5% | 10-09 (E387), 11-03 (E651) |
| Pipelined MTP (#2985, now upstream) | decode about +20% | 10-18 |
| On-demand DP: both cards read one long prompt | +8~10% on 0.2.10; on today's build 16K–256K +10~26% over layer split | 11-06 (E675, E705b) |
| DP threshold 12,288 → 9,216 | 9.2K–12.3K prompts +7~21% | 11-07 (E712) |
| The 11-06 kernel batch (FP16 without widening, int8 hc copies, one-warp GEMV, expert layout table, fused SwiGLU) | prompt 8K +4.3%, 32K +7.3%; decode +8.5% | 11-06 (E703) |
| Decode fusions (`0004`: router doorbell, fused waits, rebased fetch, gate/up SwiGLU, q8_1 GDN/hc inputs) | −1.3% per window | 11-11 (E765, E772) |
| hc int8-only + elastic picture encoder + VRAM calibration (`0003`) | −5.6% per window with pictures enabled, slots +410 / +1,160 | 11-09 (E719, E739) |
| Lazy slot sessions (`STRATA_SLOT_LAZY=1`) | single-request decode −4.7% per window | 11-07 (E717) |
| `--prefill-pipe` + chunk floor | 8K +16%, 12K +8%, then +3~8% at 7K–20K | 10-29 (E613, E617) |
| GDN group + `STRATA_DEQUANT_WIDE=1` | prompt +5~12% | 10-30 (E621–E624) |
| MMQ activations read wave-uniformly (ggml patch) | prompt +2.8~4.9% from 4K to 128K | 11-06 (E685) |
| Dense-weight trim on the layer split | 2K prompt +8%, decode +1~3% | 10-29 (E618, E619) |
| `STRATA_SIDE_MIXER=2` | decode +3% | 11-03 (E649) |
| Slot-copy switches | a long request interrupted by a second one decodes +28% | 11-02 (E637) |

## Ruled out

Measured and closed on this box: tensor parallel, DFlash2 on two cards, the second GPU as an expert cache (`--peer-device`), PCIe x16+x4, GPU and CPU overclocks, decode knobs on their own, the 11-06 kernel ideas that did not pay, and (11-09 – 11-13) more hardware queues for the engine, the draft model on the first card, newer GPU firmware against #267, and upstream's Foresight swap space (prefetching experts into extra VRAM slots: net +0.5 to −2.6% once a thread-placement trap was removed; the slots compete with the expert cache for the same VRAM, see [history](linux-history.md#foresight-swap-space-11-13-e803e820)). The list with reasons is in [`AGENTS.md`](../AGENTS.md) ("Do not retry"); the mistakes behind some of them are in [mechanisms.md](mechanisms.md).

## Open

- **Strata 0.2.12 (11-07) and 0.2.13 (11-09) are not evaluated yet.** Candidates for this box: per-stage hyper-connection rows (#3559) and a fix for a first-request hang with `--pipeline-windows 2` on two AMD cards (#5149).
- **Thread placement upstream:** with `STRATA_PIPED_CONCURRENT` off, every thread the host creates after pinning itself (stage, watchdog, the Foresight filler) shares the host's single CPU. Harmless while they idle; it cost a whole Foresight experiment series here. Not reported yet.
- Open upstream as drafts: [#5474](https://github.com/Niko1221/Strata/pull/5474), [#5475](https://github.com/Niko1221/Strata/pull/5475), [#5476](https://github.com/Niko1221/Strata/pull/5476) (11-06 kernel batch), [#5691](https://github.com/Niko1221/Strata/pull/5691) (VRAM calibration), [#5698](https://github.com/Niko1221/Strata/pull/5698) (encoder warm-up), [#5897](https://github.com/Niko1221/Strata/pull/5897) (picture encoder environment, for the one-queue fix).

## History

[linux-history.md](linux-history.md), newest first: lazy slots, 0211vx, decode fusions, the #267 picture stall and Foresight (11-07 – 11-13); the DP threshold (11-07); 0.2.11, MMQ activation reads and the kernel batch (11-06); 0.2.10 and the on-demand DP read (11-03 – 11-06); 0.2.8 → 0.2.9 (10-30 – 11-02); prompt speed by length, SH_STREAM / KVA, dense-weight trim (10-29); where the time goes, stock against tuned (E505); one card, helper and layer split. A dated list of every step is in [timeline.md](timeline.md).
