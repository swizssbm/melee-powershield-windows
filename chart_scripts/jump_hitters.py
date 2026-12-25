"""Characters that let many lasers pass over them (crouching, or dashing): how well they cover the lasers that don't."""
import csv, collections, statistics
import os, sys; os.chdir(os.path.dirname(os.path.abspath(__file__)))
src = open("jump_images.py", encoding="utf-8").read()
exec(src[:src.index("# ---------- 1. overview")])          # fonts, helpers, cells, K (jump-relative, stand/crouch)
from jcover import best_cover, min_cover, frame_masks

# --- timings and pass-over sets
ROWS = []
for f in RESULTS:
    ROWS += list(csv.DictReader(open(f, encoding="utf-8")))
TIDS = sorted({r["laser_id"] for r in ROWS}, key=int); TIDS += [l + "b" for l in DUPES]
BIT = {l: 1 << i for i, l in enumerate(TIDS)}
PASSED = collections.defaultdict(int)          # (ch, posture) -> bitmask of timings that pass over without shielding
for r in ROWS:
    if r["technique"] == "digital" and r["baseline_no_shield"] == "passed":
        PASSED[(r["character"], r["posture"])] |= BIT[r["laser_id"]] | (BIT[r["laser_id"] + "b"] if r["laser_id"] in DUPES else 0)
ALL = (1 << len(TIDS)) - 1
npop = lambda m: bin(m).count("1")

# --- press-frame masks: from the jump (stand/crouch) and from the laser appearing (every posture)
def masks_jump(ch, po, t):
    out = collections.defaultdict(int)
    for c in cells:
        if (c["ch"], c["po"], c["t"]) == (ch, po, t):
            for j in c["fw"]: out[j] |= BIT[c["laser"]]
    return out
LM = collections.defaultdict(lambda: collections.defaultdict(int))
for r in ROWS:
    if not r["first_laser_frame"]: continue
    k = (r["character"], r["posture"], r["technique"]); f0 = int(r["first_laser_frame"])
    bits = BIT[r["laser_id"]] | (BIT[r["laser_id"] + "b"] if r["laser_id"] in DUPES else 0)
    for i, ch_ in enumerate(r["frames_O_x"]):
        if ch_ == "O": LM[k][f0 + i] |= bits
def coverage(masks, S):
    m = {j: v & S for j, v in masks.items() if v & S}
    cov, reach = best_cover(m, 2) if m else ({1: 0, 2: 0}, 0)
    full = 0
    for v in m.values(): full |= v
    return cov[1], cov[2], (min_cover(m, full) if full else 0), npop(full)

