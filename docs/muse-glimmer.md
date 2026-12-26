# Muse-Glimmer 1.5 30B on two RX 6900 XT, with Strata

[中文](muse-glimmer.zh-CN.md) · [← README](../README.md)

**Result (2026-12-25):** the dense 30B model (GSQ-RCO IQ3_S) with its DFlash-2 drafter reads a 16K prompt at **925 tok/s** and writes at **59 tok/s** after it, on two cards. Upstream `main` with its defaults does 127 and 15.6 on the same two cards, or 129 and 24.6 without its drafter. One card with our branch: 447 and 41.

The code is the branch [`Vop3p/Strata:glimmer-rdna2`](https://github.com/Vop3p/Strata/tree/glimmer-rdna2), the same as [patch 0021](../patches/strata/README.md). Every switch is off by default, and none of it is in upstream yet.

## Strata's standard benchmark (E1331)

standard-v1, temperature 1.0, reasoning `xhigh`, 131,072-token context, medians of three requests.

| | upstream `main`, two cards, defaults | `main` without drafts | ours, two cards (two runs) | ours, one card |
|---|---:|---:|---:|---:|
| prompt 4K, tok/s | 129 | 132 | 748 / 743 | 454 |
| prompt 16K, tok/s | 127 | 129 | **925 / 920** | 447 |
| decode, short prompt | 17.1 | 27.8 | 64.0 / 63.5 | 47.2 |
| decode after 4K | 15.2 | 25.1 | 56.8 / 56.6 | 42.1 |
| decode after 16K | 15.6 | 24.6 | **59.2 / 58.8** | 41.2 |
| sanity checks | 11/12 | 11/12 | 11/12, 11/12 | 11/12 |
| whole suite | 16 min 16 s | 14 min 19 s | 3 min 9 s / 3 min 10 s | 5 min 9 s |

Read this table with three limits in mind:
- `main` writes faster without its drafter here: 15 drafts a round are slow on this card. Against that column we write 2.3 to 2.4 times as fast. Each `main` setting ran once (E1331, E1338).
- `main` used `--kv auto`, ours `--kv q8_0`.
- The runner marks all five runs nonconforming: it counts Glimmer's prefix reuse as an error, and the files were not hashed by the runner.

The same data went upstream as [#11688](https://github.com/Niko1221/Strata/pull/11688).

## Longer prompts

Our own greedy test, two cards, int8 K/V, no drafter (E1322b, E1325):

| Prompt | 4K | 16K | 48K | 128K |
|---|---:|---:|---:|---:|
| before the RDNA2 attention, tok/s | 750 | 577 | 367 | 190 |
| with it, tok/s | **1,051** | **1,018** | **930** | **764** |

After a 127K-token prompt the model still writes at 38 tok/s (E1332, one request).

## Decode by kind of text

Two cards, 7 drafts a round (E1329):

| Text | tok/s |
|---|---:|
| short prose | 66 |
| summary of a document | 64 |
| code | 85 to 108 |

Without the drafter it is 45 tok/s after 4K and 42 after 48K (E1327). Seven drafts were the best setting overall: 4 was slightly faster on prose, 15 was slower everywhere. Temperature 1 ran at the same speed as temperature 0 (E1330).

## Pictures

A picture is encoded on card 1, one layer at a time, and the memory is freed afterwards (E1334). Card 1 needs about 260 MiB more while it runs.

| Picture | CPU | card 1 |
|---|---:|---:|
| 900x300 | 12.6 s | 3.1 s |
| 1280x720 or 2560x1440 | about 41.5 s | **8.5 s** |

22 of 2,379 picture tokens differ from the CPU result by more than our own limit (cosine below 0.999, lowest 0.985). Upstream's GPU path gives the same values. The cause was not looked into; the test pictures were read correctly.

## Several conversations, and going back

`--conversation-cache-mib 24576` keeps conversations in system RAM when another one needs the cards (E1336). It also saves the sliding window at the end of every prompt, so the engine can go back to an earlier turn. Seconds from request to the end of a short answer, two cards:

| Case | off | on |
|---|---:|---:|
| back to an 18K-token chat after another one | 19.0 s | **0.5 s** |
| back to a 10K-token chat | 11.9 s | 0.8 s |
| back two turns and ask something else | 5.9 s | 1.0 s |
| back to a chat with a picture | 5.3 s | 0.7 s |
| new chat with a 19K start seen in two chats before | 26 s | 6.7 s |

The second chat with the same start is about 2 s slower, because its shared part is saved then. A long answer was identical whether the chat had stayed on the card or had been parked and restored. Speed otherwise and VRAM use did not change; an 18K chat takes about 0.5 GB of RAM. Parked chats are lost when the engine stops.

## What made it faster

| Switch | What it does | Effect measured here |
|---|---|---|
| `STRATA_GLIMMER_I8_PREFILL=2` | prompt products in int8 on the GGUF rows; drafts and verification read the weights once for up to 16 columns instead of once per 3 | a draft round fell from 84 to 42 ms (E1329) |
| `STRATA_GLIMMER_PA_RDNA2=2` | attention on packed FP16 dot products, one wave per query and K/V head (after #10118) | the kernel alone 8 to 12x; 128K prompt 190 to 764 tok/s |
| `STRATA_GLIMMER_DP=1` | the two cards take the prompt's chunks in turn | prompt about 1.9x (E1322) |
| `STRATA_GLIMMER_TP=1` | each card computes half of the output rows of a decode step | decode without drafts 1.38 to 1.45x (E1326) |
| `STRATA_GLIMMER_VISION_CARD=1` | pictures on card 1, freed after each | see above |
| `--draft-k 7` | upstream silently uses 15 on AMD | fix sent as [#11689](https://github.com/Niko1221/Strata/pull/11689) |

Accuracy: teacher-forced NLL of each step against the path it replaces moved by at most 0.003, on 3K prompts and, for attention and decode, also after 31K tokens. In our greedy tests one card and two cards wrote the same tokens.

## Run it

1. Build the branch (commands in [patches/strata/README.md](../patches/strata/README.md)).
2. Take [`muse-glimmer.json`](../patches/strata/configs/muse-glimmer.json) and fill in the paths. `--gpus 1` is right: each card holds the whole model.
3. The picture file must be the one from ISTA-DASLab's GGUF repository. Unsloth's file has the same name but different contents.

On one card, leave out `STRATA_GLIMMER_DP`, `STRATA_GLIMMER_TP` and `STRATA_GLIMMER_VISION_CARD`.

## Limits

- Without `--conversation-cache-mib`, removing more than about 2,000 tokens from the end of a conversation makes the engine read all of it again.
- One request at a time; a second one waits.
- Even at low effort the model may think for 500 to 1,100 tokens, so do not set a small output limit.
- Tested only on RX 6900 XT under Linux. Golden-36 was not run.

In an 8-minute mixed run, 68 requests finished with no error and no stall (E1332).
