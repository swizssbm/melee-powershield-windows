"""Chart 27: low-profile dashes started on a set frame after Falco's jump, from the exact simulator.

data/dashes_timed_to_the_jump.zip has every character, both dashes, every dash start and every laser timing: whether the laser hits
someone who just dashes, and every press frame (counted from the jump) that powershields it with each technique.
"""
import os, sys, csv, collections, statistics, io, zipfile
os.chdir(os.path.dirname(os.path.abspath(__file__)))
src = open("jump_images.py", encoding="utf-8").read()
exec(src[:src.index("# ---------- 1. overview")])          # fonts, helpers, cells (standing results, counted from the jump)
from jcover import best_cover, min_cover

EDGE = 80.0          # dash back runs toward Final Destination's edge (85.57): skip dash starts that end up closer to it than this
MIN_PASS = 21        # a dash counts as low-profile if this many of the 49 timings pass over it when every laser arrives mid-dash
FIRST = {"dash_forward": 4, "dash_back": 1}   # first dash frame a press counts on: on dash forward frames 1-3 it turns into a roll
PN = {"dash_forward": "dash fwd", "dash_back": "dash back"}
TIDS = sorted({c["laser"] for c in cells}, key=lambda s: (int(s.rstrip("b")), s))
BIT = {l: 1 << i for i, l in enumerate(TIDS)}; ALL = (1 << len(TIDS)) - 1
npop = lambda m: bin(m).count("1")
def frames(txt):
    for part in txt.split():
        a, _, z = part.partition("-")
        yield from range(int(a), int(z or a) + 1)
# STARTS[(character, dash)][dash frame 1] = {"pass": timings that pass over, "x": farthest from centre, technique: {press frame: timings caught},
# "mid": every laser arrives on dash frame 4 or later}
STARTS = collections.defaultdict(dict)
COLS = {"digital": "dps_jump_frames", "zps": "zps_jump_frames", "adt49": "adt49_jump_frames", "adt94": "adt94_jump_frames"}
DASHES = zipfile.ZipFile(ROOT / "data" / "dashes_timed_to_the_jump.zip").open("dashes_timed_to_the_jump.csv")
for r in csv.DictReader(io.TextIOWrapper(DASHES, encoding="utf-8")):
    d = STARTS[(r["character"], r["dash"])].setdefault(int(r["dash_frame1_jump_frame"]),
        dict({"pass": 0, "x": -999.0, "n": 0, "mid": True}, **{t: collections.defaultdict(int) for t in TECHS}))
    b = BIT[r["timing"]]; d["n"] += 1
    if r["no_shield"] == "passed": d["pass"] |= b
    if int(r["laser_arrives_jump_frame"]) < int(r["dash_frame1_jump_frame"]) + 3: d["mid"] = False
    if r["x_when_laser_arrives"]: d["x"] = max(d["x"], float(r["x_when_laser_arrives"]))
    for t in TECHS:
        for j in frames(r[COLS[t]]):
            if j >= int(r["dash_frame1_jump_frame"]) + FIRST[r["dash"]] - 1: d[t][j] |= b
assert all(d["n"] == 49 for v in STARTS.values() for d in v.values())
# dash back is input one frame before its first dash frame, so its first start is dash frame 2 (input on jump frame 1)
USABLE = {k: {D: d for D, d in v.items() if k[1] == "dash_forward" or (d["x"] < EDGE and D > 1)} for k, v in STARTS.items()}
STAND = collections.defaultdict(lambda: collections.defaultdict(int))
for c in cells:
    if c["po"] == "stand":
        for j in c["fw"]: STAND[(c["ch"], c["t"])][j] |= BIT[c["laser"]]

def cover(masks, S):
    """(best press, best 2 presses, presses for all reachable, reachable, press frame) among the timings in S"""
    m = {j: v & S for j, v in masks.items() if v & S}
    if not m: return 0, 0, 0, 0, None
    cov, _ = best_cover(m, 2); full = 0
    for v in m.values(): full |= v
    return cov[1], cov[2], min_cover(m, full), npop(full), min(j for j, v in m.items() if npop(v) == cov[1])
def plan(ch, po, t):
    """The dash start that leaves the fewest timings able to hit: passes over + caught by the best press."""
    top, pick = None, None
    for D, d in sorted(USABLE[(ch, po)].items()):
        S = ALL & ~d["pass"]; b1 = max((npop(v & S) for v in d[t].values()), default=0)
        key = (npop(d["pass"]) + b1, b1)
        if top is None or key[0] >= top[0]:
            key += (best_cover({j: v & S for j, v in d[t].items() if v & S}, 2)[0][2] if b1 else 0,)
            if top is None or key > top: top, pick = key, D
    d = USABLE[(ch, po)][pick]; S = ALL & ~d["pass"]; c = cover(d[t], S)
    return dict(D=pick, input=pick - (po == "dash_back"), N=npop(S), over=npop(d["pass"]), dash=c, stand=cover(STAND[(ch, t)], S), press=c[4])
MOSTPASS = {k: max(npop(d["pass"]) for d in v.values() if d["mid"]) for k, v in USABLE.items()}
PAIRS = [(ch, po) for po in ("dash_forward", "dash_back") for ch in CH if MOSTPASS[(ch, po)] >= MIN_PASS]
PLAN = {(ch, po, t): plan(ch, po, t) for ch, po in PAIRS for t in TECHS}
def summary(t):
    ps = [PLAN[(ch, po, t)] for ch, po in PAIRS]
    return [statistics.mean(p[s][i] / p["N"] for p in ps) for s in ("dash", "stand") for i in (0, 1)]

