# Qwen4-35B-A3B on two RX 6900 XT with Strata

[中文](qwen4-35b.zh-CN.md) · [← README](../README.md)

**Result (2026-12-04):** Unsloth's UD-IQ4_XS of Qwen4-35B-A3B on Strata (our production tree + upstream PR #7774's Qwen4 support) reads prompts at **2,400 / 4,222 / 4,772 tok/s** at 4K / 32K / 128K and decodes at **149 / 136 / 128 tok/s**. On the same requests llama.cpp reads 2,410 / 2,088 / 1,163 and decodes 91 / 78 / 47. Three replayed real agent requests of 49K–107K tokens finished 2.3–3.6x sooner. 128K ran with 0 stalls, and the 12-question sanity set scored 11/12; both misses had the right answer wrapped in a JSON code fence. This build replaced llama.cpp as the machine's Qwen4 slot.

| Load (same requests, parallel 1) | Strata prompt / decode | llama.cpp prompt / decode | Strata faster |
|---|---|---|---|
| 4K synthetic | 2,384–2,413 / 148–150 | 2,400–2,416 / 89–93 | prompt 1.0x, decode 1.65x |
| 32K synthetic | 4,220–4,224 / 131–141 | 2,086–2,091 / 76–79 | 2.0x / 1.75x |
| 128K synthetic | 4,764–4,779 / 125–131 | 1,162–1,164 / 46–49 | 4.1x / 2.7x |
| Real request, 107K tokens, 24 tools | 24.6 s wall | 89.7 s | 3.6x |
| Real request, 67K tokens, 21 tools | 17.1 s | 46.7 s | 2.7x |
| Real request, 49K tokens, 16,384 generated | 108.4 s | 250.2 s | 2.3x |

llama.cpp here: build 59b716523 with Qwen4 support, `-sm layer`, q8_0 KV, MTP with 2 draft tokens, the n-gram table lazily read from disk. Data: [`data/qwen4-35b-vs-llamacpp-e1009.csv`](../data/qwen4-35b-vs-llamacpp-e1009.csv), step by step: [`data/qwen4-35b-steps.csv`](../data/qwen4-35b-steps.csv).

## Update (2026-12-16): against upstream's own RDNA2 path, and a correctness fix

**Result:** on the same window and the same requests the tuning tree reads **4% / 14% / 45% / 33% faster** at 4K / 8K / 16K / 32K than upstream main with `STRATA_RDNA23=1`, and decodes 6–22% faster. Accuracy is the same tier, not better: both give 0 wrong answers on 30 retrieval prompts of 16K tokens. Half of the 16K gap is the data-parallel prompt read; the rest is there without it.

| Prompt (medians, tok/s) | tuning tree | tuning tree, layer pipeline only | upstream + `STRATA_RDNA23=1` | upstream default |
|---|--:|--:|--:|--:|
| 4K | 2,544 | 2,547 | 2,440 | 1,199 |
| 8K | 3,048 | 3,059 | 2,684 | 1,540 |
| 16K | **3,920** | 3,271 | 2,708 | 1,771 |
| 32K | **4,091** | 3,773 | 3,073 | 2,052 |
| Decode, 3 prompts | 209 / 157 / 202 | 209 / 157 / 202 | 197 / 128 / 172 | 186 / 127 / 165 |
| 16K retrieval, wrong of 30 | 0 | not run | 0 | not run |
| 12-question sanity set | 10 | not run | 11 | 10 |

UD-IQ4_XS, two cards, parallel 1, upstream main `51c71e19b` with the RX 6900 XT added to the RDNA23 guard. The sanity-set difference is one answer with the right values inside a JSON code fence. Every request: [`data/qwen4-35b-vs-upstream-e1098.csv`](../data/qwen4-35b-vs-upstream-e1098.csv).

