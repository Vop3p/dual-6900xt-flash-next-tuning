# Strata patches for 2x RX 6900 XT

[← README](../../README.md)

`0001-dp-ondemand-2x6900xt.patch` - one commit (`9b0e19d4` in the author's tree), MIT like the rest of `patches/`.

**Base:** Strata upstream PR [#5002](https://github.com/Niko1221/Strata/pull/5002) (data-parallel prompt read, `STRATA_DP_PREFILL`) plus
its two `dp-followups` commits (`STRATA_DP_PEER_RES`, DP with stage trim). Production runs it on v0.2.10 + the local patches
(`strata-0210dp-e6e76570`). `git apply --check` also passes on `rafatxf/dp-followups` at `b2b31f1d`; that combination was not built.

Every change is opt-in; with none of the switches set the engine behaves as the base.

| Switch | What it does | Measured here (E663–E676) |
|---|---|---|
| (always) `WeightTable::find` | the DP fallback looks only at the other table's own rows; before, a name neither table held recursed until SIGSEGV | the first DP read with stage trim crashed every time |
| `STRATA_DP_BATCH=1` | DP may start with `--batch` slots; the `STRATA_PIPED_CONCURRENT` read steps aside when the DP path takes the read (no slot decoding) | DP reached production's `--parallel 2` |
| `STRATA_DP_LAZY=1` | the DP foreign sessions live in the slots a DP read borrows (`Prefill::set_dp_room`), rebuilt at the start of each DP read | the 534 expert slots a card lost to resident sessions come back |
| `STRATA_DP_STAGE_W=N` | a ring of N per-layer slots; a foreign layer's rows (and the next N−1 layers') are `cudaMemcpyPeerAsync`'d on a side stream | N = 3: compute waited 0–1 ms per 128K read; N = 6 no change |
| `STRATA_DP_STAGE_MIN=<bytes>` | rows below this stay in place on the peer; `0` copies every row | 0: +4.4~5.9% (the small rows were stage trim's whole cost) |
| `STRATA_DP_MTP_ALL=1` | both paths' chunks reach the drafter in prompt order | tokens per window −4% → back to the layer-pipeline value |
| `STRATA_DP_STAGE_TIMING=1`, `STRATA_DP_TRACE=1` | diagnostics (copy/wait events; one line per DP decision) | - |

Production also sets `STRATA_DP_PEER_RES=0` (upstream switch, +4~6% here) and `--prefill 16384`. End-to-end:
prompt +8~10% (16K / 32K / 128K 1,858 / 2,094 / 2,425), decode unchanged, 12/12 - see
[docs/linux-history.md](../../docs/linux-history.md) and `data/linux-dp-0.2.10.csv`.

Limit: while a DP read runs, a request that arrives waits for it to finish.

## `0002-waitlist-0211-2x6900xt.patch` - the 11-06 kernel batch (production since 11-06 22:3x)

A plain `git diff` (apply with `git apply`, not `git am`) against the author's `prod-0211` tree at `4783921b`: Strata v0.2.11
merged into the local patch set *including* `0001` above (one conflict on the merge, both sides kept). Built as
`strata-0211wl2-1a996f63`, in production since 11-06 22:3x with `STRATA_HC_PERSIST_Q8=2` (E703/E704/E708).
Every change is opt-in.

| Switch | What it does | Measured here |
|---|---|---|
| `STRATA_F16_NOWIDEN=1` | the hyper-connection up projection and `attn_qkv` stay FP16 in the prompt path; the mixer and the GDN convolution read FP16 directly instead of a widened FP32 copy (`STRATA_F16_NOWIDEN_CHECK=N` / `_QKV_CHECK=N`: compare against the widening path for the first N calls) | bitwise equal (12/12 and 6/6 self-checks, E688/E688b); prompt 8K +1.3~2.7%, 32K +1.9~2.1% for the up projection alone |
| `STRATA_HC_PERSIST_Q8=2` (recommended; `=1` still works) | the verifier's persistent hc read (`STRATA_HC_PERSIST=1`) reads int8 copies of its weights, made once at start. `=2`: Q8_0's grid, one fp16 scale per 32 values (the grid upstream's `STRATA_HC_Q8` uses). `=1`: the older, coarser grid, down / inject one fp32 scale per (row, 128 columns), up one per 320-value row. A start-up check refuses copies whose relative error exceeds 2e-2 | decode +6.4% whole-run (E693b, `=1`), +8.5% with the rest of this patch (E703, `=1`); `=2` against `=1`: decode +0.3% (noise), self-check max relative difference 0.00497 vs 0.00705, top-10 overlap with a double reference −0.7 points from the unquantised read vs −1.3 for `=1` (upstream `STRATA_HC_Q8`: −0.4), KL within the chat-to-chat spread (E708); **not bitwise**; copies 360 / 280 MiB on the two cards (`=1`: 347 / 269), 641 MiB on one card |
| `STRATA_MMVQ_NW1=1` | dense decode GEMV (qkv / q / gate / shared expert) with T = 2–4 tokens uses a one-warp-per-row variant for inputs up to 4096 | kernel −6~42% at T = 2–4 (E698), bitwise |
| `STRATA_EXP_TABLE=1` | the decode expert kernels pick their layout per quant format (gate/up IQ2_S and IQ3_S → layout 8, down Q2_0 → layout 4, others unchanged) instead of one global `STRATA_EXP_MODE` | layer time −5~27% at G20T1 / G10T2 (E698/E699), bitwise; slower in the few-groups-many-tokens case (G6T3) |
| `STRATA_SWIGLU_Q8=1` | the existing fused SwiGLU + `quantize_mmq_q8_1` kernel is compiled and used on HIP as well (it was CUDA-only); `STRATA_SWIGLU_Q8_CHECK=N` compares bytes for the first N calls | 408/408 byte-identical (IQ4_NL and Q2_0 down, E701); estimated ≤+1% prompt (not measured alone) |
| `STRATA_PROMPT_ATTN_RDNA2=2` | **not used.** A dot2 score phase for the RDNA2 prompt attention: kernel −14% but its output error was 3e-3 against FP64 vs 2e-6 for mode 1 (E702), so it was rejected; the code is left in the diff, mode 1 is what production runs | - |

Together with upstream switches already in 0.2.8+ (`STRATA_ATTN_MERGE_V2 STRATA_FUSE_HITS STRATA_IQ_STAGE_TABLES STRATA_PLE_COMPACT
STRATA_PLE_COPY_STREAM`) and `--mtp-q4 head`, and `--vram-reserve-later-mib 844` (444 + 400 for the int8 copies), E703 measured on
this box: deterministic prompt 8K +4.3~4.5%, 32K +7.2~7.4%; decode whole-run +8.5% (three interpolated pairs +7.2 / +10.9 / +7.5%);
gate 12/12; 128K / 200K reads without OOM or stall. Cost: card 0 has ~430–450 MiB left after loading instead of 908 (its expert slots
do not shrink); on one card the 641 MiB of copies left too little for the draft head in one of two cold starts (E706), so on one card leave
`STRATA_HC_PERSIST_Q8` off or free VRAM first; E704's worst case (200K read + a picture + 32K concurrently, then two 120K reads at once, GPU vision on) ran 9/9
with 0 stalls and a VRAM peak of 16.3 GB without paging. See `docs/linux-history.md`.

## `0003-0211vx-2x6900xt.patch` - slots, hc int8-only, VRAM scheduler steps 1-3, elastic pictures (11-07 – 11-09)

`git diff 3076edaf d86d3ec6` in the author's tree: five commits on top of `0002` (`3076edaf` = the tree with `0002` applied). The production build
of 11-09 (`strata-0211vx-006a704b`) was made from an uncommitted version of the same changes; `0004` below is based on these commits. Every
change is opt-in.

| Switch | What it does | Measured here |
|---|---|---|
| `STRATA_SLOT_LAZY=1` | with `--parallel 2 --batch-mtp`, the slot sessions live in a fixed region at the head of each card's expert cache and borrow it only while a slot is in use (the coldest experts move out, ~20 ms; given back after the next single request, ~144 ms) | single-request decode −4.7% per window (3/3), gate 12/12, 160-request concurrent stress 0 stalls (E717) |
| `STRATA_HC_I8ONLY=1` | with `STRATA_HC_PERSIST_Q8`, keep only the int8 copies of the persistent hc read (the FP16 originals are dropped) | expert slots +293 / +205, −3.2% per window, decode bitwise equal to `HC_PERSIST_Q8` (E719, E743) |
| `STRATA_VRAM_LEDGER=1`, `STRATA_VRAM_CALIB=1` (`STRATA_VRAM_CALIB_MARGIN_MIB`, default 192, or `tight`/`normal`/`safe`) | a ledger of every VRAM allocation; the calibration measures what each card allocates after its expert cache was sized and keeps exactly that plus a margin free at the next start (replaces `--vram-reserve-mib` / `--vram-reserve-later-mib` and the fixed late terms; one file per binary + arguments + `STRATA_*`) | slots 7003 / 5723 against 6613 / 5439 with fixed reserves (E724, E739); upstream draft [#5691](https://github.com/Niko1221/Strata/pull/5691) |
| (default) DP staging borrow, VMM per device | the DP read's staging rows borrow the prompt path's lent slots; VMM regions are reserved on the device that maps them (`STRATA_VMM_TLB_FLUSH` for the amdgpu remap issue, TheRock#8744) | the 534 slots lost to DP staging come back; no write corruption after remaps (E722, E723, E730j) |
| `"vram_elastic": true` (run config) + elastic picture reader | the picture encoder borrows VRAM from the expert cache only while a picture is read, on the card that holds it, and gives it back; `--no-warmup` skips the encoder warm-up | production config with pictures: −5.6% per window, tokens/ms +6.6%, slots +410 / +1160 (the resident encoder took ~1.9 GiB, E739); the first picture after 120 s idle 5.6 s instead of ~2 s |
| `STRATA_DP_YIELD=2` (`STRATA_DP_YIELD_SMALL=<tokens>`) | a DP prompt read can stop at any chunk boundary to give way (to a picture request) and go on from there; the rest is read with the same chunk plan | stopped/given way/resumed bitwise equal to an uninterrupted read (E733b) |

## `0004-0211fz-2x6900xt.patch` - decode fusions and calibration fixes (production since 11-11 22:3x)

A plain diff against `d86d3ec6` (the tree after `0003`), applied with `git apply`; built as `strata-0211fz-72bb0be6`. Every change is opt-in
except the DP fix and the VMM placement check.

| Switch | What it does | Measured here |
|---|---|---|
| `STRATA_ROUTE_BELL=1`, `STRATA_HCP_Q81=1`, `STRATA_FUSE_WAIT=2`, `STRATA_FETCH_REBASE=1`, `STRATA_GU_SWIGLU=1`, `STRATA_GDN_Q81=1` | six decode fusions: the router writes the doorbell itself, the hc read quantises its own input, one launch for the plan wait and copy, the expert pointers rebased in the copy launch, gate/up with SwiGLU, the GDN projections on q8_1 | graph nodes per window 1056 → 865; −1.3% per window over `0003` in production (three pairs, E772), tokens/ms flat; byte-identical output with fixed routing; parity tests `route_bell_parity`, `fetch_rebase_parity`, `hc_persist_parity` |
| (default) DP refused block | a DP read whose block is refused no longer reads the head twice (the GDN state was consumed twice) | - |
| (default) `STRATA_VMM_PLACE_CHECK` | after mapping, checks that every chunk of a card's region is physically on that card and remakes misplaced ones (seen: card-0 chunks intermittently on card 1, E769) | 0 placement warnings in production runs |
| (default) calibration robustness | measurement-only switches stay out of the key; a new config starts from the binary's last measurement; implausible measurements are not written or used | - |
| opt-in, off in production | `STRATA_REFILL_ASYNC`, `STRATA_SKIP_WAITB`, `STRATA_SH_Q81` (closed), `STRATA_DUMMY_AT` (measurement) | - |

Production also runs the picture encoder with one hardware queue (`GPU_MAX_HW_QUEUES=1` in a wrapper around `strata-vision`): see
[docs/linux-history.md](../../docs/linux-history.md) (11-12). Upstream draft [#5897](https://github.com/Niko1221/Strata/pull/5897).

## `0005-0217-2x6900xt.patch` - the local stack on v0.2.17 (production since 11-21 21:2x)

A plain diff against upstream `v0.2.17` (`12d491da4`), applied with `git apply`; built as `strata-0217-8f96cfb1`. It is `0001`–`0004`
ported to 0.2.17 (0.2.16 dropped MMQ, so the expert path is upstream's int8 one) plus three local additions. The same tree, with its
19 commits, is the branch [`Vop3p/Strata:prod/0217i8`](https://github.com/Vop3p/Strata/tree/prod/0217i8) up to the commit before the last.

| Switch | What it does | Measured here |
|---|---|---|
| everything in `0001`–`0004` | as above; `STRATA_SWIGLU_Q8` is gone (it only fed MMQ) | - |
| `STRATA_I8_DEFER=1` | the int8 expert path waits for its tile records only where it reads them (upstream draft [#6532](https://github.com/Niko1221/Strata/pull/6532), since folded into main) | part of E897 below |
| `STRATA_I8B_VAR=5` | a variant of the int8 tile-8 expert kernel with the activation read through the scalar unit (E891) | part of E897 below |
| `--no-warmup` for the own picture tower | actually skips the GPU warm-up encode | first picture after load no longer pays it |

Production also sets `STRATA_NORM_ROPE=1` (upstream switch) and, since 11-22, a re-tuned rocBLAS table for the FP16 prompt GEMMs
(E907b, 176 rows; prompt reading at 32K / 98K / 128K −3.5~4.4% time). The table is a data file next to the engine, not in this patch.
Against `0004` (E897): prompt 1K +3~5%, 8K +1.5%, 32K equal, decode per step not slower, 128K 2,742 tok/s, picture OCR 18/21,
12/12 on the sanity gate.

## `0006-0217i8-2x6900xt.patch` - dense prompt GEMMs as W8A8 int8 (production since 11-29 12:3x)

A plain diff against the tree after `0005`; built as `strata-0217i8-e9d69da0`; the tip of
[`prod/0217i8`](https://github.com/Vop3p/Strata/tree/prod/0217i8). The int8 product kernel is adapted from
[unixyo/rdna2-diffusion-sage-hip](https://github.com/unixyo/rdna2-diffusion-sage-hip) (MIT; its licence travels with the patch as
`engine/src/prefill/LICENSE.unixyo-int8-gemm`). All of it is opt-in and only runs on the FP16 prompt path (`STRATA_HIP_PROMPT_F16=1`).
The same change on upstream main is draft [#7519](https://github.com/Niko1221/Strata/pull/7519).

| Switch | What it does | Measured here |
|---|---|---|
| `STRATA_DENSE_I8=1` | the dense prompt projections (attention, GDN, shared experts, hc down/up) as W8A8 int8 on `v_dot4`: per-row weight and per-token activation scales, the weight quantized in place in the FP16 dequant scratch, a 128x128 tile with 8x8 register blocks | the GEMM itself 1.6-1.9x the tuned rocBLAS FP16 table (63-80 TOPS) |
| `STRATA_DENSE_I8_ROT=1`, `STRATA_DENSE_I8_ROT64=1` | both operands rotated by normalized Hadamard blocks of 128 (64 for K = 320) along K before quantizing | plain W8A8 roughly doubled KL; rotated, KL is within the protocol's ±0.01 of FP16 |
| `STRATA_DENSE_I8_QV2=1` | the rotated quantizer with one row per wave, the Hadamard block in registers | 2.3x the block version, byte-identical |
| `STRATA_DENSE_I8_F32O=1` | a product that would be widened writes the FP16-rounded value as FP32 itself (no `widen_rows_f16`) | byte-identical logprobs (E956) |
| `STRATA_DENSE_I8_UPMIX=1` | the hc up projection maps its tile columns to 32 dims x 4 streams and runs `gr_mix_r` in the epilogue, so `gated` is never written | byte-identical logprobs (E957) |

Against `0005`, production 256k config, same binary, two pairs (E958): prompt 4K +7.3/+7.5%, 16K +11.6/+12.3%, 32K +14.7/+14.5%,
128K +18.0/+18.1% (2,743 → 3,236 tok/s); decode within noise; 12/12; 0 stalls. KL 0.0330 vs 0.0382 for the FP16 path (fixed slots,
8 chats, 4,067 positions; the protocol cannot tell them apart). The UD-Q4_K_XL slot passed the same gate on this build.

## `0007-0217i8r-2x6900xt.patch` - the two-card prompt read shares each card's RoPE table (production since 11-30 10:3x)

A plain diff against the tree after `0006` (two commits, `engine/src/program/generate.cpp` only); built as `strata-0217i8r-a404e076`;
the tip of [`prod/0217i8r`](https://github.com/Vop3p/Strata/tree/prod/0217i8r). Opt-in; it only acts with `STRATA_DP_LAZY=1`.

| Switch | What it does | Measured here |
|---|---|---|
| `STRATA_DP_ROOM_ROPE_SHARE=1` | with `STRATA_DP_LAZY=1`, each two-card prompt read lays out the other card's session in borrowed slots (`session_init` → `qsa_state_init`). Without a shared table that rebuilt two 262K-position RoPE tables in float64 on the host, ~215 ms each, one card after the other, on every read; now the session takes the card's main RoPE table (`rope_from`, as the lazy slot sessions already did) | of the ~2 s fixed cost per two-card read, 0.59 s was this (E966); prompt 16K +8.5% / +9.9%, 32K +4.5% / +5.3%, 128K +1.1% / +1.6%, 4K unchanged (production 256k json, same binary off/on, two pairs, E970); generated text byte-identical with a fixed-slot recipe (E967b/c) |
| (same switch) | frees the previous read's pinned staging buffers (`cudaFreeHost`) and QSA state array once the new session is built; they were leaked on every two-card read (12 pinned buffers per card) | the engine log prints the freed count for the first two reads |

Standard benchmark on this build: two cards 4K / 16K 1,395 / 2,623 tok/s (run `cbaab89f` in [`bench/results/e970/`](../../bench/results/e970/), upstream #7543).

## `0008-0217dec-2x6900xt.patch` - decode batch: mode 9 expert kernels, fused GDN pre-step, lookup-run windows (production since 12-02 01:5x)

A plain diff against the tree after `0007` (two commits); built as `strata-0217dec-10260374`; the tip of
[`prod/0217dec`](https://github.com/Vop3p/Strata/tree/prod/0217dec). Everything is opt-in; without the switches the build behaves as 0007.

| Switch | What it does | Measured here |
|---|---|---|
| `STRATA_EXP_TABLE=4` (was `1`) | every expert format that has a mode 9 kernel uses it: the gate/up and down kernels reduce with DPP / `permlanex16` instead of LDS shuffles, in the same order as `warp_sum` (xor 16 → 1), and negate IQ signs with three ops | `native_expert_bench` layers 0 / 1 / 2 / 17, G/T 20/1, 10/2, 4/5, 64/2, 64/1: bitwise equal, 0 differing; gate/up −7~24% per kernel (IQ3_S −12~19%, IQ2_S −7~13%, IQ3_XXS −17~24%), IQ4_NL down flat (E976 / E980) |
| `STRATA_GDN_FUSE_PRE=2` | `gdn_pre_step_norm_kernel`: the GDN pre-step (q/k conv + norm) in one launch for windows of T ≤ 8 (HIP, `SIDE_MIXER=2`, `GDN_Q81=1`) | `gdn_parity` section 5b compares T = 1..8 against the separate calls with `memcmp`: bitwise (E977) |
| (config) `--lookup-max-t 8` | with a layer split the lookup draft windows were capped at 5 tokens; now up to 8 (sizes 1, 2, 3, 4, 5, 8, each only if its graph fits) | edit-style replies +9~10%, real requests flat (E975 / E979) |
| (config) `STRATA_PIPELINE_LOOKUP_RUN=1` (already in the tree) | after a fully accepted lookup window the pipeline proposes the next lookup window right away instead of waiting for the MTP draft chain | edit-style replies +19% on top of lookup 8 (E983); no confirm line, the count prints with `STRATA_DECODE_TIMING` |
| (off) `STRATA_PA_DOT4`, `STRATA_I8_RDNA2_SINGLE`, `STRATA_PL_LOOKUP_STREAK`, `STRATA_MTP_PREFILL_TAIL`, `STRATA_STAGE_STAMPS` | research switches, dormant without the env: an int8 prompt-attention variant (less accurate than production, not used), a single-variant int8 expert path, a lookup streak, the draft layer run during the prompt tail (not bitwise, not used), per-stage timestamps | not used in production |

The kernel pair alone, same binary off/on, four pairs (E981): −2.0% per verify window (20.38 → 19.97 ms), edit load +1.7%, texts identical.
The production build against the 11-30 build `0217i8r`, interleaved O N N O, parallel 1, no pictures (E996): four edit tasks summed
142.5 → 187.7 tok/s (**+31.7%**, both pairs), 24 replayed real requests +1.6% (pairs +2.7 / +0.5%), plain generation ~+1%,
prompt reading flat (7 long prompts 68.5 → 68.7 s). With a reproducible recipe (fixed slots, temperature 0) the new binary differs
from production no more than production differs from itself across two runs (E995a). Standard benchmark on the production json:
12/12, 0 stalls, prompt 4K / 16K 1,384 / 2,605, 128K 3,284 tok/s ([`bench/results/e995/`](../../bench/results/e995/)).

## `0009-q4dec-qwen4-2x6900xt.patch` - Qwen4-35B-A3B (q4_lite) on the production tree (the machine's Qwen4 slot since 12-04 09:45)

A plain diff against the tree after `0008`; built with `-DSTRATA_GEOMETRY=q4_lite` as `strata-q4dec-b2021eac`; the tip of
[`prod/q4dec`](https://github.com/Vop3p/Strata/tree/prod/q4dec). A `-DSTRATA_GEOMETRY=flash_next` build of this tree gives logits
byte-identical to 0008's production build (fixed-slot KL protocol, 4,067 positions). How to convert the model and run it:
[docs/qwen4-35b.md](../../docs/qwen4-35b.md); the engine config: [`configs/qwen4-35b.json`](configs/qwen4-35b.json).

| Change | What it does | Measured here |
|---|---|---|
| port of upstream PR [#7774](https://github.com/Niko1221/Strata/pull/7774) (saatvik-viniak) | the q4_lite geometry (Qwen4-35B-A3B: 2048 hidden, 40 layers, 16:2 heads, hc_lr 256, 256 experts top 8), the GGUF reader's MTP-trunk subtraction, `nextn_predict_layers` for every family, the QSA group size derived, and the conversion tools `qwen4_split_gguf.py`, `iq_pack.py`, `mtp_qwen4_rt.py` | decode 72 → 149 tok/s at 4K with this machine's switches and the drafter (E1000–E1004) |
| cherry-pick of upstream `dceb034d5` (#6582) | the MTP drafter reads native GGUF experts (the Qwen4 sidecar is Q8_0) | without it the drafter loads but proposes nothing: 0 drafts, decode 78 instead of 141 |
| `STRATA_HC_PERSIST` up projection follows hc_lr (bf16 and both int8 copies) | hc_lr 320 was hardcoded; on q4_lite (256) the read ran past the row: `HSA_STATUS_ERROR_MEMORY_FAULT` | gfx1030 `.text` byte-identical on Flash-Next; upstream #7854 / #5475 |
| `STRATA_PROMPT_ATTN_RDNA2` per-cell weights follow G | 12 heads per KV head was hardcoded; G = 8 did not compile | gfx1030 `.text` byte-identical on Flash-Next; upstream #3381 |
| qwen4 tokenizer in `strata_tokenizer.py` | the qwen35 pre-split plus `ignore_merges` | 15 of 16 test strings tokenized as llama.cpp does (the 16th is `<think>`, a special token on purpose) |
| `STRATA_I8_Q4K_DOWN=1` (opt-in) | Q4_K as a down format on the int8 expert kernels (UD-IQ4_XS: IQ4_XS gate/up + Q4_K down); without it those layers take the FP16 path. Same change as upstream [#7617](https://github.com/Niko1221/Strata/pull/7617), which turns it on by default | one expert layer 4.7–6.2x faster; prompt 4K / 8K / 32K +72 / +69 / +12%; mean NLL of 4,042 teacher-forced tokens 4.338 → 4.305 (no measurable loss) |

The 0.2.17-based server in this tree does not know the `{% generation %}` tags in Qwen4's chat template; remove the two tags
(the rendered text is identical).

## `0010-q4dec-pleq8-qwen4-2x6900xt.patch` - Qwen4 production since 12-16: SSD conversation tier, Q8_0 PLE table upload, data-parallel K/V fix

A plain diff against the tree after `0009`; the tip of [`Vop3p/Strata:prod/q4dec-pleq8`](https://github.com/Vop3p/Strata/tree/prod/q4dec-pleq8).
It adds the persistent SSD conversation tier on a layer split (idle / stop writes), the concurrent-read chunk and WGP switches,
slot RoPE sharing, the pipelined-window graph fix, the compact upload of a Q8_0 PLE table, and `STRATA_DP_KV_RESET`
(after a data-parallel read each owner evicts the K/V blocks the other card read; without it 12-15 of 30 16K retrieval prompts
answered wrong, with `=2` 0 of 30, read speed unchanged). All opt-in. Numbers: [`docs/qwen4-35b.md`](../../docs/qwen4-35b.md).

## `0011-q4dec-dppeer-qwen4-2x6900xt.patch` - Qwen4 production since 12-17: draft-layer prompt K/V batched on both cards of a data-parallel read

A plain diff against the tree after `0010`; the tip of [`Vop3p/Strata:prod/q4dec-dppeer`](https://github.com/Vop3p/Strata/tree/prod/q4dec-dppeer)
(two commits: the 12-16 evening build, then the 12-17 one). Built with `-DSTRATA_GEOMETRY=q4_lite -DSTRATA_I8_FOLD=ON`.
Numbers: [`docs/qwen4-35b.md`](../../docs/qwen4-35b.md).

| Change | What it does | Measured here |
|---|---|---|
| ports of upstream [#8738](https://github.com/Niko1221/Strata/pull/8738) (lucasezer), [#9914](https://github.com/Niko1221/Strata/pull/9914) / [#9921](https://github.com/Niko1221/Strata/pull/9921) (ibbobud) | int8 prompt-expert kernels for i-quant, Q3_K and Q2_K down layers | with a Q4_K_S quant every expert layer of the prompt read runs on int8 kernels |
| `STRATA_I8_KQ_TILE8=1`, build option `STRATA_I8_FOLD` | tile 8 for K-quant layers; the integer sub-block scale folded into the float base | part of the 12-16 evening build (16K read 3,880 -> 4,402) |
| `STRATA_MTP_PREFILL_WIDE=128` | the draft layer's own prompt pass in wide groups on the int8 tile kernels | target logits byte-identical; drafts differ |
| `STRATA_SPLIT_RING_DP=192` | a deeper streamed ring for the data-parallel read's chunks of 8,192 tokens and more | removes a wait on copies; logits byte-identical |
| `STRATA_SPLIT_MTP_BATCH=2` + `STRATA_DP_MTP_PEER=1` | upstream's batched draft-layer K/V ("E-9") beside the data-parallel read: each card builds the K/V of its own chunks; the card without the drafter works from copies of the drafter's ten tensors (18.7 MiB) and sends the rows over in batches of 4,096 | reads 32K +8.0%, 128K +0.8%, 16K / 32K before a generation +6.3%; target logits byte-identical; drafts accepted 82.7-83.2% against 83.2-83.3% |
| `STRATA_SPLIT_MTP_BATCH=3` | the same batched K/V for a read beside decoding slots, after reserving its buffers | stable, no gain measured (those chunks are 256-512 rows); not used |

All opt-in.

## `0012-q4dec-pa8-qwen4-2x6900xt.patch` - Qwen4 production since 12-18: upstream PR #10118's prompt attention at FP32-level error

One commit on top of `0011`; the tip of [`Vop3p/Strata:prod/q4dec-pa8`](https://github.com/Vop3p/Strata/tree/prod/q4dec-pa8).
Same build options as `0011`. Numbers: [`docs/qwen4-35b.md`](../../docs/qwen4-35b.md).

| `STRATA_PROMPT_ATTN_RDNA2` | What it does | Measured here |
|---|---|---|
| `3` | [#10118](https://github.com/Niko1221/Strata/pull/10118)'s kernel unchanged: one wave per (query, KV head), one cache cell per lane, FP16 q, p and v | 3.0x the mode-1 kernel; unit error 2.0e-3 against FP64 |
| `4`, `6`, `7` | int16 q on `v_dot2_i32_i16`; V scale folded into p; p x scale as FP16 high + remainder | steps toward `8`; unit error 1e-3 / 5e-4 / 4e-4 |
| `8` | `7` with q as two int16 parts | unit error 4.4e-6 to 6.7e-6 (passes main's parity bounds), kernel 1.8x mode 1; prompt +4.6% / +6.8% / +8.1% at 4K / 16K / 32K; NLL same tier |
| `9` | `6` with q as two int16 parts | spills registers; not used |

All opt-in; unset, the default path is unchanged. The int16 q gets a buffer of its own in the QSA prompt set.

## `0013-q4dec-batch-qwen4-2x6900xt.patch` - Qwen4 production since 12-18 night: spare slots on the main card, fused hyper-connection read, dense int8 split-K

One commit on top of `0012`; the tip of [`Vop3p/Strata:prod/q4dec-batch`](https://github.com/Vop3p/Strata/tree/prod/q4dec-batch).
Same build options as `0011`. Numbers: [`docs/qwen4-35b.md`](../../docs/qwen4-35b.md).

| Switch | What it does | Measured here |
|---|---|---|
| `STRATA_MAIN_CACHE_PAD=1` | a layer split's main card gets the stage cards' spare-slot rule, so a prompt read up to about 8K lends no resident expert and nothing is refilled before the first token | text identical; 4K +21%, 8K +20%, 32K +5% |
| `STRATA_HC_QF=1` | the hyper-connection read's norm writes the down projection's int8 activations and runs the inject projection | 4K +9.4%, 32K +1.7%, 128K +2.0%; inject differs in the FP16 last bit, NLL inside the noise floor |
| `STRATA_DENSE_I8_SPLITK=1` | split-K for narrow dense int8 prompt products, int32 sums | bit-identical; with QV3 32K +3.3%, 128K +3.8% |
| `STRATA_DENSE_I8_QV3=1` | the rotated activation quantization reads each row once | bit-identical to v2 |
| `STRATA_LOAN_TRACE`, `STRATA_REFILL_VERIFY`, `STRATA_DENSE_I8_TIMING` | diagnostics: the prompt loan by part, a check of every resident slot after the refill, kernel timing | not for production |
| `STRATA_DP_MIN_LAST` | a shorter last chunk for the data-parallel read (with `STRATA_DP_MTP_PEER=1`) | 4K -21%, 8K -2 to -3%; not used |

All opt-in; unset, the default path is unchanged.

## `0014-q4dec-parkidle-qwen4-2x6900xt.patch` - Qwen4 production since 12-19: data-parallel head window and loan step, checkpoint at restore, idle park

One commit on top of `0013`; the tip of [`Vop3p/Strata:prod/q4dec-parkidle`](https://github.com/Vop3p/Strata/tree/prod/q4dec-parkidle).
Same build options as `0011`. Numbers: [`docs/qwen4-35b.md`](../../docs/qwen4-35b.md).

| Switch | What it does | Measured here |
|---|---|---|
| `STRATA_DP_HEAD_WIN=1` | a data-parallel part's 1-3 token alignment head is read through the verify windows, not as a pipelined chunk | 16K -5.6%, 32K -3.0%; head ~200 -> ~14 ms; NLL same tier |
| `STRATA_DP_LOAN_STEP=1` | a data-parallel read lends its plan's chunk size, not `--prefill`'s | 16K -6%, bit-identical; loan 6.9 -> 4.8 GB a card |
| `STRATA_CKPT_AT_RESTORE=1` | checkpoint the restore point of a parked or SSD conversation | a turn branching back 11K: 6.7 -> 3.1 s (with `--prompt-cache-spread`) |
| `STRATA_PARK_IDLE_MS=N` | park the live conversation after N ms idle; the next switching request skips its park | switch/continue first token -82 to -190 ms at 27K, texts identical; a request arriving mid-park waits for it |
| `STRATA_SPILL_READ_PAR=1` | read a spilled conversation's per-stage parts at the same time | not used in production |
| `STRATA_CACHE_FORK_TRACE` | diagnostic: where a prompt leaves the live conversation | not for production |
| `STRATA_DP_MIN_LAST` | now refused unless `STRATA_DP_MIN_LAST_UNSAFE=1`: a last chunk under 4,224 tokens gave non-finite logits | do not use |

All opt-in; unset, the default path is unchanged.

## `0015-a2fn-flash-next-2x6900xt.patch` - Flash-Next production since 12-20 (and the Qwen4 tree's later switches)

One commit on top of `0014`; the tip of [`Vop3p/Strata:prod/a2fn`](https://github.com/Vop3p/Strata/tree/prod/a2fn) (it also carries `prod/q4dec-readpool`'s SSD read-back switches). Build as `0011`, and for Flash-Next add `-DSTRATA_GEOMETRY=flash_next -DSTRATA_I8_FOLD=ON`. Numbers: [`docs/linux-dual-6900xt.md`](../../docs/linux-dual-6900xt.md).

| Switch | What it does | Measured here |
|---|---|---|
| `STRATA_SPILL_READ_GAIN` / `_READ_POOL` (+ `_READ_NOZERO`, `_READ_AHEAD`) | read a conversation back from the SSD tier only when that beats re-reading it; read into the park pools' resident memory | Qwen4 128K restart first token ~2.1 → 1.15 s |
| `STRATA_LOAN_FIT=1` | the K/V staging pool and the data-parallel foreign session sized for the read's end, not `--max-context` | Qwen4 first token 16K −3.4%, 32K −3.0%, bit-identical |
| `STRATA_FP16_LAZY=1` | the FP16 expert path's buffers stay out of the prompt loan | **do not enable (off here since 12-22)**: with little free VRAM the late allocation fails and the engine exits (16 crashes in production) |
| `STRATA_DENSE_I8_QV3` (any K % 128) | the one-read rotated activation quantization now covers Flash-Next's K 2,560 / 6,144 / 10,240 / 640 | bitwise to v2 |
| `STRATA_PROMPT_ATTN_RDNA2=10` | mode 8 with q's low part as one int8 digit on `v_dot4` | single kernel −18%, read +1.1–1.9%; not bitwise; not enabled |
| `STRATA_PF_HC_REGION_SKEW` / `_AT` / `_HOLD` | placement experiments and a diagnostic | not used |

All opt-in; unset, the default path is unchanged.

## `0016-a2fn-fit-flash-next-2x6900xt.patch` - Flash-Next production since 12-20 afternoon

> **12-22:** build from the branch, not from this patch alone. [`54bb609ef`](https://github.com/Vop3p/Strata/commit/54bb609ef) on `prod/a2fn-fit` fixes a first-request hang and two prompt-loan bugs that this patch still has.

One diff on top of `0015` (the nine commits of [`Vop3p/Strata:prod/a2fn-fit`](https://github.com/Vop3p/Strata/tree/prod/a2fn-fit) squashed; the branch is `prod/a2fn` + those commits). Build as `0015`. Numbers: [`docs/linux-dual-6900xt.md`](../../docs/linux-dual-6900xt.md).

| Switch | What it does | Measured here |
|---|---|---|
| `STRATA_SLOT_LAZY_FIT=1` (with `STRATA_SLOT_LAZY`) | concurrent slot sessions borrow only the expert-cache slots their written cells reach (rounded up to 4,096 cells, grown in place), not the full `--kv-resident` region; the release refills only the slots moved | two 8K requests at once: 936 → 278–332 slots moved, release 138 → 41–66 ms, the request that carries on resumes 85–105 ms sooner; concurrent batch throughput +3–8%; 0 differing slots (E1263); **on in production** |
| `STRATA_COPY_ARBITER=1` | background host → VRAM refills one expert at a time, yielding to an announced foreground copy | single test: a 256 MiB foreground copy waits +0.31 ms instead of +19.4 ms; whole model: correct, but the request right after is ~190 ms slower because the deferred experts are the ones it needs (E1262); not enabled |
| `STRATA_HIP_MMVQ_IL=1` / `=1030` | upstream `dee27396e`'s interleaved GEMV on HIP Wave32, with rows-per-warp tables measured on an RX 6900 XT (`=1030`) | edit-style decode +1.7%, texts identical (E1260); plain text no difference; not enabled |
| `STRATA_MTP_TRIM_TAIL=1` | skip uploading a draft pack's unused trailing `token_embd` / `output` tables | built, not measured (Flash-Next's draft pack has no such tables; for Qwen4 a trimmed pack is used instead) |

Also `tests/hip/session_composition` (what a slot session holds per cell) and `tests/hip/copy_arbiter_bench`. All opt-in; unset, the default path is unchanged.


## `0017-v0236-migration-2x6900xt.patch` - both engines on upstream 0.2.36 (never in production, superseded by 0018)

One diff against upstream tag `v0.2.36` (the 99 commits of [`Vop3p/Strata:prod/v0236`](https://github.com/Vop3p/Strata/tree/prod/v0236): the production patches replayed onto 0.2.36, plus the fixes the replay needed; local build scripts dropped). Build with `-DSTRATA_GEOMETRY=flash_next` or `q4_lite` for gfx1030. Numbers: [`docs/linux-dual-6900xt.md`](../../docs/linux-dual-6900xt.md), [`docs/qwen4-35b.md`](../../docs/qwen4-35b.md).

| Switch | What it does | Measured here |
|---|---|---|
| `STRATA_HIP_DYNAMIC_QUEUES=1` | starts HIP with dynamic hardware queues, as before 0.2.36 | without it the two-card DP read loses 11–19% (card 1's copies and kernels share one queue); **needed** |
| `STRATA_RDNA2_PERF=0` (Flash-Next) | keeps 0.2.36's RDNA2 preset off | with the preset Flash-Next's NLL is +0.108; off, byte-identical to production; the preset makes no speed difference here |
| `STRATA_REFILL_KC_STREAM=1` | the old per-copy-synced refill after a read (default now: copies on stream 0, no per-copy sync) | the synced refill cost Flash-Next 6% of prompt speed at 32K; for comparison only |
| `STRATA_HCP_CSGPR=1` | the persistent hyper-connection kernel's last stage reads its weights through scalar registers | Qwen4 decode +1.3–1.6%, byte-identical (E1269f); Flash-Next unchanged; on in the migration json |

All other switches as in `0005`–`0016`; unset, the default path is unchanged.


## `0018-v0238-production-2x6900xt.patch` - both production engines on upstream 0.2.38 (Qwen4 since 12-22, Flash-Next since 12-23)

One diff against upstream tag `v0.2.38` = the tree of [`Vop3p/Strata:prod/v0238`](https://github.com/Vop3p/Strata/tree/prod/v0238) (local build scripts dropped). `git apply` on a clean `v0.2.38` gives exactly that tree. Build with `-DSTRATA_GEOMETRY=flash_next` or `q4_lite` for gfx1030. Numbers: [`docs/linux-dual-6900xt.md`](../../docs/linux-dual-6900xt.md), [`docs/qwen4-35b.md`](../../docs/qwen4-35b.md). Production json files: [`configs/`](configs/).

| Setting or change | What it does | Measured here |
|---|---|---|
| `STRATA_GFX103_DEFAULTS=0` | keeps the gfx103x default set that came with 0.2.37 off | with it on, Qwen4 decode was 3 to 5% slower |
| `STRATA_HIP_VMM=1` | turns HIP virtual memory back on (off by default since 0.2.37) | without it `--vram-elastic` turns itself off |
| `STRATA_DENSE_I8_ROT_BLOCK=512`, `STRATA_DENSE_I8_ROT_BLOCK_K=8192:128` (Qwen4) | block size of the rotation before the int8 dense GEMMs | prompt -1%, NLL +0.005 against FP16 instead of +0.034 |
| residency table on its own stream | the first upload no longer waits behind a decode window | first-request hang, forced: 3 of 5 before, 0 of 5 after; [#11025](https://github.com/Niko1221/Strata/pull/11025) |
| `STRATA_LOAN_FIT` fixes | a kept loan must reach the next segment's end; the table is uploaded after a loan is returned | Qwen4: 4 of 4 failing requests before, 0 of 6 after |
| `STRATA_SLOT_LAZY` and the K/V counters | the new counters are not read from idle slots, whose memory holds expert weights | log only: no more false `OVERFLOW` lines |

`STRATA_HIP_DYNAMIC_QUEUES=1` and `STRATA_RDNA2_PERF=0` as in `0017`. Correction to `0017`: the +0.108 NLL of the RDNA2 preset came from 8 chats, which later proved too few for Flash-Next. The preset stays off because it brought no speed here.

**rocBLAS tables** ([`rocblas-tables/`](rocblas-tables/)): the two tables production uses, only for rocBLAS `5.6.0.8d1ae90e` (ROCm 10.0). Rename each to `gfx1030-rocblas-5.6.0.8d1ae90e.txt` in a folder of its own and point `STRATA_ROCBLAS_TUNING` at that folder.

## `0020-v0242-smaller-gfx1030-cards.patch` - both production engines on upstream 0.2.42 (since 12-25), and smaller gfx1030 cards

One diff against upstream tag `v0.2.42` = the tree of [`Vop3p/Strata:prod/v0242`](https://github.com/Vop3p/Strata/tree/prod/v0242). `git apply` on a clean `v0.2.42` gives exactly that tree. It replaces `0018`, not on top of it. `0018` can answer a long prompt with HTTP 400 when it arrives about a second after a picture; this one is fixed. Same build options and the same [`configs/`](configs/) as `0018`. Numbers and limits: [`docs/linux-dual-6900xt.md`](../../docs/linux-dual-6900xt.md).

- **V620, W6800, RX 6800, RX 6800 XT:** use this one. With `STRATA_HC_PERSIST_Q8=2` it splits reads that do not fit the card, and `STRATA_HC_I8ONLY=1` falls back to the BF16 weights instead of ending the engine. Tested only on RX 6900 XT with compute units masked.
- **`STRATA_SIDE_MIXER=2` in the configs is an RX 6900 XT setting.** Here it makes Qwen4 decode 2.3 to 3.2% faster; on 2x V620 it was [slower](https://github.com/Niko1221/Strata/issues/10117), so try `0` there.
- `hc_persist_parity --slices` compares a split read with a whole one on your card, without a model.

**No patch 0019.** Tensor-parallel decode for a single Qwen4 request was here on 12-23 and was withdrawn on 12-24: slower in total on real agent sessions. The code is on [`prod/v0238-tp`](https://github.com/Vop3p/Strata/tree/prod/v0238-tp) (half heads, weight slices and exchange kernels from [nicejunjie/Strata-rdna3](https://github.com/nicejunjie/Strata-rdna3), MIT); results in [`docs/qwen4-35b.md`](../../docs/qwen4-35b.md).

## `0023-dense-i8-weight-row-stride.patch` - Qwen4 production since 12-30: the int8 weight rows of the dense W8A8 products at an odd multiple of 128 bytes

On top of `0020` (24 lines in `engine/src/prefill/dense_i8.cu` and `.h`); `0020` + `0023` = [`Vop3p/Strata:prod/v0242`](https://github.com/Vop3p/Strata/tree/prod/v0242) at `a96ea6a6d`. Off by default: `STRATA_DENSE_I8_WPAD=1`, set in [`configs/qwen4-35b.json`](configs/qwen4-35b.json).

- **What it does:** the dense product quantized the FP16 weight in place, which left the int8 rows 2K bytes apart. On gfx1030, when many waves read many rows at the same column, the read gets slower with every factor of 2 in (row stride / 128 bytes), and 2K is the worst case for every K here. With the switch the int8 rows go to a side buffer whose row stride is the next odd multiple of 128 bytes. Same int8 values and scales, so the product is the same bit for bit.
- **Measured (E1475, same binary, off / on / off / on):** Qwen4 prompt +3.9% at 4K, +1.6% at 16K, +2.0% at 32K, +1.5% at 128K; the text of the 8 requests is identical in all four runs and decode is unchanged. Runs: [`data/qwen4-35b-dense-i8-wpad-e1475.csv`](../../data/qwen4-35b-dense-i8-wpad-e1475.csv).
- **Flash-Next:** the same switch moved prompt speed by less than 0.2% (two pairs), so its config does not set it. We have not looked into why.
- The kernel alone gained 28 to 44% at K = 2048 / 4096 / 6144 with rows 16 bytes further apart (E1474); the whole model gains far less. We did not measure these products' share of a Qwen4 read.

## `0021-glimmer-2x6900xt.patch` - Muse-Glimmer 1.5 30B on one or two RDNA2 cards (12-25)

One diff against upstream `main` at `464a7bde8` = the tree of [`Vop3p/Strata:glimmer-rdna2`](https://github.com/Vop3p/Strata/tree/glimmer-rdna2) at `eadc7251f`. Separate from `0020`: it changes the `strata-glimmer` engine and adds kernels to the library, so use its own source tree. Every switch is off by default. Numbers, switches and limits: [`docs/muse-glimmer.md`](../../docs/muse-glimmer.md); config: [`configs/muse-glimmer.json`](configs/muse-glimmer.json).

```sh
cmake -S engine -B build-q4_lite -DCMAKE_BUILD_TYPE=Release -DSTRATA_ENABLE_HIP=ON -DSTRATA_ENABLE_CUDA=OFF -DCMAKE_HIP_ARCHITECTURES=gfx1030 \
  -DSTRATA_GEOMETRY=q4_lite -DSTRATA_HIP_WAVE32_GFX103=ON -DSTRATA_BUILD_TESTS=ON
cmake --build build-q4_lite --target i8_rows_bench          # builds the kernels library the next step links
cmake -S engine/src/glimmer -B build-glimmer -DCMAKE_BUILD_TYPE=Release -DSTRATA_ENABLE_HIP=ON -DSTRATA_ENABLE_CUDA=OFF -DCMAKE_HIP_ARCHITECTURES=gfx1030 \
  -DSTRATA_GLIMMER_KERNELS_LIB="$PWD/build-q4_lite/libstrata_kernels.a;$PWD/build-q4_lite/libstrata_core.a"
cmake --build build-glimmer
```

From others: the attention follows [#10118](https://github.com/Niko1221/Strata/pull/10118) (WhatIsMyOldUserName), draft sampling (`STRATA_GLIMMER_DRAFT_SAMPLE`, not used in the config) uses the picker of [#11602](https://github.com/Niko1221/Strata/pull/11602) (petzlux), the picture attention kernel is from [#11066](https://github.com/Niko1221/Strata/pull/11066) (AlligatorDan), and parking conversations in RAM follows the CUDA version in [#11421](https://github.com/Niko1221/Strata/pull/11421) (erkineren, TobbyTravel).

## `0022-nemochonk-2x6900xt.patch` - Mistral 5 NemoChonk Nano 95B-A7B on two RDNA2 cards (12-26)

One diff against upstream `main` at `464a7bde8` = the tree of [`Vop3p/Strata:nemochonk-rdna2`](https://github.com/Vop3p/Strata/tree/nemochonk-rdna2) at `4721ee8c2` (12-30: `NCX_PP_AUTO`, `NCX_PF_CPU`, the int8 trunk `NCX_TRUNK_I8` with our Qwen4 dense kernel as `ncx_dense_i8.cu`, and the measurement switches of that work, all off by default; 12-29: the elastic K/V fixes `NCX_EKV_DRM` / `NCX_EKV_REMAP` and #12193; 12-28: adds the 2D expert kernels of #11918, a rocBLAS solution table for the FP16 trunk products, four decode PRs of Alon-W, `--copy-window` on HIP and with the layer split; 12-27: elastic K/V with the layer split, `NCX_ELASTIC_POOL=1`). `git apply` on a clean `464a7bde8` gives exactly that tree. It changes only the `strata-nemochonk` engine. Numbers, switches and limits: [docs/mistral-5-nano.md](../../docs/mistral-5-nano.md); config: [`configs/mistral-5-nano.json`](configs/mistral-5-nano.json).

```sh
cmake -S engine/src/nemochonk/hip -B build-ncx -DCMAKE_BUILD_TYPE=Release -DCMAKE_PREFIX_PATH=/opt/rocm \
  -DCMAKE_HIP_COMPILER=/opt/rocm/llvm/bin/clang++ -DNC_HIP_ARCH=gfx1030
cmake --build build-ncx
./build-ncx/strata-nemochonk mqatest     # the attention kernel against the general one and an FP64 reference, no model
./build-ncx/strata-nemochonk idxtest     # the indexer kernel, no model
```

Our switches, all off by default: `NCX_MQA_R2=1` (prompt attention over int8 K/V, needs `--kv q8`), `NCX_IDX_R2=1` (indexer scores), `NCX_ROCBLAS_TUNING=<file>` (the table is [`rocblas-tables/nemochonk-gfx1030-rocblas-5.6.0.8d1ae90e.txt`](rocblas-tables/nemochonk-gfx1030-rocblas-5.6.0.8d1ae90e.txt), valid for that rocBLAS build on gfx1030 only), `NCX_HIP_IQ_2D_COLWAVE=1` (the 2D kernels skip padding waves), `--vision-mode borrow`, `NCX_COPY_MERGE=1`, `NCX_RQ_FUSE=1`, and the probes `NCX_SPLIT_TIME=1` and `NCX_DBG_SKIP`. Since 12-29 / 12-30: `NCX_EKV_DRM=1` and `NCX_EKV_REMAP=1` (elastic K/V follows the driver's memory counters and maps its chunks again after the driver moves buffers to system memory), `NCX_PP_AUTO=1` (layer-split prompt chunk of 512 / 1,024 / 2,048 rows by the number of new tokens), `NCX_PF_CPU=N` (cold missed experts of a prompt chunk on the CPU pool), `NCX_TRUNK_I8=1` with `STRATA_DENSE_I8_ROT / _ROT_BLOCK / _QV2 / _WPAD / _SKIP_K` (**lossy**: FP16 trunk products of prompt chunks as row-scaled W8A8 int8) and `NCX_TRUNK_I8_REUSE=1`. This build also carries timing and statistics switches (`NCX_PP_STATS`, `NCX_PROF`, `NCX_CPU_TIME`, `NCX_FQ_*`, `NCX_TRUNK_PROBE`, `NCX_TRUNK_I8SHADOW`); some of them change the output and say so in the log, none is set in the config. Without a switch: `--kv` now reaches the later stage of a layer split, and a parked conversation keeps both stages.

From others, each still an open PR upstream: the layer split is [#10694](https://github.com/Niko1221/Strata/pull/10694) (ShualYearot), opened here to the HIP build and GGUF files; the 2D expert kernels are [#11918](https://github.com/Niko1221/Strata/pull/11918) and the decode kernels [#11923](https://github.com/Niko1221/Strata/pull/11923), [#11941](https://github.com/Niko1221/Strata/pull/11941), [#11912](https://github.com/Niko1221/Strata/pull/11912), [#11932](https://github.com/Niko1221/Strata/pull/11932) (Alon-W); `--copy-window` is [#11637](https://github.com/Niko1221/Strata/pull/11637) (ShualYearot); `NCX_SPEC_SAMPLED=2` is [#11838](https://github.com/Niko1221/Strata/pull/11838) (abenzerps, not used in the config); the RDNA2 kernels are [#11609](https://github.com/Niko1221/Strata/pull/11609), [#11685](https://github.com/Niko1221/Strata/pull/11685), [#11686](https://github.com/Niko1221/Strata/pull/11686) and [#11698](https://github.com/Niko1221/Strata/pull/11698) (Alon-W); the picture cache is [#11861](https://github.com/Niko1221/Strata/pull/11861) (ibbobud). The branch keeps their commits and names.
