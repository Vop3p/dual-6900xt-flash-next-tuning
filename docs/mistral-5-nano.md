# Mistral 5 NemoChonk Nano (95B-A7B) on two RX 6900 XT, with Strata

[中文](mistral-5-nano.zh-CN.md) · [← README](../README.md)

**Result (2026-12-31):** the 95B mixture-of-experts model (GSQ-RCO IQ3_S, 512K-token context configured) reads a 4K prompt at about **2,780 tok/s** on two cards, 16K at **3,600**, 32K at **3,740** and 128K at **3,800**, and writes at **98 to 118 tok/s** after those prompts (temperature 0, E1505). In Strata's standard benchmark, which samples at temperature 1, it reads 4K / 16K at **2,844 / 3,427** and writes at **92 to 104** (E1507). One card of the same build reads 4K / 16K at 1,949 / 1,880 tok/s and writes at 70 to 74. Upstream 0.2.44 runs this model on one AMD card only: 575 tok/s at 16K and 59 to 61 tok/s written. **Since 12-30 part of the prompt path is int8 and lossy** (`NCX_TRUNK_I8=1`), and since 12-31 two more shapes of it are; whole-model NLL does not tell it apart from the FP16 path, the KL to it is 0.0028. The 12-28 build read 16K at about 2,750 tok/s and a 475K-token document at 2,553 on average.

