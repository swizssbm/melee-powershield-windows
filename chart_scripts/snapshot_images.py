"""Charts snap1 to snap10: powershield windows counted from the laser (every laser counted equally)."""
import csv, json, collections, textwrap, os, re
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker
from matplotlib import font_manager
import pathlib
ROOT = pathlib.Path(__file__).resolve().parents[1]
for f in (ROOT / "chart_scripts" / "fonts").glob("Inter-*.ttf"): font_manager.fontManager.addfont(str(f))
# Results: the corrected file. PS_RESULTS=original uses the two files from the December 19 run instead.
ORIGINAL = os.environ.get("PS_RESULTS") == "original"
RESULTS = [str(ROOT / "data" / f) for f in (("windows_original.csv",) if ORIGINAL else ("windows_corrected.csv",))]
OUT = os.environ.get("PS_OUT", str(ROOT / "charts")); os.makedirs(OUT, exist_ok=True)
LASERS = str(ROOT / "chart_scripts" / "lasers.json")
plt.rcParams.update({"font.family": "Inter", "font.size": 12, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.titleweight": "medium", "axes.titlesize": 14, "figure.dpi": 150})
TECHS = ["digital", "zps", "adt49", "adt94"]
TL = {"digital": "DPS", "zps": "ZPS", "adt49": "ADT 49", "adt94": "ADT 94"}
COL = {"digital": "#0072B2", "zps": "#E69F00", "adt49": "#009E73", "adt94": "#CC79A7"}
HT = ["Very low", "Low", "Mid", "High", "Very high"]
POST = ["stand", "crouch", "dash_forward", "dash_back"]
PL = {"stand": "Standing", "crouch": "Crouching", "dash_forward": "Dash fwd", "dash_back": "Dash back"}
L = {str(r["laser_id"]): r for r in json.load(open(LASERS, encoding="utf-8"))["rows"]}
cells = []
for f in RESULTS:
    for w in csv.DictReader(open(f, encoding="utf-8")):
        cells.append(dict(ch=w["character"], po=w["posture"], t=w["technique"], laser=w["laser_id"], ht=L[w["laser_id"]]["height_type"],
                          h=float(w["height"]), fr=int(w["window_frames"]), base=w["baseline_no_shield"],
                          chunks=[int(x) for x in w["window"].split("+") if x.strip().isdigit() and int(x) > 0] if int(w["window_frames"]) > 0 else [],
                          ox=w["frames_O_x"]))
# METRIC: how a split window is counted.
#   full     - every working frame counts (4+2+1 = 7)
#   solid    - only the biggest solid chunk counts (4+2+1 = 4)
#   adjusted - biggest solid chunk + the other working frames x the share of the other frames that work
#              (5+4 OOOOOxOOOO = 5 + 4 x 4/5 = 8.2). Always between solid and full.
METRIC = os.environ.get("METRIC", "full")
def adjusted_window(ox):
    """Biggest solid chunk, plus the rest of the window's working frames x the share of the rest that works.
    'Rest' is every frame from the first to the last working frame that isn't in the biggest chunk."""
    runs = [(m.start(), m.end()) for m in re.finditer("O+", ox)]
    if not runs: return 0.0
    a, b = max(runs, key=lambda r: r[1] - r[0])
    rest = ox[:a] + ox[b:]; o = rest.count("O")
    return (b - a) + (o * o / len(rest) if rest else 0.0)
for c in cells:
    c["fr_full"] = c["fr"]
    if METRIC == "solid": c["fr"] = max(c["chunks"]) if c["chunks"] else 0
    elif METRIC == "adjusted": c["fr"] = adjusted_window(c["ox"]) if c["fr_full"] > 0 else 0.0
MSUF = {"solid": "_solid", "adjusted": "_adjusted"}.get(METRIC, "")
MNOTE = {"solid": " Split windows: biggest solid chunk.", "adjusted": " Split windows: gap-adjusted."}.get(METRIC, "")
METHOD_NOTE = {
    "solid": "Split windows count only their biggest solid chunk of working frames: 4+2+1 (OOOOxOOxO) = 4 frames.\n"
             "Windows with no gaps are unchanged.",
    "adjusted": "Gap-adjusted: the biggest solid chunk counts in full; the rest of the window's working frames count\n"
                "times the share of the rest that works. Windows with no gaps are unchanged. Examples:\n"
                "5+4 OOOOOxOOOO = 5 + 4 x 4/5 = 8.2.   2+1+1+1+1 OOxOxOxOxO = 2 + 4 x 4/8 = 4.0.\n"
                "7+1+1 OOOOOOOxOxxO = 7 + 2 x 2/5 = 7.8.",
}.get(METRIC)
# WEIGHT=type: every height type counts equally (each laser weighted 1 / number of lasers in its type).
# Default: every laser counts equally.
MODE = os.environ.get("WEIGHT", "laser")
_ntype = collections.Counter(r["height_type"] for r in L.values())
W = {k: (1 / _ntype[r["height_type"]] if MODE == "type" else 1.0) for k, r in L.items()}
SUFFIX = MSUF + {"type": "_by_type"}.get(MODE, "")
for c in cells: c["w"] = W[c["laser"]]
def wmean(pairs):
    """pairs of (value, weight)"""
    tw = sum(w for _, w in pairs)
    return sum(v * w for v, w in pairs) / tw if tw else np.nan
def avg(rs): return wmean([(c["fr"], c["w"]) for c in rs])
per_char = collections.Counter(c["ch"] for c in cells)
done = sorted(ch for ch, n in per_char.items() if n >= 752); started = sorted(per_char)
_part = [c for c in started if c not in done]
COMPLETE = len(cells) >= 18800 and not _part
SUB = "\n".join(textwrap.wrap((("Final results, Dec 19, 12:46 pm" if ORIGINAL else "Corrected results, Dec 23") + f": all {len(cells):,} cells, all {len(done)} characters. " if len(cells) >= 18800 and not _part else
       f"Snapshot of {len(cells):,} of 18,800 cells, Dec 19, 12:46 pm: {len(done)} of 25 characters done"
       + (f", plus part of {' and '.join(_part)}" if _part else "") + ". ")
       + {"type": "Each height type counted equally."}.get(MODE, "Every laser counted equally.") + MNOTE, 92))
# character tables only show characters with at least one posture measured (188 cells)
started = [ch for ch in started if per_char[ch] >= 188]
def heat(ax, M, rows, cols, fmt, cmap, center=None, title=""):
    M = np.array(M, dtype=float)
    finite = M[np.isfinite(M)]
    if center is None:
        vmin, vmax = 0, (finite.max() if finite.size else 1) or 1
    else:
        m = np.abs(finite).max() if finite.size else 1; vmin, vmax = -m, m
    ax.imshow(np.ma.masked_invalid(M), cmap=cmap, vmin=vmin, vmax=vmax, aspect="auto")
    for i in range(M.shape[0]):
        for j in range(M.shape[1]):
            v = M[i, j]
            dark = np.isfinite(v) and (abs(v) / (vmax or 1) > 0.65 if center is not None else v / (vmax or 1) > 0.65)
            ax.text(j, i, "—" if not np.isfinite(v) else fmt(v), ha="center", va="center", fontsize=12, color="white" if dark else "black")
    ax.set_xticks(range(len(cols)), cols); ax.set_yticks(range(len(rows)), rows)
    ax.tick_params(length=0); ax.xaxis.tick_top()
    for s in ax.spines.values(): s.set_visible(False)
    ax.set_title(title, loc="left", pad=28)
f2 = lambda v: f"{v:.2f}"; sg = lambda v: f"{v:+.2f}"
def stack_fig(title, panels, foot_in, title_size=18, title_lines=1):
    """Figure sized in inches to its content. panels: (gap above, height, left, width) in inches / fractions."""
    t_h = 0.32 * title_lines
    head = 0.2 + t_h + 0.12 + 0.36
    H = head + sum(g + h for g, h, _, _ in panels) + foot_in
    fig = plt.figure(figsize=(7.2, H))
    fig.text(0.04, 1 - 0.2 / H, title, fontsize=title_size, weight="medium", va="top")
    fig.text(0.04, 1 - (0.2 + t_h + 0.1) / H, SUB, fontsize=9.5, color="#555", va="top")
    y, axes = H - head, []
    for g, h, left, width in panels:
        y -= g
        axes.append(fig.add_axes([left, (y - h) / H, width, h / H])); y -= h
    return fig, axes, H
ROW = 0.34

# ---------- 1. overview
_ex = 0.95 if METHOD_NOTE else 0.0; _Hf = 8.6 + _ex      # room at the bottom for the method note
_Y = lambda y: (y * 8.6 + _ex) / _Hf; _Hs = lambda h: h * 8.6 / _Hf
fig = plt.figure(figsize=(7.2, _Hf))
fig.text(0.04, _Y(0.975), "How the four powershields compare", fontsize=18, weight="medium", va="top")
fig.text(0.04, _Y(0.93), SUB, fontsize=9.5, color="#555", va="top")
ax = fig.add_axes([0.17, _Y(0.56), 0.78, _Hs(0.27)])
order = sorted(TECHS, key=lambda t: -avg([c for c in cells if c["t"] == t]))
vals = [avg([c for c in cells if c["t"] == t]) for t in order]
anyp = [100 * wmean([(c["fr"] > 0, c["w"]) for c in cells if c["t"] == t]) for t in order]
ax.barh(range(4), vals, color=[COL[t] for t in order]); ax.invert_yaxis()
ax.set_yticks(range(4), [TL[t] for t in order])
for i, (v, p) in enumerate(zip(vals, anyp)):
    ax.text(v + 0.04, i, f"{v:.2f}  ({p:.0f}% of cells)", va="center", fontsize=11)
ax.set_xlim(0, max(vals) * 1.6); ax.set_xlabel("Average window (frames)")
ax.set_title("Average window (share of cells with any window)", loc="left", fontsize=13)
# head to head
idx = collections.defaultdict(dict)
for c in cells: idx[(c["ch"], c["po"], c["laser"])][c["t"]] = c["fr"]
pairs = [("zps", "digital"), ("adt49", "digital"), ("adt94", "digital"), ("zps", "adt49"), ("zps", "adt94"), ("adt49", "adt94")]
rows = []
for a, b in pairs:
    vs = [(v[a], v[b], W[k[2]]) for k, v in idx.items() if a in v and b in v]
    pc = lambda f: 100 * wmean([(f(x, y), w) for x, y, w in vs])
    rows.append([f"{TL[a]} vs {TL[b]}", f"{pc(lambda x, y: x > y):.0f}%", f"{pc(lambda x, y: x == y):.0f}%",
                 f"{pc(lambda x, y: x < y):.0f}%", f"{wmean([(x - y, w) for x, y, w in vs]):+.2f}"])
ax2 = fig.add_axes([0.04, _Y(0.03), 0.92, _Hs(0.4)]); ax2.axis("off")
ax2.set_title("Head to head on the same character, posture and laser", loc="left", fontsize=14)
tb = ax2.table(cellText=rows, colLabels=["", "First\nbigger", "Same", "Second\nbigger", "Avg diff\n(frames)"],
               loc="upper center", cellLoc="center", colWidths=[0.34, 0.16, 0.14, 0.16, 0.2])
tb.auto_set_font_size(False); tb.set_fontsize(12); tb.scale(1, 2.4)
for (r, c_), cell in tb.get_celld().items():
    cell.set_edgecolor("#ddd")
    if r == 0: cell.set_text_props(color="#555")
    if c_ == 0: cell.set_text_props(ha="left"); cell._loc = "left"
if METHOD_NOTE: fig.text(0.04, 0.12 / _Hf, METHOD_NOTE, fontsize=8.8, color="#555", va="bottom", linespacing=1.4)
fig.savefig(OUT + f"/snap1_overview{SUFFIX}.png"); plt.close(fig)

# ---------- 2. by height and posture
fig, axes = plt.subplots(2, 1, figsize=(7.2, 9.5))
fig.subplots_adjust(top=0.86, hspace=0.45, left=0.1, right=0.97, bottom=0.11)
fig.text(0.04, 0.975, "Average window by laser height and posture", fontsize=18, weight="medium", va="top")
fig.text(0.04, 0.945, SUB, fontsize=9.5, color="#555", va="top")
for ax, (key, cats, lab, title) in zip(axes, [("ht", HT, HT, "By laser height (all postures)"),
                                            ("po", POST, [PL[p] for p in POST], "By posture (all heights)")]):
    x = np.arange(len(cats)); w = 0.2
    for i, t in enumerate(TECHS):
        v = [avg([c for c in cells if c["t"] == t and c[key] == k]) for k in cats]
        ax.bar(x + (i - 1.5) * w, v, w, color=COL[t], label=TL[t])
        for xx, vv in zip(x + (i - 1.5) * w, v):
            if np.isfinite(vv): ax.text(xx, vv + 0.05, f"{vv:.1f}", ha="center", fontsize=8.5, rotation=90)
    ax.set_xticks(x, lab); ax.set_ylabel("Frames"); ax.set_title(title, loc="left")
    ax.set_ylim(0, ax.get_ylim()[1] * 1.15)
axes[0].legend(ncol=4, frameon=False, loc="upper left", bbox_to_anchor=(0, 1.02), fontsize=11)
_rng = {t: (min(r["height"] for r in L.values() if r["height_type"] == t), max(r["height"] for r in L.values() if r["height_type"] == t)) for t in HT}
_prov = ""
fig.text(0.04, 0.012, f"Height types: very low {_rng['Very low'][0]:.2f}–{_rng['Very low'][1]:.2f}, low {_rng['Low'][0]:.2f}–{_rng['Low'][1]:.2f}, mid {_rng['Mid'][0]:.2f}–{_rng['Mid'][1]:.2f},\nhigh {_rng['High'][0]:.2f}–{_rng['High'][1]:.2f}{_prov or " (too high for Falco's standing DPS)"}, very high {_rng['Very high'][0]:.2f}–{_rng['Very high'][1]:.2f} (too high for Marth's).",
         fontsize=9, color="#555")
fig.savefig(OUT + f"/snap2_height_posture{SUFFIX}.png"); plt.close(fig)

# ---------- 3. characters
chars = sorted(started, key=lambda ch: -avg([c for c in cells if c["ch"] == ch and c["t"] == "zps"]))
fig, (ax, ax2_, ax3_), H = stack_fig("Which characters have the biggest windows",
                                     [(0.85, ROW * len(chars), 0.3, 0.66)] * 3, foot_in=0.55)
heat(ax, [[avg([c for c in cells if c["ch"] == ch and c["t"] == t]) for t in TECHS] for ch in chars], chars,
     [TL[t] for t in TECHS], f2, "Oranges", title="Average window, all postures and heights")
ax = ax2_
heat(ax, [[avg([c for c in cells if c["ch"] == ch and c["t"] == "zps" and c["ht"] == h]) for h in HT] for ch in chars], chars,
     ["V. low", "Low", "Mid", "High", "V. high"], f2, "Oranges", title="ZPS window by laser height")
ax = ax3_
heat(ax, [[avg([c for c in cells if c["ch"] == ch and c["t"] == "zps" and c["po"] == p]) for p in POST] for ch in chars], chars,
     [PL[p] for p in POST], f2, "Oranges", title="ZPS window by posture")
fig.text(0.04, 0.12 / H, ("Partial characters only include what has been measured so far; characters with less than one\nposture measured are left out." if _part else ""), fontsize=9, color="#555")
fig.savefig(OUT + f"/snap3_characters{SUFFIX}.png"); plt.close(fig)

# ---------- 4. ZPS gain and Marth comparison
def gain(ch, cond=lambda c: True):
    ds = [(c["fr"] - idx[(c["ch"], c["po"], c["laser"])]["digital"], c["w"]) for c in cells
          if c["ch"] == ch and c["t"] == "zps" and cond(c) and "digital" in idx[(c["ch"], c["po"], c["laser"])]]
    return wmean(ds)
reach = {}   # only for characters with all standing lasers measured, so a half-measured character can't move the cutoff
stand_n = collections.Counter(c["ch"] for c in cells if c["po"] == "stand" and c["t"] == "digital")
for c in cells:
    if c["po"] == "stand" and c["t"] == "digital" and c["base"] in ("hit", "gone") and stand_n[c["ch"]] >= len(L):
        reach[c["ch"]] = max(reach.get(c["ch"], 0), c["h"])
marth = {(c["po"], c["laser"]): c["fr"] for c in cells if c["ch"] == "Marth" and c["t"] == "digital"}
gchars = sorted(started, key=lambda ch: -gain(ch))

# tall characters vs Marth
NAMED = ["Link", "Bowser", "Mewtwo", "Captain Falcon", "Sheik", "Ganondorf", "Peach", "Zelda"]
LEFT_OUT, DASH_ONLY = ["Marth", "Roy", "Falco"], ["Samus"]   # Falco left out by choice
measured = [c for c in NAMED if c in reach]
shortest = min(measured, key=lambda c: reach[c]) if measured else None
def why(ch):
    if ch in LEFT_OUT: return None
    if ch in NAMED: return "picked"
    if ch in DASH_ONLY: return "picked, dash only"
    if shortest and ch in reach and reach[ch] >= reach[shortest]: return f"as tall as {shortest}"
    return None
def has_cmp(ch):
    return any((ch, p, l) in {(c["ch"], c["po"], c["laser"]) for c in cells if c["t"] == "zps"} and (p, l) in marth
               for p in ("crouch", "dash_forward", "dash_back") for l in L if not (p == "crouch" and ch in DASH_ONLY))
tall = sorted([ch for ch in started if why(ch) and has_cmp(ch)], key=lambda ch: -reach.get(ch, 0))
def vs_marth(ch, p):
    if p == "crouch" and ch in DASH_ONLY: return np.nan
    return wmean([(c["fr"] - marth[(p, c["laser"])], c["w"]) for c in cells
                  if c["ch"] == ch and c["t"] == "zps" and c["po"] == p and (p, c["laser"]) in marth])
fig, A4, H = stack_fig("Who gains most from ZPS, and tall characters vs Marth",
    [(0.45, 0.3 * len(gchars), 0.3, 0.6), (1.15, ROW * len(gchars), 0.3, 0.66), (0.85, ROW * len(gchars), 0.3, 0.66),
     (1.1, 0.42 * max(1, len(tall)), 0.3, 0.66)], foot_in=0.75, title_size=16)
g = [gain(ch) for ch in gchars]
ax = A4[0]
ax.barh(range(len(gchars)), g, color=COL["zps"]); ax.invert_yaxis(); ax.set_yticks(range(len(gchars)), gchars)
for i, v in enumerate(g): ax.text(v + 0.05, i, f"{v:+.2f}", va="center", fontsize=11)
ax.set_xlim(0, max(g) * 1.25); ax.set_title("Average ZPS gain over DPS (frames)", loc="left")
ax = A4[1]
heat(ax, [[gain(ch, lambda c, h=h: c["ht"] == h) for h in HT] for ch in gchars], gchars, ["V. low", "Low", "Mid", "High", "V. high"],
     sg, "RdBu", center=0, title="ZPS gain by laser height")
ax = A4[2]
heat(ax, [[gain(ch, lambda c, p=p: c["po"] == p) for p in POST] for ch in gchars], gchars, [PL[p] for p in POST],
     sg, "RdBu", center=0, title="ZPS gain by posture")
ax = A4[3]
heat(ax, [[vs_marth(ch, p) for p in ("crouch", "dash_forward", "dash_back")] for ch in tall],
     [ch + ("*" if why(ch).startswith("as tall") else "") for ch in tall], ["Crouching", "Dash fwd", "Dash back"], sg, "RdBu", center=0,
     title="Tall characters: ZPS minus Marth's DPS\n(frames; red = below Marth's DPS, blue = above)")
extra = [ch for ch in tall if why(ch).startswith("as tall")]
note = "Tall = Ganondorf, Zelda, Mewtwo, Peach, Sheik, Bowser, Link and Captain Falcon, plus anyone at least as tall\nby standing reach. No Marth, Roy or Falco; Samus in dash postures only."
if extra: note += f"\n* {', '.join(extra)}: at least as tall as {shortest}, the shortest of the tall characters picked" + ("." if COMPLETE else " measured so far.")
fig.text(0.04, 0.08 / H, note, fontsize=8.5, color="#555", va="bottom")
fig.savefig(OUT + f"/snap4_gain_marth{SUFFIX}.png"); plt.close(fig)
print("ok")

# ---------- 8. how often each technique gives at least N frames
def share(rs, n): return 100 * wmean([(c["fr"] >= n, c["w"]) for c in rs])
NS = list(range(1, 7))
chars8 = sorted(started, key=lambda ch: -share([c for c in cells if c["ch"] == ch and c["t"] == "zps"], 2))
fig, A8, H = stack_fig("How often you get at least N frames",
    [(0.75, 2.4, 0.11, 0.86), (0.95, 2.1, 0.11, 0.86), (0.95, 2.1, 0.11, 0.86), (1.35, ROW * len(chars8), 0.3, 0.66)], foot_in=0.7)
for ax, groups, labels, title, pick in [
        (A8[0], NS, [f"{n}+" for n in NS], "Share of cells with a window of at least N frames", lambda g, t: share([c for c in cells if c["t"] == t], g)),
        (A8[1], HT, ["V. low", "Low", "Mid", "High", "V. high"], "At least 2 frames, by laser height", lambda g, t: share([c for c in cells if c["t"] == t and c["ht"] == g], 2)),
        (A8[2], POST, [PL[p] for p in POST], "At least 2 frames, by posture", lambda g, t: share([c for c in cells if c["t"] == t and c["po"] == g], 2))]:
    x = np.arange(len(groups)); bw = 0.2
    for i, t in enumerate(TECHS):
        v = [pick(g, t) for g in groups]
        ax.bar(x + (i - 1.5) * bw, v, bw, color=COL[t], label=TL[t])
        for xx, vv in zip(x + (i - 1.5) * bw, v):
            if np.isfinite(vv): ax.text(xx, vv + 1.5, f"{vv:.0f}", ha="center", fontsize=8, rotation=90)
    ax.set_xticks(x, labels); ax.set_ylim(0, 118); ax.set_yticks([0, 25, 50, 75, 100], ["0%", "25%", "50%", "75%", "100%"])
    ax.set_title(title, loc="left")
A8[0].set_xlabel("Window of at least…", fontsize=11)
A8[0].legend(ncol=4, frameon=False, loc="lower left", bbox_to_anchor=(0, 1.12), fontsize=10.5)
heat(A8[3], [[share([c for c in cells if c["ch"] == ch and c["t"] == t], 2) for t in TECHS] for ch in chars8], chars8,
     [TL[t] for t in TECHS], lambda v: f"{v:.0f}%", "Greens", title="Share of cells with at least 2 frames, by character")
_adt = [c for c in cells if c["t"] in ("adt49", "adt94")]; _big = [c for c in _adt if c["fr"] > 2]
fig.text(0.04, 0.1 / H, "\n".join(textwrap.wrap(f"ADT windows are almost always 2 frames or less: {len(_big)} of {len(_adt):,} ADT cells are bigger"
         + (f" ({', '.join(sorted({c['ch'] for c in _big}))})." if _big else "."), 104)), fontsize=9, color="#555")
fig.savefig(OUT + f"/snap8_at_least_n_frames{SUFFIX}.png"); plt.close(fig)

# ---------- 9. split windows (a gap inside the window): full counting only
if METRIC != "full": pass
else:
 exec(compile(r'''
def split_pct(rs):
    rs = [c for c in rs if c["fr"] > 0]
    return 100 * wmean([(len(c["chunks"]) > 1, c["w"]) for c in rs]) if rs else np.nan
def lost(rs): return wmean([(c["fr"] - (max(c["chunks"]) if c["chunks"] else 0), c["w"]) for c in rs])
ST = ["digital", "zps"]
chars9 = sorted(started, key=lambda ch: -split_pct([c for c in cells if c["ch"] == ch and c["t"] == "zps"]))
fig, A9, H = stack_fig("Split windows: gaps inside the window",
    [(0.6, 1.7, 0.3, 0.6), (0.7, 1.5, 0.3, 0.6), (1.2, ROW * len(chars9), 0.3, 0.3),
     (0.95, ROW * 5, 0.3, 0.66), (0.95, ROW * 5, 0.3, 0.66)], foot_in=0.75)
ax = A9[0]; v = [split_pct([c for c in cells if c["t"] == t]) for t in TECHS]
ax.barh(range(4), v, color=[COL[t] for t in TECHS]); ax.invert_yaxis(); ax.set_yticks(range(4), [TL[t] for t in TECHS])
for i, vv in enumerate(v): ax.text(vv + 0.6, i, f"{vv:.0f}%", va="center", fontsize=11)
ax.set_xlim(0, max(v) * 1.3 or 1); ax.set_title("Share of windows that are split", loc="left")
ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda x, _: f"{x:.0f}%"))
ax = A9[1]
full = [avg([c for c in cells if c["t"] == t]) for t in ST]
chunk = [wmean([((max(c["chunks"]) if c["chunks"] else 0), c["w"]) for c in cells if c["t"] == t]) for t in ST]
y = np.arange(len(ST))
ax.barh(y - 0.19, full, 0.36, color=[COL[t] for t in ST]); ax.barh(y + 0.19, chunk, 0.36, color=[COL[t] for t in ST], alpha=0.45)
for i in range(len(ST)):
    ax.text(full[i] + 0.04, i - 0.19, f"{full[i]:.2f}  full window", va="center", fontsize=10.5)
    ax.text(chunk[i] + 0.04, i + 0.19, f"{chunk[i]:.2f}  biggest solid chunk", va="center", fontsize=10.5)
ax.invert_yaxis(); ax.set_yticks(y, [TL[t] for t in ST]); ax.set_xlim(0, max(full) * 1.9)
ax.set_title("Full window vs biggest solid chunk (frames)", loc="left")
heat(A9[2], [[split_pct([c for c in cells if c["ch"] == ch and c["t"] == t]) for t in ST] for ch in chars9], chars9,
     [TL[t] for t in ST], lambda v: f"{v:.0f}%", "Purples", title="By character: % of windows split")
pos = A9[2].get_position(); axr = fig.add_axes([0.66, pos.y0, 0.3, pos.height])
heat(axr, [[lost([c for c in cells if c["ch"] == ch and c["t"] == t]) for t in ST] for ch in chars9], [""] * len(chars9),
     [TL[t] for t in ST], f2, "Purples", title="Frames outside the\nbiggest chunk")
A9[2].set_title("By character:\n% of windows split", loc="left", pad=28)
for ax, t in [(A9[3], "zps"), (A9[4], "digital")]:
    heat(ax, [[split_pct([c for c in cells if c["t"] == t and c["ht"] == h and c["po"] == p]) for p in POST] for h in HT],
         HT, [PL[p] for p in POST], lambda v: f"{v:.0f}%", "Purples", title=f"{TL[t]}: % of windows split, by height and posture")
_adt_split = sum(len(c["chunks"]) > 1 for c in cells if c["t"] in ("adt49", "adt94"))
fig.text(0.04, 0.1 / H, "A split window has more than one chunk of working frames, e.g. 3+1+1 (OOOxOxO): a 3-frame chunk plus two\nstray frames. The biggest solid chunk is the part you can realistically aim for." + (f" Only {_adt_split} ADT windows are split." if _adt_split else " ADT windows are never split."),
         fontsize=9, color="#555")
fig.savefig(OUT + f"/snap9_split_windows{SUFFIX}.png"); plt.close(fig)
''', 'snap9', 'exec'))

# ---------- 10. cheat sheet: best technique in each posture, per character (every laser counted equally)
if MODE == "laser":
    from matplotlib.patches import Rectangle as _R
    SHORT = {"digital": "DPS", "zps": "ZPS", "adt49": "A49", "adt94": "A94"}
    TIE = {"digital": "D", "zps": "Z", "adt49": "49", "adt94": "94"}
    plain = collections.defaultdict(list)
    for c in cells: plain[(c["ch"], c["ht"], c["po"], c["t"])].append(c["fr"])
    def tint(hexc, a=0.5):
        r, g, b = (int(hexc[i:i + 2], 16) for i in (1, 3, 5))
        return tuple((a * v + (1 - a) * 255) / 255 for v in (r, g, b))
    chars10 = [ch for ch in sorted(started, key=lambda ch: -avg([c for c in cells if c["ch"] == ch and c["t"] == "zps"]))]
    ncol = 2; nrow = -(-len(chars10) // ncol)
    cell_h, head_h, gap_h = 0.3, 0.62, 0.32
    blk = head_h + 5 * cell_h + gap_h
    Hh = 1.15 + 0.45 + nrow * blk + 0.75
    fig = plt.figure(figsize=(7.2, Hh))
    fig.text(0.04, 1 - 0.2 / Hh, "Cheat sheet: best technique in each posture", fontsize=18, weight="medium", va="top")
    fig.text(0.04, 1 - 0.62 / Hh, SUB.replace(" Every laser counted equally.", ""), fontsize=9.5, color="#555", va="top")
    hand = [_R((0, 0), 1, 1, color=tint(COL[t])) for t in TECHS] + [_R((0, 0), 1, 1, color="#e4e4e4"), _R((0, 0), 1, 1, fill=False, ec="black", lw=2)]
    fig.legend(hand, [TL[t] for t in TECHS] + ["Tie", "Best posture"], ncol=6, frameon=False, loc="upper left",
               bbox_to_anchor=(0.03, 1 - 1.08 / Hh), fontsize=9.5, handlelength=1.0, columnspacing=0.9)
    for k, ch in enumerate(chars10):
        r_, c_ = divmod(k, ncol)
        top = Hh - 1.6 - r_ * blk - head_h
        ax = fig.add_axes([0.115 + c_ * 0.5, (top - 5 * cell_h) / Hh, 0.37, 5 * cell_h / Hh])
        ax.set_xlim(0, 4); ax.set_ylim(5, 0); ax.axis("off")
        ax.text(-0.62, -0.95, ch, fontsize=12.5, weight="medium", ha="left", va="bottom")
        for j, p in enumerate(POST): ax.text(j + 0.5, -0.12, ["Stand", "Crouch", "Dash fwd", "Dash back"][j], ha="center", va="bottom", fontsize=9, color="#444")
        for i, h in enumerate(HT):
            ax.text(-0.08, i + 0.5, ["V. low", "Low", "Mid", "High", "V. high"][i], ha="right", va="center", fontsize=9, color="#444")
            vals = {}
            for p in POST:
                o = {t: sum(plain[(ch, h, p, t)]) / len(plain[(ch, h, p, t)]) for t in TECHS if plain[(ch, h, p, t)]}
                if len(o) == len(TECHS): vals[p] = o      # only once all four techniques have been measured
            best_p = max((max(o.values()), p) for p, o in vals.items())[0] if vals else None
            for j, p in enumerate(POST):
                if p not in vals:
                    ax.add_patch(_R((j + 0.04, i + 0.06), 0.92, 0.88, fill=False, ec="#d0d0d0", lw=0.6)); continue
                o = vals[p]; m = max(o.values()); win = [t for t in TECHS if abs(o[t] - m) < 1e-9]
                if m <= 0: face, label = "white", "—"
                elif len(win) == 1: face, label = tint(COL[win[0]]), f"{SHORT[win[0]]} {m:.1f}"
                else: face, label = "#e4e4e4", ("All" if len(win) == 4 else "/".join(TIE[t] for t in win)) + f" {m:.1f}"
                ax.add_patch(_R((j + 0.04, i + 0.06), 0.92, 0.88, color=face, lw=0))
                if m > 0 and best_p is not None and abs(m - best_p) < 1e-9:
                    ax.add_patch(_R((j + 0.06, i + 0.08), 0.88, 0.84, fill=False, ec="black", lw=1.8))
                ax.text(j + 0.5, i + 0.52, label, ha="center", va="center", fontsize=8.6 if len(label) < 9 else 7.6)
    fig.text(0.04, 0.12 / Hh, "Each cell: the technique with the biggest average window in that posture for that height type, and its size in frames.\n"
             "Ties: D = DPS, Z = ZPS, 49 = ADT 49, 94 = ADT 94. Outline = best posture for that height. — = nothing works." + ("\nEvery laser counted equally." if COMPLETE else "\nEmpty box = not measured yet. Every laser counted equally."),
             fontsize=8.5, color="#555")
    fig.savefig(OUT + f"/snap10_cheat_sheet{SUFFIX}.png"); plt.close(fig)

# ---------- 6. every height type by posture, and every posture by height type (same in both weightings)
if MODE == "laser":
    short = {"Very low": "V. low", "Very high": "V. high"}
    def cross(t, h, p): return avg([c for c in cells if c["t"] == t and c["ht"] == h and c["po"] == p])
    top = np.nanmax([cross(t, h, p) for t in TECHS for h in HT for p in POST])
    for fname, title, groups, cats, catlab, panel_title, pick in [
        ("snap6_each_height_by_posture", "Each laser height type, by posture", HT, POST, [PL[p] for p in POST],
         lambda h: f"{h} lasers ({_rng[h][0]:.2f}–{_rng[h][1]:.2f})", lambda g, k: (g, k)),
        ("snap7_each_posture_by_height", "Each posture, by laser height type", POST, HT, [short.get(h, h) for h in HT],
         lambda p: PL[p].replace("fwd", "forward"), lambda g, k: (k, g))]:
        n = len(groups); H = 2.0 + 2.75 * n + 0.5
        fig, axes = plt.subplots(n, 1, figsize=(7.2, H), sharey=True)
        fig.subplots_adjust(top=1 - 2.0 / H, bottom=0.85 / H, hspace=0.62, left=0.1, right=0.97)
        fig.text(0.04, 1 - 0.25 / H, title, fontsize=18, weight="medium", va="top")
        fig.text(0.04, 1 - 0.68 / H, SUB.replace(" Every laser counted equally.", ""), fontsize=9.5, color="#555", va="top")
        fig.legend(*axes[0].get_legend_handles_labels() if False else ([plt.Rectangle((0, 0), 1, 1, color=COL[t]) for t in TECHS], [TL[t] for t in TECHS]),
                   ncol=4, frameon=False, loc="upper left", bbox_to_anchor=(0.03, 1 - 1.2 / H), fontsize=11)
        for ax, g in zip(axes, groups):
            x = np.arange(len(cats)); w = 0.2
            for i, t in enumerate(TECHS):
                v = [cross(t, *pick(g, k)) for k in cats]
                ax.bar(x + (i - 1.5) * w, v, w, color=COL[t], label=TL[t])
                for xx, vv in zip(x + (i - 1.5) * w, v):
                    if np.isfinite(vv): ax.text(xx, vv + 0.08, f"{vv:.1f}", ha="center", fontsize=8.5, rotation=90)
            ax.set_xticks(x, catlab); ax.set_ylabel("Frames"); ax.set_title(panel_title(g), loc="left", fontsize=13)
            ax.set_ylim(0, top * 1.22); ax.tick_params(labelleft=True)
        fig.text(0.04, 0.12 / H, "Same frame scale on every chart. Average window over " + ("all 25 characters." if COMPLETE else "the characters measured so far."), fontsize=9, color="#555")
        fig.savefig(OUT + f"/{fname}{SUFFIX}.png"); plt.close(fig)

# ---------- 5. tall characters: how many laser heights ZPS catches at all vs Marth's DPS
if MODE != "laser" or METRIC != "full": raise SystemExit(print("ok"))
from matplotlib.patches import Rectangle
from matplotlib.colors import TwoSlopeNorm
zps_fr = {(c["ch"], c["po"], c["laser"]): c["fr"] for c in cells if c["t"] == "zps"}
order = sorted(L, key=lambda k: L[k]["height"])                    # laser ids, low to high
CP = [p for p in ("crouch", "dash_forward", "dash_back")]
def counts(ch, p):
    if p == "crouch" and ch in DASH_ONLY: return None
    both = [l for l in order if (ch, p, l) in zps_fr and (p, l) in marth]
    if not both: return None
    z = sum(zps_fr[(ch, p, l)] > 0 for l in both); m = sum(marth[(p, l)] > 0 for l in both)
    return z, m, len(both)
rows_b = [(ch, p) for ch in tall for p in CP if counts(ch, p)]
fig, A5, H = stack_fig("How many laser heights tall characters can ZPS,\nvs Marth's DPS",
    [(1.1, 0.42 * max(1, len(tall)), 0.3, 0.66), (1.0, 0.24 * max(1, len(rows_b)), 0.3, 0.66)], foot_in=1.5, title_size=16, title_lines=2)
# panel A: count table
ax = A5[0]
M = np.full((len(tall), 3), np.nan); T = [["—"] * 3 for _ in tall]
for i, ch in enumerate(tall):
    for j, p in enumerate(CP):
        r = counts(ch, p)
        if r:
            z, m, n = r; M[i, j] = z - m
            T[i][j] = f"{z} vs {m}" + ("" if n == len(order) else f"\n(of {n})")
lim = np.nanmax(np.abs(M)) if np.isfinite(M).any() else 1
ax.imshow(np.ma.masked_invalid(M), cmap="RdBu", norm=TwoSlopeNorm(0, -lim, lim), aspect="auto")
for i in range(len(tall)):
    for j in range(3):
        dark = np.isfinite(M[i, j]) and abs(M[i, j]) / lim > 0.65
        ax.text(j, i, T[i][j], ha="center", va="center", fontsize=12 if "\n" not in T[i][j] else 10.5, color="white" if dark else "black")
ax.set_xticks(range(3), [PL[p] for p in CP]); ax.set_yticks(range(len(tall)), [ch + ("*" if why(ch).startswith("as tall") else "") for ch in tall])
ax.tick_params(length=0); ax.xaxis.tick_top()
for s_ in ax.spines.values(): s_.set_visible(False)
ax.set_title("Laser heights caught at all (ZPS vs Marth's DPS)\nBlue = ZPS catches more, red = fewer", loc="left", pad=28)
# panel B: which heights
CAT = {"both": "#5a5a5a", "zps": COL["zps"], "dps": COL["digital"], "neither": "#e6e6e6"}
ax = A5[1]
for i, (ch, p) in enumerate(rows_b):
    for j, l in enumerate(order):
        if (ch, p, l) in zps_fr and (p, l) in marth:
            z, m = zps_fr[(ch, p, l)] > 0, marth[(p, l)] > 0
            col = CAT["both" if z and m else "zps" if z else "dps" if m else "neither"]
            ax.add_patch(Rectangle((j + 0.1, i + 0.1), 0.8, 0.8, color=col, lw=0))
        else:
            ax.add_patch(Rectangle((j + 0.12, i + 0.12), 0.76, 0.76, fill=False, ec="#c8c8c8", lw=0.8))
ax.set_xlim(0, len(order)); ax.set_ylim(len(rows_b), 0)
ax.set_yticks([i + 0.5 for i in range(len(rows_b))], [f"{ch} · {PL[p].lower()}" for ch, p in rows_b], fontsize=11)
ax.tick_params(length=0)
for s_ in ax.spines.values(): s_.set_visible(False)
# height-type bands above the strip
types = [L[l]["height_type"] for l in order]; short = {"Very low": "V. low", "Very high": "V. high"}
j0 = 0
for j in range(1, len(order) + 1):
    if j == len(order) or types[j] != types[j0]:
        ax.text((j0 + j) / 2, -0.25, short.get(types[j0], types[j0]), ha="center", va="bottom", fontsize=10.5, color="#333")
        if j < len(order): ax.plot([j, j], [-0.15, len(rows_b)], color="#999", lw=0.8, clip_on=False)
        j0 = j
ax.set_xticks([0.5, len(order) - 0.5], [f"{L[order[0]]['height']:.2f}", f"{L[order[-1]]['height']:.2f}"], fontsize=10)
ax.set_xlabel("Laser height, low to high (one square per laser)", fontsize=10.5, color="#333")
ax.set_title("Which laser heights each one catches", loc="left", pad=30)
handles = [Rectangle((0, 0), 1, 1, color=CAT[k]) for k in ("both", "zps", "dps", "neither")] + [Rectangle((0, 0), 1, 1, fill=False, ec="#c8c8c8")]
if COMPLETE: handles = handles[:4]
fig.legend(handles, ["Both", "Only character's ZPS", "Only Marth's DPS", "Neither", "Not measured yet"][:len(handles)],
           loc="lower left", bbox_to_anchor=(0.04, 0.42 / H), ncol=3, frameon=False, fontsize=10, handlelength=1.1, columnspacing=1.2)
note = "Caught = a window of at least 1 frame." + ("" if any(p == "dash_back" for p, _ in marth) else " No dash back yet: Marth's dash back hasn't been measured.")
if extra: note += f"\n* {', '.join(extra)}: at least as tall as {shortest}, the shortest of the tall characters picked" + ("." if COMPLETE else " measured so far.")
fig.text(0.04, 0.06 / H, note, fontsize=8.5, color="#555", va="bottom")
fig.savefig(OUT + "/snap5_tall_laser_counts.png")