def table_image(rows_, name, title, post_label, cmp_label, note, sub=SUB, jn=JNOTE):
    """rows_: list of (label, N, {t: (low: (b1, b2, nall, reach), stand: (...))})"""
    nr = len(rows_) + 1
    fig, axs, H = stack_fig(title, [(1.0 if k == 0 else 1.25, 0.3 * nr, 0.27, 0.71) for k in range(4)], foot_in=1.3, sub=sub)
    for ax, t in zip(axs, TECHS):
        cm = seq_cmap(COL[t])
        data = [(lab, N, d[t]) for lab, N, d in rows_]
        avg = ("Average", None, (tuple(statistics.mean(x[2][0][i] / x[1] for x in data) for i in range(2)),
                                 tuple(statistics.mean(x[2][1][i] / x[1] for x in data) for i in range(2))))
        ax.imshow(np.zeros((nr, 7)), cmap="Greys", vmin=0, vmax=1, aspect="auto")
        for i, row in enumerate([avg] + data):
            lab, N = row[0], row[1]
            for side, (lo_j) in ((0, 0), (1, 3)):
                vals = row[2][side]
                for k in range(3):
                    j = lo_j + k
                    if i == 0:                           # average row: share of the lasers that hit
                        if k == 2: txt, lvl = "", 0
                        else: lvl = vals[k] * 0.85; txt = f"{100 * vals[k]:.0f}%"
                    elif k < 2:
                        lvl = vals[k] / N * 0.85; txt = f"{vals[k]:.0f}/{N}"
                    else:
                        nall, reach = vals[2], vals[3]; lvl = 0
                        txt = (f"{nall}" if reach == N else f"{nall} ({reach})") if reach else "—"
                    face = cm(lvl) if k < 2 else "#f1eef8"
                    ax.add_patch(Rectangle((j - 0.5, i - 0.5), 1, 1, color=face, lw=0))
                    ax.text(j, i, txt, ha="center", va="center", fontsize=8.5, color="white" if lvl > (0.72 if t == "zps" else 0.62) else "#222",
                            weight="medium" if i == 0 else "normal")
            if i > 0:
                a, b = row[2][0], row[2][1]
                better = post_label if (a[0], a[1]) > (b[0], b[1]) else cmp_label if (a[0], a[1]) < (b[0], b[1]) else "Same"
                ax.text(6, i, better, ha="center", va="center", fontsize=8.5, color="#333")
        ax.axvline(2.5, color="white", lw=4); ax.axvline(5.5, color="white", lw=4); ax.axhline(0.5, color="white", lw=3)
        ax.set_xticks(range(7), ["Best\npress", "Best 2\npresses", "Presses\nfor all"] * 2 + ["Better\n(best press)"], fontsize=8)
        ax.set_yticks(range(nr), ["Average"] + [r[0] for r in rows_], fontsize=9); ax.tick_params(length=0); ax.xaxis.tick_top()
        for sp in ax.spines.values(): sp.set_visible(False)
        ax.text(1, -1.75, post_label, ha="center", fontsize=10.5, weight="medium", color="#333")
        ax.text(4, -1.75, cmp_label, ha="center", fontsize=10.5, weight="medium", color="#333")
        ax.set_title(TL[t], loc="left", pad=40, fontsize=13, color=COL[t] if t != "adt49" else "#00785A")
    foot(fig, H, note + ("\n" + jn if jn else ""))
    save(fig, name)

# --- crouching: characters with at least 24 timings passing over them when crouching
CR = [ch for ch in CH if npop(PASSED[(ch, "crouch")]) >= 24]
rows_c = []
for ch in CR:
    S = ALL & ~PASSED[(ch, "crouch")]
    d = {t: (coverage(masks_jump(ch, "crouch", t), S), coverage(masks_jump(ch, "stand", t), S)) for t in TECHS}
    rows_c.append((f"{ch} ({npop(S)})", npop(S), d))
table_image(rows_c, "jump26_crouch_low_profile",
            "Crouching low-profilers: covering the lasers\nthat don't pass over them",
            "Crouching", "Standing",
            "Characters who let at least 24 of the 49 timings pass over them when they crouch. In brackets: how many timings don't pass over "
            "(they hit when crouching, or are blocked by something else, like Nana or Link's shield); only those count here. Press frames are "
            "counted from Falco's jump. Best press / best 2 presses: most of those timings one or two press frames catch. Presses for all: "
            "fewest press frames that catch every one of them the technique can reach (in brackets: how many it can reach, when that's not all). "
            "Average row: share caught. Better: which posture's best press catches more (ties broken by the best 2).")

# for comparison: the crouching group counted from the laser appearing too
for t in TECHS:
    sh = [coverage(LM[(ch, "crouch", t)], ALL & ~PASSED[(ch, "crouch")])[0] / npop(ALL & ~PASSED[(ch, "crouch")]) for ch in CR]
    st = [coverage(LM[(ch, "stand", t)], ALL & ~PASSED[(ch, "crouch")])[0] / npop(ALL & ~PASSED[(ch, "crouch")]) for ch in CR]
    print("crouch group, from the laser:", t, "crouching best press", f"{100*statistics.mean(sh):.0f}%", "standing", f"{100*statistics.mean(st):.0f}%")
print("crouch:", [(r[0]) for r in rows_c])
for lab, N, d in rows_c:
    print(f"{lab:32s} ZPS low {d['zps'][0]} stand {d['zps'][1]} | DPS low {d['digital'][0]} stand {d['digital'][1]}")