The code is the branch [`Vop3p/Strata:nemochonk-rdna2`](https://github.com/Vop3p/Strata/tree/nemochonk-rdna2), the same as [patch 0022](../patches/strata/README.md). Much of it is other people's open pull requests, merged and opened to AMD; the list is at the end. Our own switches are off by default, and none of this is in upstream yet.

Unless a section says otherwise, the numbers are our own tests, most of them one run; the sections up to 12-26 are greedy (temperature 0). Strata's standard benchmark, which samples at temperature 1, is in its own section below.

## Step by step, 16K prompt

64K context, BF16 K/V unless noted (E1350, E1355, E1374).

| Build | Cards | prompt 16K, tok/s | written, tok/s |
|---|---:|---:|---:|
| upstream 0.2.44 | 1 | 575 | 64 to 68 |
| with [#11686](https://github.com/Niko1221/Strata/pull/11686) (Alon-W) | 1 | 1,090 | 64 to 68 |
| layer split, 20 + 20 blocks ([#10694](https://github.com/Niko1221/Strata/pull/10694), opened to HIP and GGUF) | 2 | 1,727 | 68 |
| `NCX_TMAX=2048` | 2 | 2,158 | 68 |
| drafts every round (`NCX_SPEC_MTP=1 NCX_SPEC_MTPGATE=0`) | 2 | same | 80 prose, 93 code |
| int8 K/V with the two RDNA2 kernels | 2 | **2,309 / 2,269** | 90 / 96 |

The first-token garbage reported on a 7900 XTX ([#11590](https://github.com/Niko1221/Strata/issues/11590)) did not appear here in any build.

## Since then (12-27 and 12-28)

Two cards, 512K context configured, int8 K/V, the config in this repository; engine started alone, 4 prompts x 3 temperature settings of 500 tokens each for writing (E1404, E1414, E1416).

| Build | prompt 4K / 16K / 48K, tok/s | written at temperature 0.7 / 1.0 / none given |
|---|---:|---:|
| branch on 12-27 (`7adf53c33`) | 1,729 / 2,348 / 2,545 | 67.6 / 67.7 / 67.7 |
| 2D expert kernels ([#11918](https://github.com/Niko1221/Strata/pull/11918), Alon-W), rocBLAS solution table, drafts for sampled requests (`NCX_SPEC_SAMPLED=1`) | 2,093 / 2,795 / 2,995 | 94.9 / 91.0 / 90.6 |
| `NCX_OVERLAP=1` (the mixer of a layer on a second stream while its experts run) | not run / 2,777 / 2,969 | **101.9 to 102.8** over the 12 requests (91.6 to 92.9 without) |

- **Prompt:** 128K reads at 2,929 tok/s and a 475K-token document at 2,553. Each card now runs at the speed of its own arithmetic: skipping every expert upload in a probe gave only 6 to 7% more (E1413).
- **Writing after a long prompt:** 78 to 83 tok/s after 253K tokens and 68 to 74 after 475K.
- **Answers that repeat the request** (`--copy-window 256`, [#11637](https://github.com/Niko1221/Strata/pull/11637) opened to HIP and the layer split): 35 to 55% faster over the whole answer, the same text as without it (E1406).
- **Accuracy** (36 or 12 pieces of 4,096 tokens): NLL moved by +0.00003 with the 2D kernels and +0.00015 with `NCX_OVERLAP` (z 0.17 and 0.41, not distinguishable); KL to the run without `NCX_OVERLAP` is 0.00246, which is what swapping any kernel gives here.
- **`NCX_OVERLAP` is off by default on RDNA2 upstream.** The table in `ncx_arch.hpp` shows it losing on R9700, 7900 XT and Strix Halo. Here it gained 11% in two pairs of runs, so it is worth one test on your card.
- **Tried and dropped:** layer-major super chunks across both cards (2 to 10% slower, E1413), merging small kernels again on top of `NCX_OVERLAP` (within 1.5%, E1415), larger prompt chunks (only 128K and longer gain).

## Since then (12-29 and 12-30)

Two cards, the config in this repository (branch at `ee8ae2138`; the last two rows are built with `-DCMAKE_HIP_FLAGS="-DNCX_AQ_STRIDE=4224u -DNCX_ZQ_STRIDE=896u"`). Same protocol as the other pages: synthetic prompt, temperature 0, 256 tokens written, one request at a time, two cold starts.

| Build | prompt 4K / 16K / 32K / 128K, tok/s | written after each, tok/s |
|---|---:|---:|
| 12-29 (`979eb1d14`, E1447) | 2,216 / 2,950 / 3,046 / 3,091 | 113 / 112 / 104 / 103 |
| 12-30 (`4721ee8c2`, E1485), start 1 | 2,721 / 3,453 / 3,604 / 3,671 | 111.2 / 106.3 / 110.4 / 96.8 |
| 12-30, start 2 | 2,729 / 3,451 / 3,598 / 3,667 | 119.2 / 110.5 / 108.8 / 99.2 |
| 12-30 evening (`ee8ae2138` with the two build options, E1492), start 1 | 2,755 / 3,550 / 3,699 / 3,756 | 110.1 / 114.2 / 107.5 / 102.8 |
| 12-30 evening, start 2 | 2,750 / 3,540 / 3,689 / 3,751 | 111.5 / 115.9 / 113.3 / 106.2 |
| 12-31 (the same build, K = 4096 alone on FP16, E1505), start 1 | 2,784 / 3,595 / 3,743 / 3,802 | 107.9 / 111.7 / 108.6 / 105.1 |
| 12-31, start 2 | 2,781 / 3,600 / 3,735 / 3,798 | 117.6 / 108.9 / 105.6 / 97.6 |

The two `4721ee8c2` rows are the production config plus `NCX_PP_STATS=1`, which only prints counters; the evening rows and the 12-31 rows are the production config of their day as it is. The 12-31 rows alternated with two runs of the evening's config in the same hour, which read 2,759 / 3,552 / 3,702 / 3,756 and 2,730 / 3,536 / 3,689 / 3,746: the change is +1.3 to +1.5% at every length, and writing has no direction.

What was added, in order:

- **12-29, fixes** (`NCX_EKV_DRM=1`, `NCX_EKV_REMAP=1`): with a nearly full card the driver moved K/V buffers to system memory and the engine went on reading the old addresses, which gave garbled text. The elastic K/V now follows the driver's memory counters and maps its chunks again after such a move (E1446, E1449, E1450). `NCX_IDX_R2_MIN_T=1`, `NCX_CW_PIPE=1` and `NCX_CW_GEMM=1` come with [#12193](https://github.com/Niko1221/Strata/pull/12193).
- **12-30, `NCX_PP_AUTO=1`:** with the layer split the prompt chunk follows the number of new tokens (512, 1,024 or 2,048 rows). Two pairs of runs: 1K +9.6 / +11.7%, 2K +20.6 / +19.8%, 4K +9.8 / +9.0%, 8K +1.4 / +1.6% (E1468, E1471).
- **12-30, `NCX_PF_CPU=4`:** while a prompt is read, an expert that is not in VRAM and that at most 4 (token, expert) pairs of the chunk use is computed by the CPU pool and not uploaded. Alone: 128K +4.6 to +4.9% (E1483).
- **12-30 evening, two build options** (`-DCMAKE_HIP_FLAGS="-DNCX_AQ_STRIDE=4224u -DNCX_ZQ_STRIDE=896u"`; the defaults are 4096 and 768): the row strides of the 2D expert kernels' activations. The output is the same byte for byte (4 test texts against the default build), and prompts read about 2% faster: against the same tree built with the defaults, same evening, 4K +1.9%, 16K +2.1%, 32K +2.1%, 128K +2.0% (E1492). `ee8ae2138` is `4721ee8c2` plus one comment-only commit.
- **12-30, `NCX_TRUNK_I8=1`, lossy:** the FP16 trunk products of prompt chunks run as row-scaled W8A8 int8 (`v_dot4`), both operands rotated by 256-wide Hadamard blocks first (`STRATA_DENSE_I8_ROT=1 STRATA_DENSE_I8_ROT_BLOCK=256 STRATA_DENSE_I8_QV2=1`). It is the dense kernel of our Qwen4 build moved into this engine. Products with K = 1536, 4096 or 12288 stayed on FP16 at first (`STRATA_DENSE_I8_SKIP_K=1536,4096,12288`), because they carried the largest error. `NCX_TRUNK_I8_REUSE=1` quantizes activations that several products share once; the output is the same byte for byte (E1484, E1485).

Same binary, switches on and off, 128K prompt, baseline 3,073 tok/s:

| Switches | prompt 128K |
|---|---:|
| `NCX_PF_CPU=4` | +4.6 to +4.9% |
| int8 trunk, every shape | +17.0 / +16.6% |
| int8 trunk, every shape, and `NCX_PF_CPU=4` (not in production: KL 0.0034, just over our gate) | +23.3% |
| int8 trunk without the three K, and `NCX_PF_CPU=4` (production on 12-30) | +18.7% (4K +13.5%) |

- **12-31, `STRATA_DENSE_I8_SKIP_K=4096`, lossy:** the same binary with K = 1536 and K = 12288 on int8 too; only K = 4096 stays on FP16. Prompts read 1.3 to 1.5% faster (two alternating pairs, E1505). It costs accuracy: KL to the all-FP16 run 0.00276 against 0.00236 before, same first choice 97.14% against 97.38%; NLL does not tell them apart. The numbers per shape are in the accuracy section.
- **How much of the card the int8 kernel uses:** the product alone runs at 73% of the card's int8 dot-product peak (92 TOPS). Counting the quantization of weights and activations on every call it is 60%.
- **`STRATA_DENSE_I8_WPAD=1`:** the int8 weight rows go to a side buffer; same values, 1.2 to 2.8% more prompt speed here (E1484).
- **Accuracy** is in its own section below.

## Strata's standard benchmark

`strata bench run` standard-v1, 131,072-token context, temperature 1.0, reasoning `xhigh`, 512-token cap, medians of three. Every run finished 21 of 21 requests and passed 12 of 12 sanity checks. Upstream was run on 12-27 on `464a7bde8` (E1377), the commit our branch is based on; it has moved on since (0.2.47) and was not run again. Our columns are the runs of 12-31 (`ee8ae2138` with the two build options and K = 4096 alone on FP16, E1507), with the 12-28 build (`979eb1d14`, E1417) in brackets; the two versions of 12-30 are in the lines under the table. The same numbers are in [#11962](https://github.com/Niko1221/Strata/pull/11962).

| | upstream `464a7bde8`, one card | our branch, one card | our branch, two cards (run 1 / run 2) |
|---|---:|---:|---:|
| prompt 4K, tok/s | 618 | 1,949 (1,519) | **2,844 / 2,841** (2,063) |
| prompt 16K, tok/s | 575 | 1,880 (1,591) | **3,427 / 3,420** (2,896) |
| first token after 16K, s | 21.1 | 6.7 (7.8) | 3.6 / 3.6 (4.2) |
| written, short prompt, tok/s | 61.2 | 73.7 (78.4) | **103.6 / 102.2** (105.9) |
| written after 4K / 16K | 58.7 / 58.7 | 70.9 / 69.6 (70.2 / 68.3) | 95.2 / 91.7 and 98.0 / 92.6 (98.0 / 95.6) |
| whole suite | 3 min 52 s | 2 min 3 s (2 min 14 s) | 1 min 23 s (1 min 27 s) |

The evening of 12-30 (the same build with K = 1536, 4096 and 12288 on FP16, E1494): two cards 2,792 / 2,794 at 4K, 3,367 / 3,367 at 16K, written 101.4 / 95.7 / 95.9; one card 2,011 / 1,853, written 74.4 / 69.8 / 68.8. The one-card 4K number is one run each time (1,949 now, 2,011 then, whose three requests spanned 1,949 to 2,035).

The morning of 12-30 (`4721ee8c2`, default build options, E1487): two cards 2,727 / 2,722 at 4K, 3,288 / 3,282 at 16K, written 104.4 / 96.7 / 92.0; one card 1,963 / 1,817, written 73.8 / 71.2 / 67.2.

Two cards against upstream: 4.6x at 4K, 6.0x at 16K, 56 to 69% more written. One card against upstream: 3.2 to 3.3x, 19 to 21% more written. Upstream ran with its default K/V, ours with `--kv q8`; upstream and our one-card build were run once.

- **What changed since 12-28:** only reading. Two cards read 4K 38% and 16K 18% faster, most of the 4K gain from `NCX_PP_AUTO`. The two build options are 2.4% of it (against the morning's runs of 12-30) and the two extra int8 shapes 1.6 to 1.8% (against the evening's). Written after the 16K prompt is 91.7 / 92.6 in the 12-31 runs against 95.9 / 97.0 the evening before; the setting does not touch a decode kernel and I have not looked into that. The other written rows are the same.
- **The first version (12-27, `5a30ac5ac`):** one card 1,304 / 1,239 and 62.1 / 58.8 / 58.9 written; two cards 1,594 / 2,355 and 67.8 / 64.3 / 63.7. Sampled requests got no drafts then.
- **One card:** it uses `NCX_SERVE_SUPER=1` (layer-major super chunks) and no `NCX_OVERLAP`. On the 12-28 build, with `NCX_OVERLAP=1` one card wrote at 70.2 / 68.3 / 68.0 instead of 78.4 / 70.2 / 68.3, one run each, so leave it off there. The one-card short-prompt writing of 73.8 against 78.4 on 12-28 is one run each; we have not looked into it.
- **One card writes slower than two** because it keeps about 30% of the experts in VRAM, against 74% with two cards.

## Long prompts

Two cards, int8 K/V (`--kv q8`), one long document with three codes hidden in it (E1373, E1374).

| Context configured | Prompt | attention kernel only | with the indexer kernel | Codes found | Follow-up |
|---|---:|---:|---:|---:|---:|
| 512K | 488,121 tokens | 1,057 tok/s (467 s) | **2,240 tok/s (226 s)** | 3/3 | 1.5 s |
| 1M | 982,480 tokens | 548 tok/s (1,800 s) | **1,758 tok/s (566 s)** | 3/3 | 2.7 s |

Speeds are averages over the whole request. At 488K the read is as fast as at 16K. At 1M it is still about 20% slower; picking the top 2,048 keys now takes about as long as scoring them.

Without `--kv q8` on the second card this does not work: upstream's layer split did not pass the K/V type to the later stage, so that stage stayed BF16. The patch fixes it.

## Memory

Each card keeps the K/V and index keys of its own four attention layers: 3.2 KB per token and card with int8 K/V.

| Context | K/V + index keys, each card | Expert pools (card 0 / card 1) |
|---|---:|---:|
| 64K | 0.21 GiB | 12.42 / 13.10 GiB |
| 512K | 1.58 GiB | 11.05 / 11.73 GiB |
| 1M | 3.14 GiB | 9.25 / 9.93 GiB |

Without `NCX_ELASTIC_POOL` this memory is taken at start, for the whole context. At 1M short chats then wrote at 59 to 89 tok/s against 90 to 101 at 64K (one run each).

With `NCX_ELASTIC_POOL=1` (12-27, E1378, E1379) the K/V grows in 2 MiB blocks as the conversation grows, and the expert pool gives the memory up only then. Production runs 512K this way. Through the server, two cold starts: 16K prompt 2,312 / 2,270 and 2,299 / 2,258 tok/s, a 107K-token prompt 2,571 tok/s, codes found each time. Configured for 1M, a 16K prompt reads 10% faster than with the fixed allocation. Outputs matched the fixed allocation word for word at 512K and 1M.

It keeps 384 MiB of the card free (`NCX_EKV_MARGIN_MIB`). With 128 MiB free the output turned to garbage, 256 and 352 were fine; when the card was full some blocks landed in GTT (system memory). We have not found out why that corrupts the result, so the margin is a workaround, not a fix.

## The two kernels alone

No model needed: `strata-nemochonk mqatest` and `strata-nemochonk idxtest`. Both cards gave the same numbers.

Attention over 2,048 selected keys, 1,024 queries, ms (E1372):

| Kernel | ms | against the int8 general kernel |
|---|---:|---:|
| general kernel on int8 K/V | 21.0 | 1x |
| upstream's kernel on BF16 K/V | 10.0 | 2.1x |
| `NCX_MQA_R2` on int8 K/V | **2.7 to 2.8** | **7.5 to 7.8x** |

Its error against an FP64 reference is the same as the general kernel's on the same int8 cache (1.6e-3 relative). That number is mostly the BF16 rounding of the output, so it cannot see the three FP16 roundings this kernel adds; the whole-model check is under [Accuracy](#accuracy).

Indexer scores for 64 queries, ms (E1374):

| Keys in the cache | before | `NCX_IDX_R2` | |
|---:|---:|---:|---:|
| 16K | 0.320 | 0.076 | 4.2x |
| 131K | 2.55 | 0.24 | 10.6x |
| 491K | 9.66 | 1.01 | 9.5x |
| 921K | 30.5 | 1.72 | 17.8x |

On synthetic data it selected the same 2,048 keys in every case.

## Against the other two RDNA2 kernels

Two other people wrote kernels for the same two steps: Alon-W in [#11928](https://github.com/Niko1221/Strata/pull/11928) and unixyo on the branch linked from [#11490](https://github.com/Niko1221/Strata/issues/11490). We copied each kernel unchanged into our test program and ran all of them on the same card (E1380). This is synthetic data outside their own engines, so it compares kernels, not engines.

Indexer scores for 64 queries, ms:

| Keys | upstream | unixyo | #11928 | ours |
|---:|---:|---:|---:|---:|
| 16K | 0.321 | 0.097 | 0.109 | **0.075** |
| 131K | 2.540 | 0.563 | 0.652 | **0.237** |
| 491K | 9.664 | 2.037 | 2.365 | **1.015** |

All three select the same 2,048 keys.

Attention on int8 K/V, ms, and error against an FP64 reference:

| Case | | general | unixyo, default | unixyo, int8 query | #11928 | ours |
|---|---|---:|---:|---:|---:|---:|
| 16K keys, 1,024 rows | ms | 21.05 | 7.33 | 5.69 | 6.73 | **2.71** |
| | error | 1.62e-3 | 1.62e-3 | 8.86e-3 | 8.87e-3 | 1.63e-3 |
| 64K keys, 2,048 rows | ms | 42.0 | 14.69 | 11.26 | 13.8 | **6.10** |
| | error | 1.64e-3 | 1.64e-3 | 9.44e-3 | 9.44e-3 | 1.66e-3 |

The two that turn the query into int8 have 5 to 6 times the error of the general kernel in this test. What that does to the model's output was not measured.

Both of ours are now upstream pull requests, each against `main` and off by default: [#12017](https://github.com/Niko1221/Strata/pull/12017) (indexer) and [#12018](https://github.com/Niko1221/Strata/pull/12018) (attention). Since 12-30 `NCX_PF_CPU` is one too, [#12658](https://github.com/Niko1221/Strata/pull/12658): on `main` v0.2.47 with one card, 10 pairs, prompts read +7.2% at 4K and +7.5% at 32K with `NCX_PF_CPU=8`. The int8 trunk is over upstream's size limit for one pull request, so it starts as a scope question, [#12630](https://github.com/Niko1221/Strata/issues/12630). For the two kernels, on upstream `main` with one card, switch off against on, 10 pairs (E1381):

| Switch | Prompt | Prompt speed, tok/s | |
|---|---:|---:|---:|
| `NCX_MQA_R2` | 3,395 tokens | 576 to 610 | +5.9% |
| `NCX_MQA_R2` | 13,794 tokens | 546 to 590 | +7.8% |
| `NCX_IDX_R2` | 46,869 tokens | 530 to 549 | +3.5% |
| `NCX_IDX_R2` | 115,709 tokens (1 pair) | 497 to 542 | +8.9% |

The gains are much smaller than the kernel numbers because on one card of upstream `main` the expert blocks take most of the time. The indexer switch does nothing for short prompts.

## Accuracy

36 pieces of 4,096 tokens each, cut from Strata's own docs, one card, teacher-forced (E1381). The reference is the same build with BF16 K/V. KL is over the reference's 64 most likely tokens at each position. NLL is of the text's real next token. This is not upstream's Golden-36 set, which we do not have.

| Run | KL against the reference | same first choice | NLL minus the reference |
|---|---:|---:|---:|
| BF16 K/V, only a different BF16 attention kernel | 0.00166 | 97.99% | -0.00009 |
| int8 K/V, both switches off | 0.00178 | 97.88% | +0.00008 |
| int8 K/V, `NCX_IDX_R2` | 0.00178 | 97.86% | +0.00021 |
| int8 K/V, `NCX_MQA_R2` | 0.00190 | 97.71% | -0.00003 |

- The first row has no quantization at all, only another order of the sums, and already reaches 0.00166. Any change of the arithmetic lands near there on this model.
- On top of that, int8 K/V costs 0.00012 and the attention kernel another 0.00012. The second difference is real (30 of 36 pieces go the same way), and runs repeat byte for byte.
- NLL does not tell any of the four runs apart.
- Our first reading of this was wrong: we called the 0.00012 a loss before measuring the first row.

### The int8 trunk and the CPU experts (12-30)

36 pieces of 4,096 tokens (147,456 positions), one card, teacher-forced, int8 K/V; the reference is the same binary with `NCX_TRUNK_I8` and `NCX_PF_CPU` off (E1484).

| Run | KL against the reference | NLL minus the reference (z) |
|---|---:|---:|
| `NCX_PF_CPU=4` | 0.00191 | +0.00029 (1.51) |
| int8 trunk, every shape | 0.00341 | +0.00034 (1.29) |
| int8 trunk without K = 1536 / 4096 / 12288 | 0.00246 | +0.00018 (0.81) |
| **the same with `NCX_PF_CPU=4` (production)** | **0.00245**, same first choice 97.32% | **+0.00006 (0.30)** |

- **This is a lossy change.** Against an FP64 reference one FP16 product is off by 2.07e-4 (relative), one int8 product by 3.2e-3 to 1.9e-2, which is 16 to 93 times as much.
- The whole model does not show it: NLL moves inside the noise in every row, and the KL of the production row is what swapping any one kernel gives on this build.
- Our gate was |z| < 2 and KL at most 0.0031. Every shape on int8 failed the KL part, which is why three shapes stayed on FP16 on 12-30.
- With `NCX_TRUNK_I8_REUSE=1` the 36 output files are byte-identical to the run without it (E1485).

**12-31, which of the three shapes can go to int8 (E1505).** The same 36 pieces, the production binary, `NCX_PF_CPU` off in every run, the reference is the all-FP16 run of that binary (bit-identical on both cards).

| Shapes on int8 besides the rest of the trunk | KL against the reference | same first choice | NLL minus the reference (z) |
|---|---:|---:|---:|
| none of the three (production on 12-30) | 0.00236 | 97.38% | +0.00047 (2.19) |
| K = 12288 | 0.00245 | 97.24% | +0.00053 (2.38) |
| K = 1536 | 0.00267 | 97.20% | −0.00003 (−0.13) |
| K = 4096 | 0.00299 | 97.12% | +0.00054 (2.20) |
| **K = 1536 and 12288 (production since 12-31)** | **0.00276** | **97.14%** | **+0.00012 (0.53)** |
| all three | 0.00329 | 96.87% | +0.00042 (1.66) |
| all three, Hadamard blocks of 512 | 0.00358 | 96.74% | +0.00101 (3.79) |
| all three, with the clipping search | 0.00330 | 96.88% | −0.00004 (−0.15) |

- The KL each shape adds is additive: 0.00009 + 0.00031 + 0.00063 is the 0.00093 of all three. K = 4096 is most of it, so it stays on FP16.
- The NLL column has no order at this size (the 12-30 production row has z 2.19 here and had 0.81 in the table above, a different binary); only the 512-wide blocks stand out. We judge by KL here.
- Wider Hadamard blocks made it worse on this model and the clipping search changed nothing, so the switches we have do not bring K = 4096 inside the gate.

## Writing

Writing did not double with the second card, and we stopped trying (E1356 to E1366).

- One token takes about 14.7 ms. About 8 ms of that is reading weights, which is limited by memory bandwidth. The rest is about 500 small kernels per card and the gaps between them.
- With the layer split the two cards take turns, so each is idle half of the time. Giving the idle card the routed experts would save at most 20%, and the handover between cards costs most of that.
- Deeper drafts did not help: 33 to 50% of drafted tokens are accepted, and longer chains rarely survive.
- Drafting every round (`NCX_SPEC_MTPGATE=0`) gave 10 to 11%.
- Requests with a temperature got no drafts: the engine drafts sampled requests only with `NCX_SPEC_SAMPLED=1` on this card class. With it, writing went from 68 to 88 to 95 tok/s (E1397, E1402).
- `NCX_OVERLAP=1` gave another 11% (E1414). One token is now about 12.4 ms, about 8 ms of it still reading weights.

## Pictures

`--vision-mode borrow` runs the picture encoder on the card in expert slots that it borrows and gives back (E1368). The engine wrote the same text before and after.

| Picture | tokens | first token, CPU encoder | first token, borrowed slots |
|---|---:|---:|---:|
| 924x308 | 363 | 15.2 s | 1.7 to 4.2 s |
| 1288x728 | 1,196 | 66.0 s | **3.9 s** |
| 1540x868 | 1,705 | 112.7 s | 5.1 s |

A second question about the same picture starts in 1.2 s (picture cache from [#11861](https://github.com/Niko1221/Strata/pull/11861)), and a follow-up in 0.1 to 0.2 s.

## Several conversations

With the layer split a parked conversation now keeps both stages (E1367). Going back to a 16K-token chat takes 0.30 to 0.43 s to the first token; reading it again takes 7.5 s. With CPU experts off the text after a restore was identical in five of five cases.

## Run it

1. Build the branch (commands in [patches/strata/README.md](../patches/strata/README.md)).
2. Take [`mistral-5-nano.json`](../patches/strata/configs/mistral-5-nano.json) and fill in the paths.
3. Point `NCX_ROCBLAS_TUNING` at [the table](../patches/strata/rocblas-tables/nemochonk-gfx1030-rocblas-5.6.0.8d1ae90e.txt). It is valid for gfx1030 with rocBLAS 5.6.0.8d1ae90e only; on another build the engine says so and uses rocBLAS's own choice.
4. Check the engine log: `KV cache type: q8_0` twice, one `NCX_MQA_R2`, one `NCX_IDX_R2`, one `NCX_ROCBLAS_TUNING` and one `NCX_PF_CPU=4` line for each card, one line each for `NCX_HIP_IQ_2D=1`, `NCX_TRUNK_I8=1`, `NCX_TRUNK_I8_REUSE=1`, `NCX_PP_AUTO=1` and `STRATA_DENSE_I8_SKIP_K: 1 K value(s) kept on FP16`, and `copy windows: up to 256 drafts` for each card. `NCX_OVERLAP` prints nothing; with it each card seeds about 100 fewer hot experts.
5. For the exact FP16 prompt path, leave out `NCX_TRUNK_I8`, `NCX_TRUNK_I8_REUSE` and the `STRATA_DENSE_I8_*` lines. `NCX_PF_CPU=4` alone still gives about 5% at 128K.

On one card leave out `--layer-split`, `--split-device`, `NCX_TMAX` and `NCX_ELASTIC_POOL`, and set `NCX_SERVE_SUPER=1`.

## Limits

- One request at a time.
- The int8 trunk is lossy (see Accuracy). It only runs while a prompt is read; writing uses the same arithmetic as before.
- One reading we cannot explain: in the go-live check of 12-30 the first 16K prompt after the first cold start read at 1,861 tok/s (the next one 3,529; the second cold start 3,426 and 3,494). It did not happen again and we have not looked for the cause (E1486).
- `NCX_PF_CPU=4` was balanced on this machine only (two cards sharing a 6-core CPU); 8 was slightly lower and 16 clearly slower.
- The model thinks before it answers; do not set a small output limit.
- With thinking on, it read a large 5-digit number in a picture with one digit doubled in 9 of 18 tries. Without thinking, or asked to read character by character, it was right. Normal print was right in 18 of 18. The cause is unknown (E1370).
- Long outputs are not the same from run to run, with or without drafts. For an A/B use `--spec 0`, which repeated exactly here.
- `NCX_OVERLAP=1` helps with two cards and not with one (see the standard benchmark).
- Not measured: two users at once, real smaller cards (the kernels were only run with compute units masked off to 36 and 30 groups), accuracy past 4,096 tokens other than the found codes.
- With `NCX_ELASTIC_POOL` the card must keep free memory (384 MiB by default); the reason is not understood.
- Tested only on RX 6900 XT under Linux, ROCm 10.0.

## Whose work this is

- Layer split across two cards: [#10694](https://github.com/Niko1221/Strata/pull/10694) (ShualYearot). We opened it to the HIP build and GGUF files.
- RDNA2 prompt and decode kernels: [#11686](https://github.com/Niko1221/Strata/pull/11686), [#11609](https://github.com/Niko1221/Strata/pull/11609), [#11685](https://github.com/Niko1221/Strata/pull/11685), [#11698](https://github.com/Niko1221/Strata/pull/11698) (Alon-W).
- 2D expert kernels for long prompts: [#11918](https://github.com/Niko1221/Strata/pull/11918) (Alon-W); we made the token order inside a group fixed and skip padding waves. Decode kernels: [#11923](https://github.com/Niko1221/Strata/pull/11923), [#11941](https://github.com/Niko1221/Strata/pull/11941), [#11912](https://github.com/Niko1221/Strata/pull/11912), [#11932](https://github.com/Niko1221/Strata/pull/11932) (Alon-W).
- Long verify windows for answers that repeat the request: [#11637](https://github.com/Niko1221/Strata/pull/11637) (ShualYearot); we opened it to HIP and the layer split. Lossless rejection sampling for drafts ([#11838](https://github.com/Niko1221/Strata/pull/11838), abenzerps) is in the tree and not used in the config.
- Picture cache: [#11861](https://github.com/Niko1221/Strata/pull/11861) (ibbobud). The encoder on the GPU was first proposed in [#10758](https://github.com/Niko1221/Strata/pull/10758) (pro100andrey).
- The one-wave kernel layout follows [#10118](https://github.com/Niko1221/Strata/pull/10118) (WhatIsMyOldUserName).
- The slowdown with depth on AMD was reported in [#11642](https://github.com/Niko1221/Strata/issues/11642) (HermesVC). unixyo has kernels for the same steps on a public branch ([#11490](https://github.com/Niko1221/Strata/issues/11490)), and so does Alon-W in [#11928](https://github.com/Niko1221/Strata/pull/11928); the comparison is above.
- Ours: the two kernels above ([#12017](https://github.com/Niko1221/Strata/pull/12017), [#12018](https://github.com/Niko1221/Strata/pull/12018)), elastic K/V with the layer split, the rocBLAS solution table for the FP16 trunk products, the K/V type fix, `--vision-mode borrow`, parking with the layer split, and the timing probes.
