"""Lasers caught per press frame, counted from Falco's jump (standing and crouching only).
Jump frame 1 = first jumpsquat frame. A press on laser frame L against a laser from B on airborne frame b
is jump frame L + b + 16 (laser frame 1 = jump frame b + 17)."""
import csv, json, collections, re, os, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[1]
A = str(ROOT / "chart_scripts") + "/"
# Results: the corrected file. PS_RESULTS=original uses the original run's results instead.
ORIGINAL = os.environ.get("PS_RESULTS") == "original"
RESULTS = [str(ROOT / "data" / f) for f in (("windows_original.csv",) if ORIGINAL else ("windows_corrected.csv",))]
LAS = {str(r["laser_id"]): r for r in json.load(open(A + "lasers.json", encoding="utf-8"))["rows"]}
TECHS = ["digital", "zps", "adt49", "adt94"]; POSTS = ["stand", "crouch"]
TALL = ["Ganondorf", "Zelda", "Mewtwo", "Peach", "Sheik", "Bowser", "Link", "Captain Falcon", "Donkey Kong"]  # Samus is dash-only
HT = ["Very low", "Low", "Mid", "High", "Very high"]
DUPES = {"35": 13, "47": 14}   # see the note further down
NT = collections.Counter(r["height_type"] for r in LAS.values())
for _l in DUPES: NT[LAS[_l]["height_type"]] += 1          # 49 timings: very low 13, low 7

def frame_weights(f0, b, ox, metric):
    """{jump frame: weight} for one laser. full: every working frame 1. solid: biggest solid chunk only.
    adjusted: chunk frames 1, other working frames = share of the rest of the window that works
    (summing these gives the gap-adjusted window: 5+4 OOOOOxOOOO -> 5 + 4 x 4/5 = 8.2)."""
    if not ox: return {}
    runs = [(m.start(), m.end()) for m in re.finditer("O+", ox)]
    a, z = max(runs, key=lambda r: r[1] - r[0])
    rest = ox[:a] + ox[z:]; share = rest.count("O") / len(rest) if rest else 0.0
    out = {}
    for i, c in enumerate(ox):
        if c != "O": continue
        inside = a <= i < z
        w = 1.0 if (metric == "full" or inside) else (0.0 if metric == "solid" else share)
        if w: out[f0 + i + b + 16] = w
    return out

def load(metric="full"):
    cells = []
    for f in RESULTS:
        for w in csv.DictReader(open(f, encoding="utf-8")):
            if w["posture"] not in POSTS: continue
            f0 = int(w["first_laser_frame"]) if w["first_laser_frame"] else 0
            ox = w["frames_O_x"] if w["first_laser_frame"] else ""
            cells.append(dict(ch=w["character"], po=w["posture"], t=w["technique"], laser=w["laser_id"],
                              b=int(w["b_frame"]), ht=LAS[w["laser_id"]]["height_type"],
                              fw=frame_weights(f0, int(w["b_frame"]), ox, metric)))
    extra = []
    for c in cells:
        if c["laser"] in DUPES:
            nb = DUPES[c["laser"]]
            extra.append(dict(c, laser=c["laser"] + "b", b=nb, fw={j + nb - c["b"]: w for j, w in c["fw"].items()}))
    return cells + extra

def per_frame(cells):
    """K[(ch, po, t)] = {jump frame: lasers caught}; KT[(ch, po, t)][height type] = {jump frame: lasers caught}"""
    K = collections.defaultdict(collections.Counter)
    KT = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
    for c in cells:
        k = (c["ch"], c["po"], c["t"]); K[k]  # make sure empty cells exist
        for j, w in c["fw"].items():
            K[k][j] += w; KT[k][c["ht"]][j] += w
    return K, KT

def best(cnt):
    """(best count, [jump frames that reach it])"""
    if not cnt: return 0.0, []
    m = max(cnt.values())
    return m, sorted(j for j, v in cnt.items() if abs(v - m) < 1e-9)

# Two input combos repeat a height that's already in the 47 and weren't run separately:
# B13 with no fast fall (= laser 35's height, run as B9 + FF18) and B14 + FF25 (= laser 47, run as B10 + FF18).
# For standing and crouching, everything after the laser appears is identical, so their results are
# lasers 35 and 47 moved 4 frames later.
def fire_groups(cells):
    """F[(ch, po, t)][b] = {jump frame: lasers fired with B on airborne frame b that a press there catches}"""
    F = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
    for c in cells:
        F[(c["ch"], c["po"], c["t"])][c["b"]].update(c["fw"])
    return F
NB = collections.Counter(int(r["b_press_airborne_frame"]) for r in csv.DictReader(open(A + "falco_sh_laser_heights.csv")))
for _b in DUPES.values(): NB[_b] += 1
