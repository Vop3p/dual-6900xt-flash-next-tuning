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

## Update (2026-12-30): the dense int8 weight rows at an odd multiple of 128 bytes

**Result:** one switch, `STRATA_DENSE_I8_WPAD=1` (patch [`0023`](../patches/strata/README.md), 24 lines), reads prompts 1.5 to 3.9% faster with the same output byte for byte. In production since 12-30.

| Prompt, tok/s (two requests per size) | 4K | 16K | 32K | 128K |
|---|---:|---:|---:|---:|
| off, run 1 | 3,995 / 3,768 | 6,183 / 6,252 | 6,235 / 6,272 | 6,283 / 6,264 |
| on, run 1 | 4,150 / 3,919 | 6,252 / 6,341 | 6,406 / 6,409 | 6,382 / 6,363 |
| off, run 2 | 3,977 / 3,761 | 6,159 / 6,194 | 6,281 / 6,301 | 6,283 / 6,266 |
| on, run 2 | 4,130 / 3,899 | 6,266 / 6,324 | 6,388 / 6,396 | 6,376 / 6,361 |
| on against off | +3.9% | +1.6% | +2.0% | +1.5% |

Same binary, the production config, parallel 1, each run a cold start (E1475). The text of all 8 requests is identical in the four runs; decode is 145 to 178 tok/s in all of them.

- **Why:** the dense W8A8 product quantized the weight in place, so its int8 rows sat 2K bytes apart. On gfx1030, when many waves read many rows at the same column, the read gets slower with every factor of 2 in (row stride / 128 bytes). The rows now go to a buffer with a row stride that is an odd multiple of 128 bytes. We measured the rule (E1474 to E1478) and do not know which cache level causes it.
- **Flash-Next:** the same switch changed its prompt speed by less than 0.2%, so it is off there. We have not looked into why.
- **Also tried on 12-30:** `STRATA_PCIE_SIDE=1`, which upstream 0.2.46 turned on again for RDNA2. Here Flash-Next wrote 4 to 8% slower with it and Qwen4 did not change (E1482), so both stay without it.

## Several requests at once (2026-12-25)

**Result:** with production's two slots, two requests together write **205 tok/s** against 130 for one. Two agent chats of 33K to 50K tokens each get their first token after a median of 1.7 s. Four slots are not recommended here: they gain only on short texts, and two agent chats were slower with them.

Production binary (0.2.42, patch 0020) and [`configs/qwen4-35b.json`](../patches/strata/configs/qwen4-35b.json), two cards, temperature 0, no thinking (E1342). Two cold starts per setting; ranges where they differ.

| | `parallel: 2` (production) | `parallel: 4` |
|---|---:|---:|
| 1 story of 350 words, tok/s | 130 | 121-124 |
| 2 stories together, total tok/s | **205** | 191 |
| 4 stories together, total tok/s | 212 (two wait) | **273-276** |
| 2 agent chats, five turns each, total time | **21 s** | 29-32 s |
| first token, median | **1.7 s** | 2.8-2.9 s |
| 4 agent chats, five turns each, total time | 50-55 s | 49-53 s |
| first token, median / slowest | 3.6-5.1 / 13.6-18.3 s | 4.8-5.6 / 8.3-12.7 s |
| answers with the right number, 4 chats | **20 of 20, twice** | **15 of 20, twice** |

An agent turn adds about 3,000 tokens and asks for up to 300. The total times with four chats are not a fair race: the chat that went wrong answered in two tokens.

**One chat went wrong with four slots.** One of the four chats replied only "OK" to every question, in all three runs with four slots, and in none of the two runs with two. Its first message had asked for "OK", so it may be copying itself, but the same chat was fine with two slots.

We looked for an engine fault and found none (E1343, E1344). The first word comes from the prompt read, before a slot takes over. For this chat "OK" already had a 19% chance with two slots; with four it was 57% and won. Four slots leave less VRAM, so prompts are read in other chunk lengths, and that alone moves the first-token probabilities: it does so with our patches and without them. Once it had said "OK", the chat copied itself.

The first token of eight chats, read once in long and once in short chunks (`--prefill` 16384 and 4096; E1344, E1345, E1347):

| Build | Median KL | Largest | Same first token | Read, 35K prompt |
|---|---:|---:|---:|---:|
| production | 0.57 | 2.5 | 3 of 8 | 5,860 tok/s |
| production, FP16 products off (`STRATA_HIP_PROMPT_F16=0`) | 0.34 | 0.8 | 5 of 8 | 2,560 |
| upstream 0.2.42, unpatched, its defaults | 0.90 | 3.6 | - | - |
| the same, its RDNA2 speed-ups off | 0.37 | 3.6 | 4 of 8 | 2,489 |
| the same, FP16 products off too | 0.30 | 1.5 | 3 of 8 | 1,615 |

