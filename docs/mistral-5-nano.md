# Mistral 5 NemoChonk Nano (95B-A7B) on two RX 6900 XT, with Strata

[中文](mistral-5-nano.zh-CN.md) · [← README](../README.md)

**Result (2026-12-26):** the 95B mixture-of-experts model (GSQ-RCO IQ3_S, 512K-token context configured) reads a 16K prompt at about **2,230 tok/s** on two cards and a 488K-token prompt at **2,240 tok/s** on average. It writes at **80 to 100 tok/s** with greedy decoding (64 to 68 when sampling at temperature 1). Upstream 0.2.44 runs this model on one AMD card only: 575 tok/s at 16K and 64 to 68 tok/s written.

The code is the branch [`Vop3p/Strata:nemochonk-rdna2`](https://github.com/Vop3p/Strata/tree/nemochonk-rdna2), the same as [patch 0022](../patches/strata/README.md). Much of it is other people's open pull requests, merged and opened to AMD; the list is at the end. Our own switches are off by default, and none of this is in upstream yet.

Unless a section says otherwise, the numbers are our own greedy tests (temperature 0), most of them one run. Strata's standard benchmark, which samples at temperature 1, is in its own section below.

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

## Strata's standard benchmark

`strata bench run` standard-v1, 131,072-token context, temperature 1.0, reasoning `xhigh`, 512-token cap, medians of three (E1377, 2026-12-27). The four runs finished 21 of 21 requests and passed 12 of 12 sanity checks.

| | upstream `464a7bde8`, one card | our branch, one card | our branch, two cards (run 1 / run 2) |
|---|---:|---:|---:|
| prompt 4K, tok/s | 618 | 1,304 | 1,594 / 1,595 |
| prompt 16K, tok/s | 575 | 1,239 | 2,355 / 2,357 |
| first token after 16K, s | 21.1 | 9.9 | 5.2 / 5.2 |
| written, short prompt, tok/s | 61.2 | 62.1 | 67.8 / 67.9 |
| written after 4K / 16K | 58.7 / 58.7 | 58.8 / 58.9 | 64.3 / 63.7 |
| whole suite | 3 min 52 s | 2 min 42 s | 2 min 6 s |

Two cards against upstream: 2.6x at 4K, 4.1x at 16K, 8 to 11% more written. Upstream ran with its default K/V, ours with `--kv q8`; upstream and our one-card build were run once.

Writing here is 64 to 68 tok/s, not the 80 to 100 of the greedy tests: at temperature 1 the drafts give nothing. We have not looked into why.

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

Both of ours are now upstream pull requests, each against `main` and off by default: [#12017](https://github.com/Niko1221/Strata/pull/12017) (indexer) and [#12018](https://github.com/Niko1221/Strata/pull/12018) (attention). On upstream `main` with one card, switch off against on, 10 pairs (E1381):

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

## Writing

Writing did not double with the second card, and we stopped trying (E1356 to E1366).

- One token takes about 14.7 ms. About 8 ms of that is reading weights, which is limited by memory bandwidth. The rest is about 500 small kernels per card and the gaps between them.
- With the layer split the two cards take turns, so each is idle half of the time. Giving the idle card the routed experts would save at most 20%, and the handover between cards costs most of that.
- Deeper drafts did not help: 33 to 50% of drafted tokens are accepted, and longer chains rarely survive.
- Drafting every round (`NCX_SPEC_MTPGATE=0`) gave 10 to 11%.
- At temperature 1 the standard benchmark writes at 64 to 68 tok/s, the speed without drafts. Whether drafts run at all there was not checked.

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
3. Check the engine log: `KV cache type: q8_0` twice, and one `NCX_MQA_R2`, one `NCX_IDX_R2` and one `NCX_ELASTIC_POOL` line for each card.

On one card leave out `--layer-split`, `--split-device` and `NCX_TMAX`.

## Limits

- One request at a time.
- The model thinks before it answers; do not set a small output limit.
- With thinking on, it read a large 5-digit number in a picture with one digit doubled in 9 of 18 tries. Without thinking, or asked to read character by character, it was right. Normal print was right in 18 of 18. The cause is unknown (E1370).
- Long outputs are not the same from run to run, with or without drafts. For an A/B use `--spec 0`, which repeated exactly here.
- Not measured: two users at once, real smaller cards (the kernels were only run with compute units masked off to 36 and 30 groups), accuracy past 4,096 tokens other than the found codes.
- With `NCX_ELASTIC_POOL` the card must keep free memory (384 MiB by default); the reason is not understood.
- Tested only on RX 6900 XT under Linux, ROCm 10.0.

## Whose work this is

- Layer split across two cards: [#10694](https://github.com/Niko1221/Strata/pull/10694) (ShualYearot). We opened it to the HIP build and GGUF files.
- RDNA2 prompt and decode kernels: [#11686](https://github.com/Niko1221/Strata/pull/11686), [#11609](https://github.com/Niko1221/Strata/pull/11609), [#11685](https://github.com/Niko1221/Strata/pull/11685), [#11698](https://github.com/Niko1221/Strata/pull/11698) (Alon-W).
- Picture cache: [#11861](https://github.com/Niko1221/Strata/pull/11861) (ibbobud). The encoder on the GPU was first proposed in [#10758](https://github.com/Niko1221/Strata/pull/10758) (pro100andrey).
- The one-wave kernel layout follows [#10118](https://github.com/Niko1221/Strata/pull/10118) (WhatIsMyOldUserName).
- The slowdown with depth on AMD was reported in [#11642](https://github.com/Niko1221/Strata/issues/11642) (HermesVC). unixyo has kernels for the same steps on a public branch ([#11490](https://github.com/Niko1221/Strata/issues/11490)), and so does Alon-W in [#11928](https://github.com/Niko1221/Strata/pull/11928); the comparison is above.
- Ours: the two kernels above ([#12017](https://github.com/Niko1221/Strata/pull/12017), [#12018](https://github.com/Niko1221/Strata/pull/12018)), elastic K/V with the layer split, the K/V type fix, `--vision-mode borrow`, parking with the layer split, and the timing probes.
