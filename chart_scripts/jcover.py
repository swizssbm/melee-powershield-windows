"""Fewest press frames (counted from the jump) that catch the most laser timings: exact search."""
import itertools, collections
from jdata import *
def frame_masks(cells):
    """M[(ch, po, t)] = {jump frame: bitmask of the timings a press there catches}; R = bitmask of all reachable timings"""
    ids = {}
    M = collections.defaultdict(lambda: collections.defaultdict(int))
    for c in cells:
        i = ids.setdefault(c["laser"], len(ids))
        k = (c["ch"], c["po"], c["t"]); M[k]
        for j in c["fw"]: M[k][j] |= 1 << i
    return M, len(ids)
def best_cover(masks, kmax=6):
    """best[k] = most timings k press frames can catch together (exact), for k = 1..kmax"""
    ms = sorted(set(masks.values()), key=lambda m: -bin(m).count("1"))
    ms = [m for m in ms if not any(o != m and (o | m) == o for o in ms)]   # drop frames another frame beats outright
    full = 0
    for m in ms: full |= m
    out = {}
    for k in range(1, kmax + 1):
        if k >= len(ms):
            out[k] = bin(full).count("1"); continue
        best = 0
        for combo in itertools.combinations(ms, k):
            u = 0
            for m in combo: u |= m
            b = bin(u).count("1")
            if b > best:
                best = b
                if best == bin(full).count("1"): break
        out[k] = best
    return out, bin(full).count("1")
def needed(cover, reach, target):
    for k in sorted(cover):
        if cover[k] >= target: return k
    return None

def min_cover(masks, target):
    """fewest press frames whose catches together include every timing in `target` (exact search)"""
    ms = list(set(masks.values()))
    ms = [m for m in ms if not any(o != m and (o | m) == o for o in ms)]
    if not target: return 0
    best = [len(ms) + 1]
    def rec(covered, count):
        rem = target & ~covered
        if not rem:
            best[0] = min(best[0], count); return
        if count + 1 >= best[0]: return
        top = max(bin(m & rem).count("1") for m in ms)
        if top == 0: return
        if count + -(-bin(rem).count("1") // top) >= best[0]: return
        # branch on the uncovered timing with the fewest frames that catch it
        bits = [1 << i for i in range(rem.bit_length()) if rem >> i & 1]
        e = min(bits, key=lambda b: sum(1 for m in ms if m & b))
        for m in sorted((m for m in ms if m & e), key=lambda m: -bin(m & rem).count("1")):
            rec(covered | m, count + 1)
    rec(0, 0)
    return best[0]