Runs with the same settings are identical. Layer by layer (E1346, one prompt), the first difference comes from the FP16 matrix products, whose results depend on how many rows they take at once. Without them it starts a thousand times smaller, and still grows to the same 14% at the last layer. So we keep FP16: turning it off costs more than half the read speed (it also turns our int8 products off) and does not make the answers settle. This is about how steady the first word is, not how accurate it is: [Precision](#precision-of-the-int8-expert-path) below has the accuracy figures. We have not compared with an independent implementation layer by layer, so a fault common to all these builds is not ruled out.

### What the settings do

| Setting | What it does |
|---|---|
| `"parallel": 2`, `--batch-mtp` | two slots, one per pipeline group, each with its own drafts |
| `STRATA_PIPED_MTP=2` | both groups draft while they share the two cards |
| `STRATA_PIPED_CONCURRENT=1` | a new prompt is read while the other request goes on writing |
| `STRATA_CONC_READ_CHUNK=2048` (ours) | such a read takes smaller chunks, so it borrows less of the expert cache from the request that is writing |
| `STRATA_SLOT_ROPE_SHARE=1` (ours) | the slots share one position table, which leaves room for more experts at a 1M context |
| `--expert-profile` | fills the cache with the experts agent work uses most |
| `--conversation-cache-mib`, `--conversation-spill-dir` | chats without a slot wait in RAM or on the SSD instead of being read again |

`STRATA_CONC_READ_CHUNK` together with the hot-expert profile gave four agents 13 to 20% more tok/s on 12-07 (E1050, an older build with four slots). Today's single comparison at four slots, with and without it, showed no clear difference.

Not better here: upstream's `STRATA_SLOT_READ`, `_WIDE` and `_AHEAD`. With two chats of about 50K tokens the first token came two to three times later (E1340), because our prompt path reads a turn of 640 tokens faster than eight rows at a time.

Data: [`qwen4-35b-concurrency-e1342.csv`](../data/qwen4-35b-concurrency-e1342.csv).

## Tried 12-23, rolled back 12-24: tensor-parallel decode for a single request

**Result:** both cards computing every layer together is faster on hard-to-predict text and slower on real agent sessions, so production went back to the pipelined layer split ([`prod/v0238`](https://github.com/Vop3p/Strata/tree/prod/v0238), patch 0018). The code stays on [`prod/v0238-tp`](https://github.com/Vop3p/Strata/tree/prod/v0238-tp).

| tensor parallel against the layer split | change |
|---|--:|
| two recorded agent sessions replayed, 36 turns, 18K–97K context, total time (E1309) | **2.7% slower** (383.4 / 383.7 → 395.5 / 392.4 s) |
| of that, the session with a 12.7K-token copy / the other one | 5.4% slower / 0.9% faster |
| the copy-heavy reply | 362–365 → 296 tok/s |
| time to first token, all turns | 7% later |
| 12 synthetic tool-loop turns, 50K / 128K, total time (E1304) | 10.9% / 5.9% faster |
| 600-token replies (E1303) | decode +9 to +13% |
| 256-token replies after a fresh prompt (E1307) | decode −2 to −10%, prompt −1 to −6% |
| two requests at once (E1303) | −1 to −2% |

Two cold starts per arm. Session totals are normalised to the recorded reply lengths; the texts differ between arms.

**Why it loses there:** about 80% of the draft tokens were accepted in those sessions, against 58% in the synthetic turns. When drafts are right, the pipeline works on two windows at once: in the copy-heavy reply it finished one every 12.8 ms. Tensor parallel runs them one after another, 16.7 ms to verify plus 2.4 ms to draft. It cannot halve a window either: by estimate about a quarter of the work is done on both cards, plus about 80 exchanges.

**Why short replies were slow:** a prompt read empties the slots that hold the expert copies, and refilling them was queued right before each verify window. Moving the refill beside the draft, 12 copies at a time, removes that: 58–71 → about 0 ms a turn, and replies of 60–300 tokens go from 163–164 to 174–177 tok/s (E1311, E1312). Total time was still about 0.9% behind the layer split, comparing runs from two different days. That change is not published.

**What stays:** `vision.elastic_idle_s: 1`. The picture encoder returns its VRAM after 1 s instead of 120 s; a new picture takes about 1 s longer (E1306).

**What the rollback costs:** a cold start takes 71–75 s instead of 37–48 s, and long hard-to-predict replies lose the 9–13%.

Data: [`turns`](../data/qwen4-35b-tp-turns-e1304.csv), [`load`](../data/qwen4-35b-tp-load-e1303.csv), [`pictures`](../data/qwen4-35b-picture-idle-e1306.csv), [`benchmark`](../data/qwen4-35b-benchmark-e1307.csv). The recorded sessions are private, so only their totals are given.

## Update (2026-12-22): production on Strata 0.2.38 (since 12-25 on 0.2.42, same speed: [linux-dual-6900xt.md](linux-dual-6900xt.md))

**Result:** Qwen4 (Q4_K_S) runs on upstream **v0.2.38** plus our patches (branch [`Vop3p/Strata:prod/v0238`](https://github.com/Vop3p/Strata/tree/prod/v0238), patch [`0018`](../patches/strata/README.md)). Short prompts are read faster, the rest is the same.

| | before (0.2.17 + patches) | 0.2.38 + patches | |
|---|---:|---:|---:|
| prompt 4K, tok/s | 3,487–3,541 | 3,665–3,922 | **+8%** |
| prompt 16K | 5,889–6,032 | 6,053–6,165 | +2% |
| prompt 32K | 6,216–6,238 | 6,247–6,282 | +0.5% |
| decode after them | 147–168 | 159–178 | texts differ |

Two cold starts per build, one request at a time. On three short requests whose text is the same on both, a decode window takes 3.6 to 7.7% less time. NLL is within noise (−0.019), the sanity questions that fail are the same ones, and 0 stalls. Later the same day three fixes went in that do not change the arithmetic: the expert table upload has its own stream, a kept cache loan is checked against the next segment's length, and the table is uploaded again after a loan is returned.

**Full curve on the production build (E1299, 12-23):**

| | 4K | 16K | 32K | 128K |
|---|--:|--:|--:|--:|
| prompt tok/s, median | **3,850** | **6,173** | **6,290** | **6,265** |
| prompt, range | 3,734–3,960 | 6,136–6,234 | 6,274–6,301 | 6,254–6,268 |
| decode tok/s, median | 174 | 165 | 161 | 150 |

Two cold starts × two runs, one request at a time, 256 generated tokens, 0 stalls. Data: [`data/qwen4-35b-benchmark-e1299.csv`](../data/qwen4-35b-benchmark-e1299.csv).

**Settings:** the 12-19 ones plus `STRATA_HIP_DYNAMIC_QUEUES=1`, `STRATA_GFX103_DEFAULTS=0`, `STRATA_HIP_VMM=1`, `STRATA_HCP_CSGPR=1`, `STRATA_DENSE_I8_ROT_BLOCK=512` and `STRATA_DENSE_I8_ROT_BLOCK_K=8192:128`. The published json was from 12-04 until now; it is the current one again: [`qwen4-35b.json`](../patches/strata/configs/qwen4-35b.json).

## Update (2026-12-21): the production patches on Strata 0.2.36 (superseded by 0.2.38, above)

**Result:** the Qwen4 engine replayed onto upstream **v0.2.36** (branch [`Vop3p/Strata:prod/v0236`](https://github.com/Vop3p/Strata/tree/prod/v0236), patch [`0017`](../patches/strata/README.md); the same branch as Flash-Next) matches production. Prompt at 4K / 16K / 32K, two pairs (production P / migrated M, cold start each, parallel 1): P 3,538–3,572 / 6,015–6,074 / 6,276–6,316, M 3,583–3,781 / 6,017–6,076 / 6,291–6,318: **4K about +3%, 16K and 32K within ±0.5%**. Decode is the same range (M 153–173, P 151–178). 0 stalls in four arms; the 12-question gate fails the same four questions on both (8/12); `reasoning_effort` medium / high / unset all answer.

The output is not byte-identical: upstream changed parts of the Qwen4 path. On the probe (8 chats, 4,072 scored positions) mean NLL is 4.3007 against 4.3111 (−0.010; paired 95% interval −0.056 to +0.036, inside the noise floor). Two runs of the migrated build are byte-identical, so the difference is the code, not run-to-run noise.

Also on the branch: **`STRATA_HCP_CSGPR=1`** (the persistent hyper-connection kernel's last stage reads its weights through scalar registers): Qwen4 decode +1.3–1.6% in two pairs, byte-identical output (E1269f); the migration json turns it on for both models. The settings the migration needs (`STRATA_HIP_DYNAMIC_QUEUES=1` above all) are listed in [linux-dual-6900xt.md](linux-dual-6900xt.md).

## Update (2026-12-20): the prompt loan sized for the read, and a smaller draft pack

Two production changes since the 12-19 section. Neither changes the output.

**The loan sized for the read (`STRATA_LOAN_FIT=1`, production since 12-19 21:26).** A data-parallel read borrowed a K/V staging pool and a foreign session sized for `--max-context` (1M), whatever the prompt length. Both are now sized for the read's end, rounded up to 16,384 cells. Effects:

- Loan per card: 4,798 → 2,874 MiB at 16K and 6,972 → 5,064 MiB at 32K (K/V staging 1,120 → 81 MiB, foreign session about 1,020 → 136 MiB).
- Refill afterwards, both cards: 1,171–1,196 slots (72–74 ms) → 0 at 16K; 3,903–3,928 (238–240 ms) → 1,504–1,530 (93–95 ms) at 32K.
- First token: **16K 2.829 → 2.734 s (−3.4%)**, **32K 5.512 → 5.349 s (−3.0%)**. Two pairs, same direction; decode the same tier; all 16 texts identical across the four arms (E1232).

That A/B ran at parallel 1. At the production parallel 2, the conversation slots take part of the main card's spare room (1,488 spare slots instead of 2,305), so some refill remains after a read: 560–799 slots at 16K, 3,310–3,550 at 32K (E1236).

**A smaller draft pack (production since 12-20 13:54; the idea is from [WUDANMU00/strata-rdna2-boost](https://github.com/WUDANMU00/strata-rdna2-boost)).** The draft pack carried a full `token_embd` and `output` table (1.03 GiB) that the draft layer never reads. Without them, the draft layer takes **927 MiB of VRAM instead of 1,958** and the last card gains 650 cache slots. On two cards all hot experts were already resident, so speed is unchanged: prompt 3,601 / 6,127 / 6,337 → 3,594 / 6,131 / 6,323 at 4K / 16K / 32K, and 7 of 7 texts and every accepted-draft count are identical (E1253). On one card the extra 629 slots raise the decode hit rate by 0.8–1.1 points; prompt reads are +0.4–1.5% faster (2,860 / 3,268 / 3,328 / 3,371 at 4K / 16K / 32K / 64K) and decode is the same tier. Production check: two starts per slot, correct answers, the last card still not low on VRAM (E1259).

**The layer split stays at 23.** With the card's room changed, we re-measured the split on the trimmed pack.

| Split | Config | 4K prompt | Decode |
|---|---|---|---|
| 22 | parallel 1 (E1257) | +1.8% | −0–0.3% |
| 22 | production config (E1258) | +1.2% | −0–0.6% |
| 24 | parallel 1 (E1257) | −0.8% (32K −1.0%) | −0.1–0.8% |

All hot experts fit with every split. Moving one layer to the first card trades prompt reads for decode, and neither trade reached the bar. A fit of the 12-18 split data had predicted +0.7% decode at 24 (an estimate); the measurement went the other way, so that model is missing a term.

**Source for this section:** both switches are in [`patches/strata/0015`](../patches/strata/README.md) (`STRATA_LOAN_FIT`) and [`0016`](../patches/strata/README.md) (`STRATA_MTP_TRIM_TAIL`, which does the same trimming in code; not measured; production uses the trimmed pack instead). Production = the 12-19 settings + `STRATA_LOAN_FIT=1`, with `--mtp` pointing to the trimmed pack.

## Update (2026-12-20): one card

**Result:** the same build on **one** RX 6900 XT (16 GB) reads a prompt at **2,817 / 3,254 / 3,311 / 3,353 tok/s** at 4K / 16K / 32K / 64K and decodes at **121–128 tok/s**. That is 54% of the two-card read at 32K and 72–81% of the two-card decode.

| Q4_K_S, one card | 4K | 16K | 32K | 64K |
|---|--:|--:|--:|--:|
| prompt tok/s | 2,817 | 3,254 | 3,311 | 3,353 |
| decode tok/s | 121 | 128 | 123 | 122 |
| decode expert-cache hit | 95.5% | 97.5% | 97.7% | 98.0% |
| two cards, prompt / decode (E1216) | 3,634 / 168 | 5,907 / 162 | 6,135 / 152 | — |

One card holds 6,463 of the 10,240 experts (63%), placed by the same hot-expert profile; the prompt read borrows 3,381 cache slots (5.2 GiB) and refills them after. The read gains from the second card because the data-parallel read splits the prompt between the cards. Decode gains less, because on a layer split one card waits while the other runs its layers; the second card mostly removes the 2–4.5% expert misses.

**Setup:** the current production build (patch 0014 plus two later local commits), the two-card config with these changes: one card, no data-parallel switches, parallel 1, no vision, no conversation cache, 217,088-token context. Same protocol as the cards above (benchmark.py, synthetic prompts, 256 generated tokens), **one run per length** on 12-20 (E1251), 0 stalls. Host: Ryzen 5 5600X, DDR4-3200. Data: [`data/qwen4-35b-single-card-e1251.csv`](../data/qwen4-35b-single-card-e1251.csv).

## Update (2026-12-19): the two-card read's head and loan, idle park, conversation cache across a restart

**Result:** a 16K prompt now reads at **5,907 tok/s** (was 5,268, **+12%**), 32K at 6,135 (+5.6%) and 128K at 6,280 (+2.9%); 4K is unchanged at 3,634 and decode is the same tier. In daily use a conversation turn that switches or continues starts **80-190 ms sooner** at 27K because the previous conversation is parked while the engine waits, and a conversation read back from the SSD after a restart answers a 32K prompt in **0.8 s instead of 5.5 s**.

| Q4_K_S | 4K | 16K | 32K | 128K |
|---|--:|--:|--:|--:|
| Prompt tok/s, 12-18 night (E1187) | 3,607 | 5,268 | 5,810 | 6,104 |
| **Prompt tok/s, 12-19 (E1216)** | **3,634** | **5,907** | **6,135** | **6,280** |
| First token | 1.15 s | 2.8 s | 5.5 s | 20.9-21.0 s |
| Decode tok/s (median) | 168 | 162 | 152 | 145 |

| UD-Q4_K_XL | 4K | 16K | 32K | 128K |
|---|--:|--:|--:|--:|
| Prompt tok/s, 12-18 night (E1187) | 3,186 | 4,687 | 5,149 | 5,491 |
| **Prompt tok/s, 12-19 (E1216)** | **3,207** | **5,165** | **5,385** | **5,626** |
| Decode tok/s (median) | 169 | 162 | 150 | 138 |

benchmark.py protocol: parallel 1, two cold starts per file, two reads per length in each, medians; 32 of 32 requests finished, no GPU faults, no stalls, drafts accepted 74%. Every request: [`data/qwen4-35b-benchmark-e1216.csv`](../data/qwen4-35b-benchmark-e1216.csv). 16K gains most because both read changes act on the two-card data-parallel read, which starts at 9,216 tokens; 4K reads on the layer pipeline and is untouched.

**What changed:**

1. **The data-parallel read's alignment head goes through the verify windows (`STRATA_DP_HEAD_WIN=1`).** Each card's part of a two-card read starts with 1-3 tokens before its first full block. Those were read as a layer-pipelined chunk of their own, about 200 ms; through the verify windows they take about 14 ms. 16K -5.6%, 32K -3.0% in an A/B (E1198). Not bit-identical (three tokens take another path); Against a reference read entirely on the layer pipeline, NLL is the same tier (575 positions at 32K; the difference is inside that sample's own spread).
2. **The data-parallel read lends its plan's chunk (`STRATA_DP_LOAN_STEP=1`).** It lent buffers sized for `--prefill` (16,384) although its chunks are smaller, so it evicted more resident experts than it used and refilled them. 16K -6% in an A/B (E1204), bit-identical; the loan drops from 6.9 to 4.8 GB a card.
3. **Idle park (`STRATA_PARK_IDLE_MS=300`).** Before a request that switches conversations, the engine copies the live conversation to the RAM cache (100-170 ms at 27K, on the first token's path). Now it does that after 300 ms without a request, and the next request skips it. Measured with three conversations sharing a system prompt (E1212, E1213, both at parallel 1 and at the production parallel 2): switch and continue requests start 82-190 ms sooner (430-545 ms -> 250-380 ms for a continued turn), texts identical in all arms. A request that arrives while the idle park is running waits for it: at 0.15 s gaps one of eleven requests was 81 ms slower. Production gaps have a median of 1.1 s.
4. **Checkpoint at the restore point (`STRATA_CKPT_AT_RESTORE=1`) and `--prompt-cache-spread`.** A conversation that branches back about 11K tokens re-read 38,770 tokens; it now re-reads 14,784 (6.7 s -> 3.1 s for that turn, E1201).

**Conversation cache across a restart (found by accident).** The SSD tier keeps parked conversations across restarts. In this run the second cold start's spill directory still held the first start's conversations, and benchmark.py sends the same prompts by label, so the second start read them back from the SSD instead of reading the prompt (that run was discarded and repeated with an empty directory; the tables above come from the repeat). What it shows:

| Prompt | First token, cold read | First token after a restart, read back from the SSD | SSD read |
|---:|--:|--:|--:|
| 4,096 | 1.15 s | 0.42-0.46 s | 258-306 ms |
| 16,384 | 2.8 s | 0.58-0.64 s | 399-459 ms |
| 32,768 | 5.5 s | 0.77-0.83 s | 637-683 ms |
| 131,072 | 20.9 s | 2.07 s | 1,785 ms |

Two weak points showed up in the same run. The conversation still in RAM when the engine stopped (the second 128K request) had not been written yet, because the write happens after 30 idle minutes, so after the restart it was read cold (20.95 s). And a 30-token warm-up request read a whole 131K conversation back from the SSD to use 13 of its tokens (1.9 s). The prefix is compared from an in-memory index before the read, but the read has no cost check: any longer prefix than RAM can offer triggers it, while the write side only writes when re-reading would cost more than the round trip. A matching check on the read side is next, then the streamed read of upstream PR [#8512](https://github.com/Niko1221/Strata/pull/8512). Data: [`data/qwen4-35b-ssd-restart-e1216.csv`](../data/qwen4-35b-ssd-restart-e1216.csv).

**Tried and not used:** a layer split moved from 23/17 to 21/19 or 20/20 to balance the 4K/8K pipeline: 4K -2%, but 8K and 16K got 1-4% slower, because every layer moved to the second card takes 256 of its expert slots from the spare slots that its prompt loan uses (E1211-E1212). A shorter data-parallel last chunk (`STRATA_DP_MIN_LAST`) now refuses to run: a last chunk under 4,224 tokens gave non-finite logits (E1208-E1209).

**Source for this section:** branch [`Vop3p/Strata:prod/q4dec-parkidle`](https://github.com/Vop3p/Strata/tree/prod/q4dec-parkidle) = `prod/q4dec-batch` + [`patches/strata/0014-q4dec-parkidle-qwen4-2x6900xt.patch`](../patches/strata/0014-q4dec-parkidle-qwen4-2x6900xt.patch); production adds `STRATA_DP_HEAD_WIN=1 STRATA_DP_LOAN_STEP=1 STRATA_CKPT_AT_RESTORE=1 STRATA_PARK_IDLE_MS=300` and `--prompt-cache-spread` to the 12-18 night settings. Unset, the default path is unchanged.

## Update (2026-12-18, night): short prompts no longer wait for the expert refill, plus three prompt-path kernels

**Result:** a 4K prompt now reads at **3,607 tok/s** (was 2,582, **+40%**), 16K at 5,268 (+21%), 32K at 5,810 (+19%) and 128K at 6,104 (+16%). Decode is unchanged. These are the benchmark protocol's numbers for the live build against the 12-17 table, so the change includes 12-18's prompt attention (patch 0012) as well.

| Q4_K_S | 4K | 16K | 32K | 128K |
|---|--:|--:|--:|--:|
| Prompt tok/s, 12-17 (E1130) | 2,582 | 4,357 | 4,881 | 5,272 |
| **Prompt tok/s, 12-18 night (E1187)** | **3,607** | **5,268** | **5,810** | **6,104** |
| First token | 1.15 s | 3.1 s | 5.7 s | 21.3-21.8 s |
| Decode tok/s (median) | 168 | 166 | 156 | 142 |

| UD-Q4_K_XL | 4K | 16K | 32K | 128K |
|---|--:|--:|--:|--:|
| Prompt tok/s, 12-17 (E1144) | 2,520 | 4,138 | 4,507 | 4,827 |
| **Prompt tok/s, 12-18 night (E1187)** | **3,186** | **4,687** | **5,149** | **5,491** |
| Decode tok/s (median) | 169 | 163 | 152 | 143 |

benchmark.py protocol: parallel 1, two cold starts per file, two reads per length in each, medians; 32 of 32 requests finished, no GPU faults, no stalls. Every request: [`data/qwen4-35b-benchmark-e1187.csv`](../data/qwen4-35b-benchmark-e1187.csv). UD-Q4_K_XL gains less at 4K: its experts are 4.1 GiB larger, so the main card has room for about 1,100 spare slots instead of 2,300 and a 4K read still lends some resident experts (inferred, not broken down).

**What changed, by size of effect:**

1. **Spare slots on the main card (`STRATA_MAIN_CACHE_PAD=1`), most of the 4K gain.** A prompt read borrows expert-cache slots for its buffers and refills the experts it evicted before the first token. A 4K request spent 189 ms of its 1.5 s on that refill over PCIe, and 8K 276 ms. The stage card already kept 2,320 spare slots for this (an earlier fix of ours), but the main card's cache was capped at the profile's size, every slot holding an expert, so every borrowed slot came from a resident expert. The switch gives the main card the same rule: spare slots up to twice the largest chunk's loan, inside the room left after the automatic sizing's reserve. A read up to about 8K now lends no resident expert. Text is identical with the switch on and off; 4K +21%, 8K +20%, 32K +5% on its own.
2. **Fused hyper-connection read (`STRATA_HC_QF=1`).** The norm that reads the hyper-connection state now writes the down projection's int8 activations directly and runs the inject projection, so the FP16 copy is not written and read back. 4K +9.4%, 32K +1.7%, 128K +2.0%. Not bit-identical: the inject differs in the last FP16 bit at 0-15 of 2,048 rows. Source-text NLL over 4,051 positions moved 4.2827 -> 4.2498, inside this protocol's 0.06 noise floor, so no direction is claimed.
3. **Dense int8 split-K and one-read quantization (`STRATA_DENSE_I8_SPLITK=1`, `STRATA_DENSE_I8_QV3=1`).** Narrow dense prompt products (N=256, K=8192) launched 32 tiles on 80 CUs; split-K along K with int32 sums fills the card and gives the same bits. The rotated activation quantization now reads each row once. Bit-identical; 32K +3.3%, 128K +3.8%.

**Tried and not used:** a shorter last chunk for the two-card data-parallel read (`STRATA_DP_MIN_LAST`), so 4K and 8K reads would split across both cards: 4K -21%, 8K -2 to -3%. A data-parallel read stages the other card's layers' weights (735-968 MiB per card) and waits on those copies; 4K is too short to hide them.

**Source for this section:** branch [`Vop3p/Strata:prod/q4dec-batch`](https://github.com/Vop3p/Strata/tree/prod/q4dec-batch) = `prod/q4dec-pa8` + [`patches/strata/0013-q4dec-batch-qwen4-2x6900xt.patch`](../patches/strata/0013-q4dec-batch-qwen4-2x6900xt.patch); production adds the four switches above to the 12-18 settings. Unset, the default path is unchanged.

## Update (2026-12-18): upstream PR #10118's prompt attention, at FP32-level error

**Result:** the prompt's attention now uses the layout of upstream PR [#10118](https://github.com/Niko1221/Strata/pull/10118) (one wave per query and KV head, one cache cell per lane, dot2 instructions) with its two FP16 roundings taken out. Prompt reads are **+4.6% / +6.8% / +8.1%** at 4K / 16K / 32K against the previous production kernel, decode is unchanged, and accuracy is the same tier as an FP32 summation-order change, not better.

| Prompt attention (`STRATA_PROMPT_ATTN_RDNA2`) | Unit error vs FP64, 32K | Kernel, 32K, 2,048 queries | Prompt 4K / 16K / 32K (tok/s) | Decode 4K / 16K / 32K |
|---|--:|--:|--:|--:|
| main's split-and-merge decode kernel | 2.0e-6 | 13.0 ms | not run | |
| `1`, previous production ([#3381](https://github.com/Niko1221/Strata/pull/3381)) | 1.5e-6 | 11.6 ms | 2,561 / 4,337 / 4,864 | 169 / 158 / 157 |
| `3`, #10118's kernel unchanged | 2.0e-3 | 3.9 ms | about +12% at 32K (earlier run) | |
| `6`, one FP16 rounding left | 5.2e-4 | 4.0 ms | 2,713 / 4,773 / 5,444 | 164 / 160 / 163 |
| **`8`, production since 12-18** | **4.6e-6** | **6.4 ms** | **2,678 / 4,633 / 5,258** | 170 / 164 / 155 |

benchmark.py protocol, parallel 1, three alternating cold-start rounds of two reads per length, medians (E1168). Every request: [`data/qwen4-35b-prompt-attn-mode8-e1168.csv`](../data/qwen4-35b-prompt-attn-mode8-e1168.csv).

**Accuracy.** Source-text NLL over 4,051 scored positions: KL median 0.0215 against 0.0219 for the FP32 summation-order change, the top-1 token changes at 486 positions against 485 for that change, intervals cross zero. #10118's unchanged kernel is the same tier on this protocol (KL median 0.0215). 16K retrieval 30 of 30, a 128K needle, two concurrent 16K requests and an image prompt pass; the sanity set gives the production 8 of 12.

**How.** q is stored per (query, head) as an int16 high part plus an int16 remainder, and q·k runs on `v_dot2_i32_i16` (exact integer sums). The V scale is folded into p, and p×scale is stored as an FP16 high part plus its FP16 remainder against the exact V codes. Both parts are needed: the test reports the maximum error, and the two roundings are the same size (q alone 0.4–0.6e-3, p alone 0.3e-3), so removing one barely moves it.

**Source for this section:** branch [`Vop3p/Strata:prod/q4dec-pa8`](https://github.com/Vop3p/Strata/tree/prod/q4dec-pa8) = `prod/q4dec-dppeer` + [`patches/strata/0012-q4dec-pa8-qwen4-2x6900xt.patch`](../patches/strata/0012-q4dec-pa8-qwen4-2x6900xt.patch); set `STRATA_PROMPT_ATTN_RDNA2=8`. Unset, the default path is unchanged.

## Update (2026-12-17, evening): UD-Q4_K_XL on the same build, and where decode time goes

**Result:** UD-Q4_K_XL decodes at the same speed as Q4_K_S on this build and reads prompts 2-9% slower. Both keep 100% of the experts in VRAM and read all 40 layers on the int8 kernels. Posted upstream as [#10156](https://github.com/Niko1221/Strata/issues/10156).

Same binary, same protocol (`benchmark.py`, parallel 1, two cold starts x two runs, range over the four requests). The UD-Q4_K_XL arm drops `STRATA_EXPERT_I8_KQUANTS` and `STRATA_I8_KQ_TILE8`, which only serve Q4_K_S's Q2_K / Q3_K layers. The two files were measured five hours apart in the same boot, not interleaved.

| Prompt | Prompt tok/s, UD-Q4_K_XL | Prompt tok/s, Q4_K_S | Decode, UD-Q4_K_XL | Decode, Q4_K_S |
|---:|---:|---:|---:|---:|
| 4,096 | 2,501-2,528 | 2,564-2,588 | 171.4-172.8 | 168.7-170.6 |
| 16,384 | 4,113-4,149 | 4,346-4,371 | 159.9-162.6 | 150.5-169.7 |
| 32,768 | 4,479-4,522 | 4,864-4,900 | 148.0-156.1 | 148.8-158.3 |
| 131,072 | 4,762-4,890 | 5,193-5,340 | 136.4-145.9 | 138.2-145.8 |

Drafts accepted 74-75% with either file; 0 faults and 0 stalled windows in 32 requests. Q4_K_S stays in production: same decode, faster reads, experts 4.1 GiB smaller, and the same tier on source-text NLL (4.2474 against 4.2608, inside the noise).

**Where a decode window goes (Q4_K_S, `STRATA_PIPELINE_TRACE`, 740 windows, 12.7 ms each).** The trace did not change the speed.

| On the critical path | ms per window | Share |
|---|---:|---:|
| First card | 5.67 | 44.5% |
| Second card | 4.91 | 38.6% |
| Draft chain | 1.61 | 12.6% |
| Rollback drain + host | 0.54 | 4.2% |

- 44% of windows were speculative ones that landed on the path (9.8 ms each); the rest started fresh (15.0 ms).
- The first card idles 2.8 ms a window, almost all of it waiting for the draft chain. The chain is launched only after the previous window's verdict, and each step needs the previous step's residual.
- A draft step is about 1 ms; the head GEMV is 35-40% of it and already reads at about 480 GB/s.
- Replaying the trace with the chain at zero cost gives -10.5% per window, at half cost -6.2%. These are replay ceilings, not measurements of a change.

**Tried and rejected: `--mtp-q4 head`** (draft head as Q4_0, 117 MiB read per step instead of 170). Decode +1.7% at 4K in both pairs, no direction at 32K, acceptance 77% -> 75% at 4K, and the output text changes because different drafts regroup the windows.

**Not started:** launching the chain earlier and skipping the head on forced steps. Together they are worth an estimated 3-4% of decode, not measured; the second gives up the gate that catches a disagreeing forced token. Parked.

**Read and set aside:** two community forks with large claims on RDNA2/RDNA3 (#9239, #9039). Their fast paths are guarded to IQ4_XS + Q4_K, no layer split, or a DFlash2 drafter, so none of it runs in this configuration. Tensor-parallel decode (#9900, two 3090s) measured +2.3-4.7% over a layer split once MTP is on, with 32K reads 2.1-2.2x slower; it is CUDA-only today.

## Update (2026-12-17): the draft layer's prompt K/V, batched on both cards

**Result:** with `STRATA_SPLIT_MTP_BATCH=2` and `STRATA_DP_MTP_PEER=1` a 32K prompt reads **8.0% faster** (4,604 -> 4,972 tok/s), a 16K or 32K prompt before a generation 6.3% faster, 128K 0.8% faster. The target model's logits are byte-identical; only the draft layer's cache is built another way, and drafts are accepted at the same rate (82.7-83.2% against 83.2-83.3%).

| Read (tok/s, parallel 1, 4 reads each) | before | `SPLIT_MTP_BATCH=2` | + `DP_MTP_PEER=1` |
|---|--:|--:|--:|
| 32K | 4,604 | 4,684 (+1.7%) | **4,972 (+8.0%)** |
| 128K | 5,276 | 5,307 (+0.6%) | 5,319 (+0.8%) |
| 16K, then 400 tokens generated | 4,401 | 4,541 (+3.2%) | **4,679 (+6.3%)** |
| 32K, then 400 tokens generated | 4,775 | 4,937 (+3.4%) | **5,075 (+6.3%)** |
| 16K, production config (2 slots), median of 68 | 4,143 | not paired | **4,361 (+5.3%)** |

**What was slow.** In a data-parallel read each card reads half of the chunks. The draft layer lives on one card, and it needs K/V for every prompt row. For the other card's chunks that work ran on the drafter's card (about 0.5 s for a 16K-row chunk), exactly while that card was reading its own chunk, and that card is the critical path of the read. Upstream's batched K/V ("E-9") alone did not help much (+1.7% at 32K), because it only covered the drafter's own card.

**What changed.** The card without the drafter now builds the K/V for its own chunks itself, with the same batched products on its own idle scratch, from copies of the drafter's ten tensors (18.7 MiB). The rows go to the drafter's card in batches of 4,096 (16 MiB of staging there) and are appended on the drafter's stream. Its per-chunk host time fell from about 540 ms to 70 ms, and the drafter's card's read from 6.4-6.5 s to 6.0-6.1 s at 32K. The idea came from the machine's owner: "give both cards a draft area".

**Limits.** One clean pair per slot on the two-slot config (a script error of mine spoiled the other). A read beside a slot that is generating is unchanged (3,813 against 3,812): the change covers whole reads only. Free-generation text can differ, because drafts differ.

**The same build in the benchmark protocol (12-17, E1130):** `benchmark.py` (synthetic prompts, 256 tokens generated, parallel 1), two cold starts x two runs, medians: prompt 2,582 / 4,358 / 4,881 / 5,272 tok/s at 4K / 16K / 32K / 128K, decode 170 / 166 / 155 / 142 tok/s (ranges 169–171 / 151–170 / 149–158 / 138–146), drafts accepted 74–75%. This is a measurement of the current state, not an A/B; the 12-04 numbers in the same protocol (UD-IQ4_XS: prompt 2,398 / 4,222 / 4,772, decode 149 / 136 / 128) differ in quant, draft head and binary. The table above uses plain document reads, which is why its 32K and 128K are slightly higher.

**Also in this build (12-16 evening):** the main slot moved to a Q4_K_S quant (GSQ-RCO) so that every expert layer of the prompt read runs on int8 kernels, with `STRATA_MTP_PREFILL_WIDE=128` and `STRATA_SPLIT_RING_DP=192`: reads 4K / 16K / 32K / 128K 2,782 / 4,402 / 4,657 / 5,258 against about 2,560 / 3,880 / 4,050 / 4,760. Accuracy is the same tier, not better: mean NLL 4.285 against 4.235-4.267 on 4,051 positions (noise floor 0.06), 16K retrieval 0 of 30 wrong; the sanity set went from 10 to 8 of 12, the misses being right values inside a code fence.

**Source for this section:** branch [`Vop3p/Strata:prod/q4dec-dppeer`](https://github.com/Vop3p/Strata/tree/prod/q4dec-dppeer) = `prod/q4dec-pleq8` + [`patches/strata/0011-q4dec-dppeer-qwen4-2x6900xt.patch`](../patches/strata/0011-q4dec-dppeer-qwen4-2x6900xt.patch). Every request of the first four rows: [`data/qwen4-35b-dp-draft-kv-e1124.csv`](../data/qwen4-35b-dp-draft-kv-e1124.csv). During these measurements one card's power controller (SMU) had hung since the day before; after a reboot the steady reads were within 1% of the ones before it.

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
- **Tensor-parallel decode** was estimated at +3% at most for this 3B-active model on PCIe 4.0 x8, so it was not built. **Corrected 12-24:** built and measured; faster on hard-to-predict text, 2.7% slower on real agent sessions, rolled back (top of this page).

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
- **I blamed upstream for a fault that was mine (12-17).** Two slots crashed with the batched draft K/V on; I wrote in a draft PR that upstream's path was unsafe beside a data-parallel read. My own local change was calling the drafter's chunk callback from the other read path's thread. Main ran with 0 faults. I corrected the PR text.
- **I reported "+5-7%" from a build that was corrupting memory**, and had to withdraw it. A number measured beside a fault is not a number.
- **I built a variant for reads beside generating slots without first reading how large those chunks are.** They are 256-512 rows, where batching gains nothing; 45 minutes of GPU for a result the log lines already gave.
- **One card's SMU had hung for a day before I looked at the kernel log.** Its temperature was unreadable and its fan uncontrolled through all of these runs. Check `journalctl -k` and both cards' sensors at the start of every session.
- **I predicted UD-Q4_K_XL would decode 5-15% slower** from an older comparison against IQ4_XS, made when only 98% of its experts fit. On this build it is level. An old A/B does not carry over to a different baseline and residency.
- **I said window overlap was "already on" without saying it covers only about half the windows,** and gave a 7-8% ceiling for the draft chain that left out the fresh windows, which also wait for it (10.5% by replay).
- **I said a smaller draft head would leave the output text unchanged.** Different drafts regroup the windows, and the text differs.
- **My first port of #10118's kernel borrowed a buffer that overlapped the attention gate** when a chunk was large. Every NLL result before the fix (E1153–E1160) was wrong, in both directions, and I nearly reported the upstream kernel as inaccurate. Read the buffer carve of every caller, on both cards' paths, before trusting a precision number.
- **I judged an error source by removing it alone.** The unit test reports a maximum, so with two sources of the same size removing either one shows almost nothing; attribute by keeping one source and making the rest exact.
- **I fixed the refill wait on one card and assumed both were covered.** The stage card had spare slots since 12-16; the main card had none, because its cache is sized on a separate code path. I first attributed the 4K refill to the wrong card. On a layer split, check each card's line in the log and each card's code branch.
- **I credited the spare slots with making 32K output reproducible across starts** without checking the slot counts. The 32K difference comes from the first start having no VRAM calibration, which changes the stage card's slot count; it is on the decode side and still unexplained.
- **I read a truncated log line as a measurement.** I cut log lines at 150 characters and reported that incremental parks reused almost nothing (`reused_kv_bytes=3495`); the full line said 350,306,944. Read one whole line before quoting a number from filtered output.
- **I shared a persistent spill directory between cold starts twice in one day.** Once the SSD tier was back on, the second start adopted the first start's conversations and read 4K at "10,375 tok/s". Every cold start in a benchmark gets an empty spill directory.
- **I copied a benchmark script without its model line (12-19).** The run counted tokens with Flash-Next's tokenizer and had to be repeated (about 10 minutes of GPU).
- **I queued layer-split arms without checking the closed-directions list (12-20).** Splits below 23 had been measured and closed on 12-18. The trimmed pack frees room only on the last card, so it did not change either reason they were closed; the 22 arm could only confirm the old result.
- **I put tensor-parallel decode into production on synthetic turns (12-23).** Their draft acceptance was 58%; recorded sessions had about 80%, and there it was slower. Check the acceptance of a test load against real traffic, not only its lengths.

## Changelog

- 2026-12-04: first version. Builds E999–E1010: llama.cpp slot, PR #7774 on gfx1030, switch ports, Q4_K down, precision check, comparison against llama.cpp, upstream fixes.
- 2026-12-17: update section for the 12-16 evening and 12-17 builds (E1110-E1128): Q4_K_S all-int8 prompt experts, draft-layer prompt K/V batched on both cards; patch 0011; four more mistakes.
- 2026-12-17 (evening): UD-Q4_K_XL on the same build (E1144), decode window breakdown and `--mtp-q4 head` rejection (E1141-E1142), fork and tensor-parallel reading (E1140); upstream report #10156; three more mistakes.
- 2026-12-18: update section for the prompt attention of PR #10118 at FP32-level error (E1153-E1169), patch 0012, two more mistakes.
- 2026-12-18 (night): update section for the main card's spare slots, the fused hyper-connection read and dense int8 split-K (E1171-E1187), patch 0013, benchmark-protocol table for both files, two more mistakes.
- 2026-12-19: update section for the data-parallel head window and loan step, idle park, checkpoint at restore (E1198-E1216), the conversation cache across a restart, patch 0014, two more mistakes.
- 2026-12-20: update section for the prompt loan sized for the read (E1232-E1236) and the trimmed draft pack with the layer-split re-check (E1253, E1257-E1259); two more mistakes.
- 2026-12-24: tensor-parallel decode rolled back after replaying real sessions (E1303-E1313); patch 0019 removed, branch and data kept; one more mistake.
