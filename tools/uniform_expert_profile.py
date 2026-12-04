#!/usr/bin/env python3
"""uniform_expert_profile.py - a Strata expert profile (STRP v1) with no ranking information.

A layer split needs --expert-profile even when every expert fits in VRAM (Qwen4-35B-A3B: 40 layers x 256 experts,
~16 GB of experts, ~8 GB a card on 2x 16 GB). When all experts are resident the order does not matter, so this
writes a uniform one: rank r is layer r % L, expert r // L (every layer gets its experts in turn).

    python3 uniform_expert_profile.py --layers 40 --experts 256 --out expert-profile-uniform-q4lite.bin

Format (little-endian, as engine/src/core/expert_cache.cpp write_expert_profile): "STRP", u32 version 1, n_layers,
n_expert, n_ranked, n_ranked; then n_ranked (u16 layer, u16 expert) pairs in rank order; then an i32 table
[n_layers][n_expert] holding each expert's rank.
"""
import argparse, struct

ap = argparse.ArgumentParser()
ap.add_argument('--layers', type=int, required=True)
ap.add_argument('--experts', type=int, required=True)
ap.add_argument('--out', required=True)
a = ap.parse_args()
L, E = a.layers, a.experts
n = L * E
pairs, table = [], [0] * n
for r in range(n):
    l, e = r % L, r // L
    pairs += [l, e]
    table[l * E + e] = r
with open(a.out, 'wb') as f:
    f.write(b'STRP' + struct.pack('<5I', 1, L, E, n, n))
    f.write(struct.pack(f'<{len(pairs)}H', *pairs))
    f.write(struct.pack(f'<{n}i', *table))
print(f'{a.out}: {L} layers x {E} experts, {n} ranked')