**The fix.** The data-parallel prompt read had a bug, here and in upstream PR [#5002](https://github.com/Niko1221/Strata/pull/5002) it was ported from: when a request reused any prefix of the one before, the owner of a layer kept the previous request's K/V in its resident VRAM slots for the blocks the other card had just read. On this machine 12 to 15 of 30 16K retrieval prompts answered wrong. `STRATA_DP_KV_RESET=2` evicts exactly those blocks after each read: 0 of 30 wrong, read speed unchanged. If you run the data-parallel read, use the branch below and set it.

**Source for this section:** branch [`Vop3p/Strata:prod/q4dec-pleq8`](https://github.com/Vop3p/Strata/tree/prod/q4dec-pleq8) = `prod/q4dec` + [`patches/strata/0010-q4dec-pleq8-qwen4-2x6900xt.patch`](../patches/strata/0010-q4dec-pleq8-qwen4-2x6900xt.patch). The numbers in the rest of this page are from 12-04 on `prod/q4dec` and were not re-measured.

## What you need

- 2x 16 GB RDNA2 cards (measured: 2x RX 6900 XT, gfx1030, PCIe 4.0 x8 each, Ryzen 5 5600X, 128 GB RAM, ROCm 10.0). The experts are about 16 GB, so with two cards every expert stays in VRAM.
- From Unsloth: `Qwen4-35B-A3B-UD-IQ4_XS-00001-of-00002.gguf` (model and MTP layer), `-00002-of-00002.gguf` (the 11.5 GB n-gram / PLE table, read from RAM), and the MTP sidecar `mtp-Qwen4-35B-A3B-Q8_0.gguf`.
- Strata source: branch [`Vop3p/Strata:prod/q4dec`](https://github.com/Vop3p/Strata/tree/prod/q4dec), which is `prod/0217dec` + [`patches/strata/0009-q4dec-qwen4-2x6900xt.patch`](../patches/strata/0009-q4dec-qwen4-2x6900xt.patch).

## Steps

1. **Build** with the Qwen4 geometry (`q4_lite`); the other options are this machine's production build:
   ```
   cmake -S engine -B build-q4lite -DCMAKE_BUILD_TYPE=Release -DCMAKE_HIP_ARCHITECTURES=gfx1030 -DSTRATA_ENABLE_HIP=ON \
     -DSTRATA_GEOMETRY=q4_lite -DSTRATA_NATIVE_EXPERTS=ON -DSTRATA_AMD_COMMUNITY_TUNING=ON
   cmake --build build-q4lite -j --target strata
   ```
2. **Trunk GGUF** (the 40 main layers; PR #7774's tool): `python terminal/tools/qwen4_split_gguf.py --gguf ...-00001-of-00002.gguf --out qwen4-35b-a3b-iq4xs-trunk40.gguf`. Use it for `--native` and `--native-dense-gguf`, and the original shard 2 for `--ple-gguf`.
3. **Pack:** `python terminal/tools/iq_pack.py` on the trunk GGUF (as for any native-expert pack).
4. **MTP runtime:** `python terminal/tools/mtp_qwen4_rt.py --gguf mtp-Qwen4-35B-A3B-Q8_0.gguf --out mtp/qwen4-35b-rt`. Then copy `draft_vocab.bin` from Strata's Flash-Next MTP runtime into it. The vocabularies are identical (all 248,320 ids), and it gave decode +12% (141 vs 126 at 4K).
5. **Expert profile:** a layer split needs `--expert-profile` even though every expert is resident. Write a uniform one with [`tools/uniform_expert_profile.py`](../tools/uniform_expert_profile.py) `--layers 40 --experts 256`.
6. **Chat template** (only on a 0.2.17-based server like this tree): its jinja does not know `{% generation %}` / `{% endgeneration %}` (Hugging Face assistant-mask tags that print nothing). Remove those two tags from the pack's `tokenizer/chat_template.jinja`. The rendered text is identical; we checked 4 conversations.
7. **Run** with [`patches/strata/configs/qwen4-35b.json`](../patches/strata/configs/qwen4-35b.json) (paths replaced by `<…>`): this machine's 67 production switches + `STRATA_HC_PERSIST=1` + `STRATA_I8_Q4K_DOWN=1`, `--spec 3 --spec-min-p 0.6 --pipeline-windows 2 --lookup-max-t 8 --prefill-pipe 1600`, `--kv int8 --kv-resident 32768`, layer split 20 / 20, parallel 1. The sampling defaults are Qwen's (temperature 1.0, top-p 0.95, top-k 20).

## What made the difference

| Step | Prompt 4K / 32K | Decode 4K / 32K |
|---|---|---|
| PR #7774, upstream switches only | 1,289 / 2,341 | 73 / 71 |
| + scheduling and kernel switches from Flash-Next production | 1,339 / 2,453 | 84 / 84 |
| + MTP drafter, `--spec 3`, two pipeline windows | 1,288 / 2,289 | 121 / 113 |
| + `draft_vocab.bin` (and `STRATA_HC_PERSIST=1`, fixed) | 1,290 / 2,290 | 141 / 132 |
| on the production tree + data-parallel prompt read | 1,289 / 3,232 | 141 / 132 |
| + dense prompt GEMMs as W8A8 int8, remaining local switches | 1,387 / 3,720 | 149 / 143 |
| + Q4_K down on the int8 expert kernels | **2,405 / 4,206** | 149 / 137 |

- **The Q4_K down layers were the 4K prompt bottleneck.** In UD-IQ4_XS every expert layer is IQ4_XS gate/up with **Q4_K down**. Strata's int8 expert kernels accept Q4_K only as gate/up, so the whole expert layer fell back to dequantize + one FP16 GEMM per expert: 64% of each card's prompt time at 4K, about 0.28 TFLOPS. Adding Q4_K to the down formats is a few lines, since the decode already exists (upstream [#7617](https://github.com/Niko1221/Strata/pull/7617) makes the same change; ours is opt-in as `STRATA_I8_Q4K_DOWN=1`). Result: one expert layer 4.7–6.2x faster, and prompt reading at 4K and 8K +70%.
- **The data-parallel prompt read** (both cards read alternating chunks) gives +41% at 32K here, against +14~17% on Flash-Next. It only starts at about 8,450 tokens: the last chunk must have at least 4,224 tokens for the drafter. Lowering `STRATA_DP_MIN` below that changes nothing.
- **The drafter belongs on the last card.** `STRATA_MTP_STAGE0=1` (drafter on the first card) was 11% slower. Without the drafter, `--pipeline-windows 2` turns itself off.
- **Tensor-parallel decode** was estimated at +3% at most for this 3B-active model on PCIe 4.0 x8, so it was not built.

## Precision of the int8 expert path

The int8 expert kernels quantize the activations to q8_1. That is the same as llama.cpp's MMQ, as Flash-Next production's expert prompt path, and as Strata's own decode. Against FP32, one expert layer's relative error goes from 6.7e-4 (FP16 path) to 1.5e-2. So we measured the whole model with 8 teacher-forced conversations (4,042 scored positions):

| Arm | Mean NLL of the real next token |
|---|---|
| FP16 experts, int8 dense (A) | 4.3376 |
| FP16 experts, FP16 dense (D, the most precise) | 4.3199 |
| int8 experts, int8 dense (K, production) | 4.3053 |

A run repeated twice gives byte-identical logits. The three arms differ by ±0.03, and the order does not follow precision. The KL divergence between arms was ~0.2 for both changes, *including* the more precise one (A → D): about 1% of positions flip between near-tied tokens. So on this model a KL mean measures sensitivity, not quality.

## Local switches that assumed Flash-Next shapes

Three of this machine's own switches hardcoded Flash-Next shapes and broke on Qwen4. All three are fixed in `prod/q4dec` and upstream, and are byte-identical on Flash-Next (the gfx1030 `.text` of each file compared before and after):

- `STRATA_HC_PERSIST`: the up projection assumed hc_lr 320, so q4_lite (256) gave `HSA_STATUS_ERROR_MEMORY_FAULT`. Upstream draft [#7854](https://github.com/Niko1221/Strata/pull/7854); the int8 copies in [#5475](https://github.com/Niko1221/Strata/pull/5475).
- `STRATA_PROMPT_ATTN_RDNA2`: the per-cell weights assumed 12 heads per KV head, so G = 8 failed to compile. Fixed in [#3381](https://github.com/Niko1221/Strata/pull/3381).

The Flash-Next build of `prod/q4dec` gives logits byte-identical to `prod/0217dec` (fixed-slot KL protocol, 4,067 positions).

## Mistakes I made on this

- **I claimed a "1.6 s fixed cost per request"** from a two-point fit of 4K and 32K, but 32K used the data-parallel read and 4K did not. A 48-token prompt took 106 ms; the real cause was the Q4_K down layers. Fit only points that take the same path.
- **I did not search upstream before writing the Q4_K down change.** #7617 already had the identical code.
- **I ran a switch without reading its conditions** (`STRATA_DP_MIN=4096`, a no-op by design). In a precision run I dropped `--short-read 640` from the protocol and scored 64 positions instead of 4,042.
- **I read a KL of ~0.2 as "probably a kernel bug".** The more-precise control arm had the same KL; a control arm has to come before a conclusion.
- **I offered the int8 path as a plain speedup** without saying that it changes precision. The user asked for the NLL measurement above before accepting it.
- **I first suggested asking the #7774 author** to fix `STRATA_HC_PERSIST`. It is our own switch, so we fixed it ourselves (#7854).

## Changelog

- 2026-12-04: first version. Builds E999–E1010: llama.cpp slot, PR #7774 on gfx1030, switch ports, Q4_K down, precision check, comparison against llama.cpp, upstream fixes.