def dash_chart():
    nr = len(PAIRS) + 1
    sub = "\n".join(textwrap.wrap("Exact simulator results: the dash and the press both start on a set frame after Falco's jump, for all 49 "
                                  "short-hop laser timings. Every working frame counts.", 92))
    fig, axs, H = stack_fig("Low-profile dashes timed to Falco's jump:\ncovering the lasers that don't pass over",
                            [(1.0 if k == 0 else 1.25, 0.3 * nr, 0.27, 0.71) for k in range(4)], foot_in=1.4, sub=sub)
    LILAC, GREY = "#f1eef8", "#f4f4f4"
    for ax, t in zip(axs, TECHS):
        cm = seq_cmap(COL[t]); av = summary(t)
        ax.imshow(np.zeros((nr, 9)), cmap="Greys", vmin=0, vmax=1, aspect="auto")
        def cell(i, j, txt, lvl=0.0, face=None):
            ax.add_patch(Rectangle((j - 0.5, i - 0.5), 1, 1, color=face or cm(lvl), lw=0))
            ax.text(j, i, txt, ha="center", va="center", fontsize=8.3, weight="medium" if i == 0 else "normal",
                    color="white" if lvl > (0.72 if t == "zps" else 0.62) else "#222")
        for j, v in ((2, av[0]), (3, av[1]), (5, av[2]), (6, av[3])): cell(0, j, f"{100 * v:.0f}%", v * 0.85)
        for j in (0, 1): cell(0, j, "", face=GREY)
        for j in (4, 7): cell(0, j, "", face=LILAC)
        for i, (ch, po) in enumerate(PAIRS, start=1):
            p = PLAN[(ch, po, t)]; N = p["N"]
            cell(i, 0, f"{p['input']}", face=GREY); cell(i, 1, f"{p['over']}", face=GREY)
            for j0, s in ((2, p["dash"]), (5, p["stand"])):
                for k in (0, 1): cell(i, j0 + k, f"{s[k]}/{N}", s[k] / N * 0.85)
                cell(i, j0 + 2, (f"{s[2]}" if s[3] == N else f"{s[2]} ({s[3]})") if s[3] else "—", face=LILAC)
            a, b = p["dash"][:2], p["stand"][:2]
            ax.text(8, i, "Dashing" if a > b else "Standing" if a < b else "Same", ha="center", va="center", fontsize=8.3, color="#333")
        for x in (1.5, 4.5, 7.5): ax.axvline(x, color="white", lw=4)
        ax.axhline(0.5, color="white", lw=3)
        ax.set_xticks(range(9), ["Dash on\n(jump fr.)", "Pass\nover"] + ["Best\npress", "Best 2\npresses", "Presses\nfor all"] * 2 + ["Better\n(best press)"], fontsize=7.6)
        ax.set_yticks(range(nr), ["Average"] + [f"{ch}, {PN[po]}" for ch, po in PAIRS], fontsize=9); ax.tick_params(length=0); ax.xaxis.tick_top()
        for sp in ax.spines.values(): sp.set_visible(False)
        ax.text(3, -1.75, "Dashing", ha="center", fontsize=10.5, weight="medium", color="#333")
        ax.text(6, -1.75, "Standing, same lasers", ha="center", fontsize=10.5, weight="medium", color="#333")
        ax.set_title(TL[t], loc="left", pad=40, fontsize=13, color=COL[t] if t != "adt49" else "#00785A")
    foot(fig, H, f"Dashes that at least {MIN_PASS} of the 49 timings can pass over. Dash on: the jump frame the dash is input, chosen "
                 "for each technique so that the fewest timings can still hit you (passes over + caught by the best press). Pass over: timings that miss "
                 "that dash without a shield. The rest count here: best press / best 2 presses = most of them one or two press frames powershield; "
                 "presses for all = fewest press frames that powershield every one the technique can reach (in brackets: how many, when that's not "
                 "all). Average row: share caught. Better: whose best press catches more (ties broken by the best 2). Every number is for that one "
                 "dash start.\n"
                 "Dash forward starts 120 units from Falco. Dash back starts at mid-stage, 60 units from him, and leaves out dash starts that would "
                 "reach the edge of Final Destination. Presses on the first 3 frames of a dash forward turn into a roll and don't count. A different distance changes when lasers arrive, so the best frames move with it.\n"
                 "Jump frame 1 = Falco's first jumpsquat frame; a laser from B on airborne frame b appears on jump frame b + 17. A press frame is the "
                 "frame the shield input starts (for ADT, the one-frame lightshield).")
    save(fig, "jump27_dash_low_profile")

if __name__ == "__main__":
    dash_chart()
    for t in TECHS: print(f"{t:8s} dash best {summary(t)[0]:.3f} best2 {summary(t)[1]:.3f} | stand best {summary(t)[2]:.3f} best2 {summary(t)[3]:.3f}")
    for (ch, po, t), p in PLAN.items(): print(f"{ch:18s}{PN[po]:10s}{t:8s} input {p['input']:2d} over {p['over']:2d} N {p['N']:2d} dash {p['dash']} stand {p['stand']}")
