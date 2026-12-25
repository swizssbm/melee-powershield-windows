"""Charts jump1 to jump25: how many lasers each press frame powershields, frames counted from Falco's jump."""
import os, collections, textwrap, statistics
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.colors import LinearSegmentedColormap, to_rgb
from matplotlib.patches import Rectangle
from jdata import *
for f in (ROOT / "chart_scripts" / "fonts").glob("Inter-*.ttf"): font_manager.fontManager.addfont(str(f))
plt.rcParams.update({"font.family": "Inter", "font.size": 12, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.titleweight": "medium", "axes.titlesize": 14, "figure.dpi": 150})
TL = {"digital": "DPS", "zps": "ZPS", "adt49": "ADT 49", "adt94": "ADT 94"}
COL = {"digital": "#0072B2", "zps": "#E69F00", "adt49": "#009E73", "adt94": "#CC79A7"}
PL = {"stand": "Standing", "crouch": "Crouching"}
METRIC = os.environ.get("METRIC", "full")
SUF = {"solid": "_solid", "adjusted": "_adjusted"}.get(METRIC, "")
cells = load(METRIC); K, KT = per_frame(cells)
CH = sorted({c["ch"] for c in cells}); BUG = ["Marth", "Roy", "Samus"]; assert set(BUG) <= set(CH)
NORMAL = [ch for ch in CH if ch not in BUG]
BUGNAME = "Characters with bugged crouch powershield"
BUGNOTE = "Bugged crouch powershield: Marth, Roy, Samus. Normal crouch powershield: the other 22 characters."
# standing: every character; crouching: every character, the 22 with a normal crouch powershield, and the bugged-crouch three
GROUPS = [("stand", "All 25", CH), ("crouch", "All 25", CH), ("crouch", "Normal crouch (22)", NORMAL), ("crouch", "Bugged crouch (3)", BUG)]
GCOL = ["All 25", "All 25", "Normal\ncrouch (22)", "Bugged\ncrouch (3)"]
FR = (lambda v: f"{v:.1f}") if METRIC == "adjusted" else (lambda v: f"{v:.0f}")
F2 = lambda v: f"{v:.1f}"
MNOTE = {"full": "Every working frame counts.",
         "solid": "Split windows: only each laser's biggest solid chunk of working frames counts.",
         "adjusted": "Split windows gap-adjusted: frames outside a laser's biggest solid chunk count as the share of "
                     "those other frames that work, so counts can be fractional."}[METRIC]
SUB = "\n".join(textwrap.wrap(("Final Dolphin results (Dec 19)" if ORIGINAL else "Corrected results (Dec 23)") + ": 25 characters, standing and crouching, all 49 short-hop "
                              "laser timings (47 heights), every one counted equally. " + MNOTE, 92))
JNOTE = ("Jump frame 1 = Falco's first jumpsquat frame; his first airborne frame is jump frame 6. A laser from B on\n"
         "airborne frame b appears on jump frame b + 17. A press frame is the frame the shield input starts (for ADT,\n"
         "the one-frame lightshield). Dashes timed to the jump are in chart 27.")
DNOTE = ("49 timings: the 47 heights, plus B13 with no fast fall and B14 + FF25, which repeat the heights of lasers 35 and 47. Those two "
         "weren't run on their own; their results are lasers 35 and 47 moved 4 frames later (exact for standing and crouching).")
def bestc(ch, po, t): return best(K[(ch, po, t)])[0]
def gmean(chars, po, t): return statistics.mean(bestc(ch, po, t) for ch in chars)

def stack_fig(title, panels, foot_in, title_size=17, sub=SUB):
    t_lines = title.count("\n") + 1; s_lines = sub.count("\n") + 1
    head = 0.2 + 0.32 * t_lines + 0.1 + 0.17 * s_lines + 0.25
    H = head + sum(g + h for g, h, _, _ in panels) + foot_in
    fig = plt.figure(figsize=(7.2, H))
    fig.text(0.04, 1 - 0.2 / H, title, fontsize=title_size, weight="medium", va="top")
    fig.text(0.04, 1 - (0.2 + 0.32 * t_lines + 0.08) / H, sub, fontsize=9.5, color="#555", va="top")
    y, axes = H - head, []
    for g, h, left, width in panels:
        y -= g; axes.append(fig.add_axes([left, (y - h) / H, width, h / H])); y -= h
    return fig, axes, H
def foot(fig, H, text, y_in=0.15, gap=0.18):
    """Footnote at the bottom. If it would run into anything above it (axes, their labels, other text),
    the figure grows at the bottom and everything else moves up, so nothing overlaps."""
    text = "\n".join(w for para in text.split("\n") for w in (textwrap.wrap(para, 118) or [""]))
    W_, H_ = fig.get_size_inches()
    t = fig.text(0.04, y_in / H_, text, fontsize=8.5, color="#555", va="bottom")
    fig.canvas.draw(); r = fig.canvas.get_renderer(); dpi = fig.dpi
    top = t.get_window_extent(r).y1 / dpi
    others = [ax.get_tightbbox(r).y0 / dpi for ax in fig.axes] + \
             [x.get_window_extent(r).y0 / dpi for x in fig.texts if x is not t and x.get_text().strip()]
    low = min(others)
    if low - top < gap:
        delta = top + gap - low; newH = H_ + delta
        for ax in fig.axes:
            x0, y0, w, h = ax.get_position().bounds
            ax.set_position([x0, (y0 * H_ + delta) / newH, w, h * H_ / newH])
        for x in fig.texts:
            if x is t: continue
            px, py = x.get_position(); x.set_position((px, (py * H_ + delta) / newH))
        fig.set_size_inches(W_, newH)
        t.set_position((0.04, y_in / newH))
def heat(ax, M, rows, cols, fmt, cmap, vmax=None, center=False, title="", fs=11):
    M = np.array(M, dtype=float)
    if center:
        m = np.nanmax(np.abs(M)) or 1; vmin, vmax = -m, m
    else:
        vmin, vmax = 0, vmax or (np.nanmax(M) or 1)
    ax.imshow(M, cmap=cmap, vmin=vmin, vmax=vmax, aspect="auto")
    for i in range(M.shape[0]):
        for j in range(M.shape[1]):
            v = M[i, j]; lvl = abs(v) / vmax if center else v / vmax
            ax.text(j, i, fmt(v), ha="center", va="center", fontsize=fs, color="white" if lvl > 0.75 else "#222")
    ax.set_xticks(range(len(cols)), cols); ax.set_yticks(range(len(rows)), rows)
    ax.tick_params(length=0); ax.xaxis.tick_top()
    for s in ax.spines.values(): s.set_visible(False)
    if title: ax.set_title(title, loc="left", pad=34, fontsize=13)
def seq_cmap(hexcol):
    c = np.array(to_rgb(hexcol)); dark = c * 0.55
    return LinearSegmentedColormap.from_list("x", [(1, 1, 1), tuple(0.25 + 0.75 * c), tuple(c), tuple(dark)])
OUT = os.environ.get("PS_OUT", str(ROOT / "charts")) + "/"; os.makedirs(OUT, exist_ok=True)
def save(fig, name):
    fig.savefig(OUT + name + SUF + ".png", dpi=150); plt.close(fig)

GTITLE = {("stand", "All 25"): "Standing, average character", ("crouch", "All 25"): "Crouching, average character",
          ("crouch", "Normal crouch (22)"): "Crouching, normal crouch powershield (22 characters)",
          ("crouch", "Bugged crouch (3)"): "Crouching, bugged crouch powershield (Marth, Roy, Samus)"}
# ---------- 1. overview
fig, (a1, a2, a3, a4), _ = stack_fig("How the four powershields compare,\ncounted from Falco's jump",
                                  [(0.55, 1.55, 0.17, 0.30), (-1.55, 1.55, 0.64, 0.30), (1.95, 1.5, 0.2, 0.74),
                                   (0.75, 2.2, 0.04, 0.92)], foot_in=1.3)
for ax, po in ((a1, "stand"), (a2, "crouch")):
    vals = [gmean(CH, po, t) for t in TECHS]
    ax.barh(range(4), vals, color=[COL[t] for t in TECHS], height=0.62); ax.invert_yaxis()
    ax.set_yticks(range(4), [TL[t] for t in TECHS] if po == "stand" else [""] * 4)
    for i, v in enumerate(vals): ax.text(v + 0.3, i, F2(v), va="center", fontsize=11)
    ax.set_xlim(0, 21); ax.set_xticks([0, 5, 10, 15, 20]); ax.tick_params(axis="y", length=0)
    ax.set_title(PL[po], loc="left", fontsize=12, color="#333")
fig.text(0.04, a1.get_position().y1 + 0.42 / fig.get_figheight(),
         "Most lasers one press frame catches, average character (of 49)", fontsize=13, weight="medium")
M = [[gmean(chs, po, t) for po, _, chs in GROUPS] for t in TECHS]
heat(a3, M, [TL[t] for t in TECHS], GCOL, F2, "Blues", vmax=25,
     title="Same, by group: average of each character's best press frame")
a3.text(0, -2.2, "Standing", ha="center", va="center", fontsize=12, weight="medium", color="#333")
a3.text(2, -2.2, "Crouching", ha="center", va="center", fontsize=12, weight="medium", color="#333")
a3.set_title(a3.get_title(loc="left"), loc="left", pad=68, fontsize=13)
a3.axvline(0.5, color="white", lw=4)
pairs = [("zps", "digital"), ("adt49", "digital"), ("adt94", "digital"), ("zps", "adt49"), ("zps", "adt94"), ("adt49", "adt94")]
rows = []
for x, y in pairs:
    vs = [(bestc(ch, po, x), bestc(ch, po, y)) for ch in CH for po in POSTS]
    n = len(vs)
    rows.append([f"{TL[x]} vs {TL[y]}", f"{100 * sum(p > q + 1e-9 for p, q in vs) / n:.0f}%",
                 f"{100 * sum(abs(p - q) < 1e-9 for p, q in vs) / n:.0f}%", f"{100 * sum(q > p + 1e-9 for p, q in vs) / n:.0f}%",
                 f"{statistics.mean(p - q for p, q in vs):+.1f}"])
a4.axis("off"); a4.set_title("Head to head: best press frame, same character and posture (50 pairs)", loc="left", fontsize=13)
tb = a4.table(cellText=rows, colLabels=["", "First\ncatches more", "Same", "Second\ncatches more", "Avg diff\n(lasers)"],
              loc="upper center", cellLoc="center", colWidths=[0.3, 0.18, 0.12, 0.18, 0.18])
tb.auto_set_font_size(False); tb.set_fontsize(11); tb.scale(1, 1.75)
for (r, c), cell in tb.get_celld().items():
    cell.set_edgecolor("#ddd")
    if r == 0: cell.set_facecolor("#f3f3f3"); cell.set_height(cell.get_height() * 1.35)
foot(fig, fig.get_figheight(), BUGNOTE + " " + DNOTE + "\n" + JNOTE)
save(fig, "jump1_overview")

# ---------- 2. average curves
_mean = lambda po, t, j: statistics.mean(K[(ch, po, t)].get(j, 0) for ch in CH)
JR = range(34, max([61] + [j for j in range(62, 110) if any(_mean(po, t, j) >= 0.1 for po in POSTS for t in TECHS)]) + 1)
fig, axs = stack_fig("Lasers caught on each press frame", [(0.5, 1.75, 0.11, 0.86), (0.7, 1.75, 0.11, 0.86),
                                                           (0.7, 1.75, 0.11, 0.86), (0.7, 1.75, 0.11, 0.86)], foot_in=1.55)[:2]
for ax, (po, gname, chs) in zip(axs, GROUPS):
        top = 0
        for t in TECHS:
            ys = [statistics.mean(K[(ch, po, t)].get(j, 0) for ch in chs) for j in JR]
            pk = int(np.argmax(ys)); top = max(top, ys[pk])
            ax.plot(list(JR), ys, color=COL[t], lw=2, marker="o", ms=4.5, mec="white", mew=1,
                    label=f"{TL[t]}  (peak {ys[pk]:.1f} on frame {JR[pk]})")
        ax.set_title(GTITLE[(po, gname)], loc="left", fontsize=13)
        ax.set_xlim(JR[0] - 0.5, JR[-1] + 0.5); ax.set_ylim(0, top * 1.5)
        ax.grid(axis="y", color="#e6e6e6", lw=0.8); ax.set_axisbelow(True)
        ax.set_ylabel("Lasers caught (of 49)", fontsize=10)
        ax.legend(fontsize=9, frameon=False, loc="upper left", ncol=2, handlelength=1.4, columnspacing=1.0)
        ax.tick_params(labelsize=10)
axs[-1].set_xlabel("Press frame, counted from Falco's jump", fontsize=11)
foot(fig, fig.get_figheight(), "Each point: lasers that pressing on that frame would powershield, averaged over the characters. "
     "Every character's own best frame catches more than the peak of the average (characters peak on different frames).\n" + JNOTE)
save(fig, "jump2_curves")

# ---------- 3. ZPS gain over DPS
order = sorted(CH, key=lambda ch: -(bestc(ch, "stand", "zps") - bestc(ch, "stand", "digital")
                                     + bestc(ch, "crouch", "zps") - bestc(ch, "crouch", "digital")))
fig, (b1, b2), _ = stack_fig("What ZPS adds over DPS, counted from the jump",
                          [(0.5, len(GROUPS) * 0.42, 0.36, 0.52), (1.15, 0.36 * 25, 0.27, 0.69)], foot_in=1.12)
lab, gv = [], []
for po, gname, chs in GROUPS:
    lab.append(f"{gname}, {PL[po].lower()}"); gv.append(gmean(chs, po, "zps") - gmean(chs, po, "digital"))
b1.barh(range(len(GROUPS)), gv, color=COL["zps"], height=0.6); b1.invert_yaxis(); b1.set_yticks(range(len(GROUPS)), lab)
for k, v in enumerate(gv):
    po, _, chs = GROUPS[k]
    b1.text(v + 0.25, k, f"+{v:.1f}   ({gmean(chs, po, 'digital'):.1f} → {gmean(chs, po, 'zps'):.1f})", va="center", fontsize=10.5)
b1.set_xlim(0, max(gv) * 1.75); b1.tick_params(axis="y", length=0)
b1.set_title("Extra lasers ZPS's best press frame catches (DPS best → ZPS best)", loc="left", fontsize=13, x=-0.6)
M = [[bestc(ch, po, "zps") - bestc(ch, po, "digital") for po in POSTS] for ch in order]
T = [[f"{FR(bestc(ch, po, 'digital'))} → {FR(bestc(ch, po, 'zps'))}   ({bestc(ch, po, 'zps') - bestc(ch, po, 'digital'):+.{1 if METRIC == 'adjusted' else 0}f})"
      for po in POSTS] for ch in order]
GMAX = max(max(r) for r in M)
heat(b2, M, order, [PL[po] for po in POSTS], lambda v: "", LinearSegmentedColormap.from_list("z", [(1, 1, 1), COL["zps"]]), vmax=GMAX, title="Each character: DPS best → ZPS best (gain)")
for r, row in enumerate(T):
    for c, s in enumerate(row):
        b2.text(c, r, s, ha="center", va="center", fontsize=10.5, color="#222")
foot(fig, fig.get_figheight(), "Each technique at its own best press frame. Sorted by total gain (standing + crouching).\n" + BUGNOTE + "\n" + JNOTE)
save(fig, "jump3_zps_gain")

# ---------- 4/5. per-character breakdown
for po, num in (("stand", 4), ("crouch", 5)):
    js = [j for ch in CH for t in TECHS for j, v in K[(ch, po, t)].items() if v > 0]
    cols = list(range(min(js), max(js) + 1))
    vmax = max(v for ch in CH for t in TECHS for v in K[(ch, po, t)].values())
    rh = 0.255; ph = rh * 25
    fig, axs, H = stack_fig(f"{PL[po]}: lasers caught on each press frame,\nevery character", [(0.85 if k == 0 else 1.05, ph, 0.2, 0.71) for k in range(4)],
                            foot_in=1.05)
    for ax, t in zip(axs, TECHS):
        M = [[K[(ch, po, t)].get(j, 0) for j in cols] for ch in CH]
        heat(ax, M, CH, [str(j) for j in cols], lambda v: "" if v < 1e-9 else FR(v), seq_cmap(COL[t]), vmax=vmax, fs=7.5)
        ax.tick_params(labelsize=8.5)
        for r, ch in enumerate(CH):
            m, bj = best(K[(ch, po, t)])
            for j in bj:
                ax.add_patch(Rectangle((cols.index(j) - 0.5, r - 0.5), 1, 1, fill=False, ec="#111", lw=1.3))
            ax.text(len(cols) - 0.2, r, FR(m), va="center", fontsize=8.5, weight="medium")
        ax.text(len(cols) - 0.2, -1.1, "Best", va="center", fontsize=8.5, color="#555")
        ax.set_title(f"{TL[t]}  (average best frame {gmean(CH, po, t):.1f})", loc="left", pad=22, fontsize=13, color=COL[t] if t != "adt49" else "#00785A")
    fig.text(0.04, (H - 0.2 - 0.64 - 0.1 - 0.17 * (SUB.count(chr(10)) + 1) - 0.12) / H,
             "Columns: press frame counted from Falco's jump. Boxed: that character's best frame(s).", fontsize=9.5, color="#333", va="top")
    foot(fig, H, JNOTE)
    save(fig, f"jump{num}_breakdown_{'standing' if po == 'stand' else 'crouching'}")

# ---------- 6. which height types the best frame catches
def type_share(chs, po, t, ht):
    vals = []
    for ch in chs:
        m, bj = best(K[(ch, po, t)])
        vals.append(statistics.mean(KT[(ch, po, t)][ht].get(j, 0) for j in bj) / NT[ht] if bj else 0)
    return 100 * statistics.mean(vals)
rows6 = [(po, t) for po in POSTS for t in TECHS]
fig, (c1, c2, c3), _ = stack_fig("Which laser heights the best press frame catches",
                              [(1.05, 0.38 * 8, 0.27, 0.69), (1.25, 0.38 * 4, 0.27, 0.69), (1.25, 0.38 * 4, 0.27, 0.69)], foot_in=1.25)
for ax, chs, rws, ttl in ((c1, CH, rows6, "Average character: share of each height type caught"),
                          (c2, NORMAL, [("crouch", t) for t in TECHS], "Normal crouch powershield (22 characters)"),
                          (c3, BUG, [("crouch", t) for t in TECHS], "Bugged crouch powershield (Marth, Roy, Samus)")):
    M = [[type_share(chs, po, t, ht) for ht in HT] for po, t in rws]
    heat(ax, M, [f"{PL[po]} {TL[t]}" for po, t in rws], [f"{h}\n({NT[h]})" for h in HT], lambda v: f"{v:.0f}%", "Blues", vmax=100,
         title=ttl, fs=10.5)
    if len(rws) == 8: ax.axhline(3.5, color="white", lw=4)
foot(fig, fig.get_figheight(), "At each character's best press frame (ties averaged). Height types (timings): very low 4.49–7.00 (13), low 7.99–9.46 (7), mid 9.94–14.00, "
     "high 14.99–17.50 (too high for Falco's standing DPS), very high 18.49–20.75 (too high for Marth's standing DPS).\n" + JNOTE)
save(fig, "jump6_height_types")

# ---------- 7-11. most lasers one press frame catches within each height type / each B frame
F = fire_groups(cells)
def tmax(ch, po, t, ht): return max(KT[(ch, po, t)][ht].values(), default=0)
def fmax(ch, po, t, b): return max(F[(ch, po, t)][b].values(), default=0)
def ratio_heat(ax, M, D, rows, cols, title, fs=10.5, cmap="Blues"):
    """M = average max counts, D = group sizes per column; shaded by M / D."""
    R = np.array(M) / np.array(D)[None, :]
    heat(ax, R, rows, cols, lambda v: "", cmap, vmax=1, title=title)
    for i in range(R.shape[0]):
        for j in range(R.shape[1]):
            ax.text(j, i, f"{M[i][j]:.1f}/{D[j]}", ha="center", va="center", fontsize=fs, color="white" if R[i, j] > 0.75 else "#222")

# 7. height types: summary
fig, axs, H = stack_fig("Most lasers of each height type\none press frame catches",
                        [(1.05 if k == 0 else 1.2, 0.4 * 4, 0.2, 0.76) for k in range(len(GROUPS))], foot_in=1.4)
for ax, (po, gname, chs) in zip(axs, GROUPS):
    M = [[statistics.mean(tmax(ch, po, t, ht) for ch in chs) for ht in HT] for t in TECHS]
    ratio_heat(ax, M, [NT[h] for h in HT], [TL[t] for t in TECHS], [f"{h}\n({NT[h]})" for h in HT], GTITLE[(po, gname)])
foot(fig, H, "Each character's best press frame for that height type alone (it can differ from type to type), averaged over the characters. "
     "Height types (timings): very low 4.49–7.00 (13), low 7.99–9.46 (7), mid 9.94–14.00, high 14.99–17.50, very high 18.49–20.75.\n" + JNOTE)
save(fig, "jump7_height_type_max")

# 8. height types: every character
fig, axs, H = stack_fig("Most lasers of each height type one press frame\ncatches, every character",
                        [(1.05, 0.25 * 25, 0.25, 0.72), (1.25, 0.25 * 25, 0.25, 0.72)], foot_in=1.1)
for ax, po in zip(axs, POSTS):
    M = np.array([[tmax(ch, po, t, ht) / NT[ht] for t in TECHS for ht in HT] for ch in CH])
    ax.imshow(np.zeros_like(M), cmap="Greys", vmin=0, vmax=1, aspect="auto")
    for gi, t in enumerate(TECHS):
        cm = seq_cmap(COL[t])
        for i, ch in enumerate(CH):
            for hi, ht in enumerate(HT):
                j = gi * 5 + hi; v = M[i, j]
                ax.add_patch(Rectangle((j - 0.5, i - 0.5), 1, 1, color=cm(v * 0.85), lw=0))
                ax.text(j, i, FR(tmax(ch, po, t, ht)), ha="center", va="center", fontsize=8, color="white" if v * 0.85 > 0.75 else "#222")
        ax.text(gi * 5 + 2, -2.3, TL[t], ha="center", va="center", fontsize=11, weight="medium", color=COL[t] if t != "adt49" else "#00785A")
    for x in (4.5, 9.5, 14.5): ax.axvline(x, color="white", lw=3)
    ax.set_xticks(range(20), [f"{ {'Very low': 'VL', 'Very high': 'VH'}.get(h, h)}\n{NT[h]}" for _ in TECHS for h in HT], fontsize=7)
    ax.set_yticks(range(25), CH, fontsize=8.5); ax.tick_params(length=0); ax.xaxis.tick_top()
    for sp in ax.spines.values(): sp.set_visible(False)
    ax.text(-0.5, -3.6, PL[po], ha="left", va="center", fontsize=14, weight="medium")
foot(fig, H, "Column labels: height type and how many lasers it has (VL = very low, VH = very high). Each number is the most lasers "
     "of that type one press frame catches for that character.\n" + JNOTE)
save(fig, "jump8_height_type_max_characters")

# 9. B frames: summary
BS = list(range(1, 15))
fig, axs, H = stack_fig("Most lasers fired on the same frame\none press frame catches",
                        [(1.05 if k == 0 else 1.2, 0.4 * 4, 0.13, 0.85) for k in range(len(GROUPS))], foot_in=1.55)
for ax, (po, gname, chs) in zip(axs, GROUPS):
    M = [[statistics.mean(fmax(ch, po, t, b) for ch in chs) for b in BS] for t in TECHS]
    ratio_heat(ax, M, [NB[b] for b in BS], [TL[t] for t in TECHS], [f"B{b}\n({NB[b]})" for b in BS], GTITLE[(po, gname)], fs=7.5)
foot(fig, H, "Columns: lasers grouped by the airborne frame Falco presses B (B1 is the gravity laser); in brackets, how many lasers that frame "
     "fires. Each character's best press frame for that group, averaged over the characters.\n" + DNOTE + "\n" + JNOTE)
save(fig, "jump9_fire_frame_max")

# 10/11. B frames: every character
for po, num in (("stand", 10), ("crouch", 11)):
    fig, axs, H = stack_fig(f"{PL[po]}: most lasers fired on the same frame\none press frame catches, every character",
                            [(0.85 if k == 0 else 1.05, 0.255 * 25, 0.2, 0.74) for k in range(4)], foot_in=1.25)
    for ax, t in zip(axs, TECHS):
        M = [[fmax(ch, po, t, b) / NB[b] for b in BS] for ch in CH]
        heat(ax, M, CH, [f"B{b}\n({NB[b]})" for b in BS], lambda v: "", seq_cmap(COL[t]), vmax=1 / 0.85, fs=8)
        for i, ch in enumerate(CH):
            for j, b in enumerate(BS):
                v = fmax(ch, po, t, b)
                ax.text(j, i, FR(v), ha="center", va="center", fontsize=8, color="white" if v / NB[b] * 0.85 > 0.75 else "#222")
        ax.tick_params(labelsize=8.5)
        ax.set_title(TL[t], loc="left", pad=30, fontsize=13, color=COL[t] if t != "adt49" else "#00785A")
    foot(fig, H, "Columns: airborne frame Falco presses B (B1 = gravity laser), with how many lasers that frame fires. Each number is the most of "
         "those lasers one press frame catches for that character. \n" + DNOTE + "\n" + JNOTE)
    save(fig, f"jump{num}_fire_frame_max_{'standing' if po == 'stand' else 'crouching'}")

# ---------- 12-13. timing forgiveness
from matplotlib.lines import Line2D
SETS = collections.defaultdict(list)
for c in cells: SETS[(c["ch"], c["po"], c["t"])].append(set(c["fw"]))
def f_avg(ch, po, t, r):
    """most lasers caught on average when the press lands evenly on best-r .. best+r (best chosen for that)"""
    c = K[(ch, po, t)]
    return max((sum(c.get(J + d, 0) for d in range(-r, r + 1)) / (2 * r + 1) for J in c), default=0)
def f_sure(ch, po, t, r):
    """most lasers caught on every frame from best-r to best+r"""
    ss = SETS[(ch, po, t)]; js = {j for s_ in ss for j in s_}
    return max((sum(set(range(J - r, J + r + 1)) <= s_ for s_ in ss) for J in js), default=0)
RS = [0, 1, 2, 3]
fig, axs, H = stack_fig("How forgiving each technique is:\nlasers caught when your timing is off",
                        [(0.95, 1.7, 0.11, 0.86), (0.75, 1.7, 0.11, 0.86), (0.75, 1.7, 0.11, 0.86), (0.75, 1.7, 0.11, 0.86),
                         (1.8, 1.6, 0.13, 0.85)], foot_in=1.55)
TB = axs[4]
for ax, (po, gname, chs) in zip(axs[:4], GROUPS):
    for t in TECHS:
        av = [statistics.mean(f_avg(ch, po, t, r) for ch in chs) for r in RS]
        su = [statistics.mean(f_sure(ch, po, t, r) for ch in chs) for r in RS]
        ax.plot(RS, av, color=COL[t], lw=2, marker="o", ms=5, mec="white", mew=1)
        ax.plot(RS, su, color=COL[t], lw=1.6, ls=(0, (3, 2)), marker="o", ms=4, mec="white", mew=1)
    ax.set_xticks(RS, ["Perfect", "±1 frame", "±2 frames", "±3 frames"]); ax.set_xlim(-0.15, 3.15)
    ax.set_ylim(0, None); ax.grid(axis="y", color="#e6e6e6", lw=0.8); ax.set_axisbelow(True)
    ax.set_ylabel("Lasers caught (of 49)", fontsize=10); ax.tick_params(labelsize=10)
    ax.set_title(GTITLE[(po, gname)], loc="left", fontsize=13)
handles = [Line2D([], [], color=COL[t], lw=2.5, label=TL[t]) for t in TECHS] + \
          [Line2D([], [], color="#444", lw=2, label="average over those frames"), Line2D([], [], color="#444", lw=1.6, ls=(0, (3, 2)), label="caught on every one of them")]
axs[0].legend(handles=handles, ncol=3, fontsize=9, frameon=False, loc="lower left", bbox_to_anchor=(0, 1.13), handlelength=2.2, columnspacing=1.2)
M = []; cols = []
for po, gname, chs in GROUPS:
    cols += ["Perf.", "±1\navg", "±1\nsure"]
for t in TECHS:
    row = []
    for po, gname, chs in GROUPS:
        row += [statistics.mean(f_avg(ch, po, t, 0) for ch in chs), statistics.mean(f_avg(ch, po, t, 1) for ch in chs),
                statistics.mean(f_sure(ch, po, t, 1) for ch in chs)]
    M.append(row)
heat(TB, M, [TL[t] for t in TECHS], cols, F2, "Blues", vmax=25, title="", fs=9)
TB.tick_params(axis="x", labelsize=8.5)
for k, (po, gname, chs) in enumerate(GROUPS):
    TB.text(1 + 3 * k, -1.55, {("stand", "All 25"): "Standing, all 25", ("crouch", "All 25"): "Crouching, all 25",
                               ("crouch", "Normal crouch (22)"): "Crouch, normal (22)", ("crouch", "Bugged crouch (3)"): "Crouch, bugged (3)"}[(po, gname)],
            ha="center", fontsize=9.5, weight="medium", color="#333")
for x in (2.5, 5.5, 8.5): TB.axvline(x, color="white", lw=4)
TB.set_title("At ±1 frame, average character", loc="left", pad=62, fontsize=13)
foot(fig, H, "Perfect = the best single press frame. ±1 avg = the best centre frame when your press lands evenly on the frame before, that frame "
     "and the frame after (the average of the three). ±1 sure = lasers caught whichever of those three frames you hit. Each measure picks its own "
     "best centre frame. " + BUGNOTE + "\n" + JNOTE)
save(fig, "jump12_forgiveness")

fig, axs, H = stack_fig("How forgiving each technique is, every character",
                        [(1.15, 0.25 * 25, 0.25, 0.72), (1.35, 0.25 * 25, 0.25, 0.72)], foot_in=1.1)
for ax, po in zip(axs, POSTS):
    vmax = max(f_avg(ch, po, t, 0) for ch in CH for t in TECHS)
    ax.imshow(np.zeros((25, 12)), cmap="Greys", vmin=0, vmax=1, aspect="auto")
    for gi, t in enumerate(TECHS):
        cm = seq_cmap(COL[t])
        for i, ch in enumerate(CH):
            vals = [f_avg(ch, po, t, 0), f_avg(ch, po, t, 1), f_sure(ch, po, t, 1)]
            for k, v in enumerate(vals):
                j = gi * 3 + k; lvl = v / vmax * 0.85
                ax.add_patch(Rectangle((j - 0.5, i - 0.5), 1, 1, color=cm(lvl), lw=0))
                ax.text(j, i, f"{v:.1f}" if k == 1 else f"{v:.0f}", ha="center", va="center", fontsize=8, color="white" if lvl > 0.75 else "#222")
        ax.text(gi * 3 + 1, -2.3, TL[t], ha="center", va="center", fontsize=11, weight="medium", color=COL[t] if t != "adt49" else "#00785A")
    for x in (2.5, 5.5, 8.5): ax.axvline(x, color="white", lw=3)
    ax.set_xticks(range(12), ["Perf.", "±1\navg", "±1\nsure"] * 4, fontsize=7.5)
    ax.set_yticks(range(25), CH, fontsize=8.5); ax.tick_params(length=0); ax.xaxis.tick_top()
    for sp in ax.spines.values(): sp.set_visible(False)
    ax.text(-0.5, -3.6, PL[po], ha="left", va="center", fontsize=14, weight="medium")
foot(fig, H, "Perf. = most lasers (of 49) one press frame catches. ±1 avg = average over that best centre frame and the frames either side. "
     "±1 sure = lasers caught on all three frames.\n" + JNOTE)
save(fig, "jump13_forgiveness_characters")

# ---------- 14-16. blind spots: timings no press frame catches
LROW = {}
for r in csv.DictReader(open(A + "falco_sh_laser_heights.csv")):
    LROW[r["laser_id"]] = (float(r["height_above_floor"]), int(r["b_press_airborne_frame"]),
                           None if r["fastfall_airborne_frame"] == "none" else int(r["fastfall_airborne_frame"]))
LROW["35b"] = (LROW["35"][0], 13, None); LROW["47b"] = (LROW["47"][0], 14, 25)
TIM = sorted(LROW, key=lambda l: (-LROW[l][0], l.endswith("b")))
OK = {(c["ch"], c["po"], c["t"], c["laser"]): bool(c["fw"]) for c in cells}
def blind(ch, po, t): return sum(not OK[(ch, po, t, l)] for l in TIM)
def blind_all(ch, po): return sum(not any(OK[(ch, po, t, l)] for t in TECHS) for l in TIM)
fig, (d1, d2), H = stack_fig("Laser timings that can't be powershielded at all",
                             [(1.25, 0.4 * 5, 0.24, 0.74), (1.6, 0.3 * 25, 0.27, 0.71)], foot_in=1.1)
M = [[statistics.mean(blind(ch, po, t) for ch in chs) for po, _, chs in GROUPS] for t in TECHS] + \
    [[statistics.mean(blind_all(ch, po) for ch in chs) for po, _, chs in GROUPS]]
heat(d1, M, [TL[t] for t in TECHS] + ["None of the 4"], GCOL, F2, "Purples", vmax=30,
     title="Timings (of 49) with no working press frame, average character")
d1.text(0, -2.2, "Standing", ha="center", fontsize=12, weight="medium", color="#333")
d1.text(2, -2.2, "Crouching", ha="center", fontsize=12, weight="medium", color="#333")
d1.set_title(d1.get_title(loc="left"), loc="left", pad=70, fontsize=13, x=-0.28); d1.axvline(0.5, color="white", lw=4); d1.axhline(3.5, color="white", lw=4)
M = [[blind(ch, po, t) for po in POSTS for t in TECHS + ["all"] if t != "all"] for ch in CH]
M = [[(blind(ch, po, t) if t != "all" else blind_all(ch, po)) for po in POSTS for t in TECHS + ["all"]] for ch in CH]
heat(d2, M, CH, ["DPS", "ZPS", "ADT\n49", "ADT\n94", "None\nof 4"] * 2, lambda v: f"{v:.0f}", "Purples", vmax=40, fs=9.5,
     title="Each character")
d2.tick_params(axis="x", labelsize=9)
d2.text(2, -2.0, "Standing", ha="center", fontsize=12, weight="medium", color="#333")
d2.text(7, -2.0, "Crouching", ha="center", fontsize=12, weight="medium", color="#333")
d2.set_title("Each character", loc="left", pad=52, fontsize=13); d2.axvline(4.5, color="white", lw=4)
for x in (3.5, 8.5): d2.axvline(x, color="white", lw=1.5)
foot(fig, H, "A timing counts here when no press frame in the test powershielded it with that technique. None of 4 = no technique works. "
     "The grids for standing and crouching show which timings these are.\n" + JNOTE)
save(fig, "jump14_blind_spots")

for po, num in (("stand", 15), ("crouch", 16)):
    rh, cw = 0.19, 0.215
    fig, (ax,), H = stack_fig(f"{PL[po]}: which laser timings each technique\ncan powershield at all", [(2.35, rh * 49, 0.2, cw * 25 / 7.2)], foot_in=1.0)
    ax.set_xlim(-0.5, 24.5); ax.set_ylim(48.5, -0.5)
    for i, l in enumerate(TIM):
        for j, ch in enumerate(CH):
            ok = [OK[(ch, po, t, l)] for t in TECHS]
            if not any(ok):
                ax.add_patch(Rectangle((j - 0.5, i - 0.5), 1, 1, color="#3a3a3a", lw=0)); continue
            for q, t in enumerate(TECHS):
                x0 = j - 0.46 + (q % 2) * 0.47; y0 = i - 0.45 + (q // 2) * 0.46
                ax.add_patch(Rectangle((x0, y0), 0.45, 0.44, color=COL[t] if ok[q] else "#ececec", lw=0))
    h_, b_, ff_ = zip(*[LROW[l] for l in TIM])
    ax.set_yticks(range(49), [f"{LROW[l][0]:.2f}   B{LROW[l][1]}" + (f"+FF{LROW[l][2]}" if LROW[l][2] else "") for l in TIM], fontsize=7.5)
    ax.set_xticks(range(25), CH, rotation=90, fontsize=8); ax.xaxis.tick_top(); ax.tick_params(length=0)
    for sp in ax.spines.values(): sp.set_visible(False)
    edges = [0, 6, 14, 29, 36, 49]           # very high 6, high 8, mid 15, low 7, very low 13 (sorted by height)
    for e in edges[1:-1]: ax.axhline(e - 0.5, color="#222", lw=1.2)
    for (a_, z_), name in zip(zip(edges, edges[1:]), ["Very high", "High", "Mid", "Low", "Very low"]):
        ax.text(24.9, (a_ + z_ - 1) / 2, name, rotation=270, va="center", ha="left", fontsize=9, color="#333")
    # key: one example cell, enlarged
    top_in = 0.2 + 0.32 * 2 + 0.1 + 0.17 * (SUB.count(chr(10)) + 1) + 0.12
    kx = fig.add_axes([0.04, 1 - (top_in + 0.8) / H, 0.92, 0.8 / H]); kx.axis("off"); kx.set_xlim(0, 30); kx.set_ylim(0, 2.4)
    for q, t in enumerate(TECHS):
        x0 = 3.2 + (q % 2) * 0.75; y0 = 1.25 - (q // 2) * 0.75
        kx.add_patch(Rectangle((x0, y0), 0.7, 0.7, color=COL[t], lw=0))
        kx.text(x0 - 0.25 if q % 2 == 0 else x0 + 0.95, y0 + 0.35, TL[t], va="center", ha="right" if q % 2 == 0 else "left", fontsize=9.5)
    kx.text(8.6, 1.6, "Each cell holds one small square per technique, placed as shown.\nFilled in the technique's colour: some press frame powershields\nthat timing. Pale grey: no press frame does.", va="center", fontsize=9)
    kx.add_patch(Rectangle((8.6, 0.1), 0.7, 0.7, color="#3a3a3a", lw=0))
    kx.text(9.6, 0.45, "Dark cell: no technique can powershield that timing.", va="center", fontsize=9)
    foot(fig, H, "Rows: the 49 timings, highest first, labelled with laser height and inputs (B = airborne frame of the B press, FF = fast fall). "
         "7.99 B13 and 4.49 B14+FF25 repeat lasers 35 and 47.\n" + JNOTE)
    save(fig, f"jump{num}_blind_spots_{'standing' if po == 'stand' else 'crouching'}")

# ---------- 17-20. lasers fired in a group of B frames that one press frame catches
FGROUPS = {
    "five": [("Earliest", [1, 2, 3]), ("Early", [4, 5, 6]), ("Middle", [7, 8, 9]), ("Late", [10, 11, 12]), ("Latest", [13, 14])],
    "halves": [("First half", list(range(1, 8))), ("Second half", list(range(8, 15)))],
}
def grp_counter(ch, po, t, bs):
    cnt = collections.Counter()
    for b in bs: cnt.update(F[(ch, po, t)][b])
    return cnt
def gmax(ch, po, t, bs): return max(grp_counter(ch, po, t, bs).values(), default=0)
def brange(bs): return f"B{bs[0]}–B{bs[-1]}" if len(bs) > 2 else ", ".join(f"B{b}" for b in bs)
for key, num, word in (("five", 17, "five groups of B frames"), ("halves", 19, "two halves of the B frames")):
    G_ = FGROUPS[key]; D = [sum(NB[b] for b in bs) for _, bs in G_]
    wide = 0.76 if key == "five" else 0.52
    fig, axs, H = stack_fig(f"Most lasers from each group of B frames\none press frame catches ({'5 groups' if key == 'five' else 'halves'})",
                            [(0.95 if k == 0 else 1.35, 0.4 * 4, 0.2, wide) for k in range(len(GROUPS))], foot_in=1.55)
    for ax, (po, gname, chs) in zip(axs, GROUPS):
        M = [[statistics.mean(gmax(ch, po, t, bs) for ch in chs) for _, bs in G_] for t in TECHS]
        ratio_heat(ax, M, D, [TL[t] for t in TECHS], [f"{n}\n{brange(bs)} ({d})" for (n, bs), d in zip(G_, D)], GTITLE[(po, gname)],
                   fs=10 if key == "five" else 11)
        ax.tick_params(axis="x", labelsize=9.5)
    foot(fig, H, "Lasers grouped by the airborne frame Falco presses B (B1 is the gravity laser); in brackets, how many laser timings each "
         "group has. Each character's best press frame for that group alone, averaged over the characters. " + BUGNOTE + "\n" + DNOTE + "\n" + JNOTE)
    save(fig, f"jump{num}_fire_{key}")

    # every character
    ng = len(G_); nc = 4 * ng
    fig, axs, H = stack_fig(f"Most lasers from each group of B frames one press\nframe catches, every character ({'5 groups' if key == 'five' else 'halves'})",
                            [(1.2, 0.25 * 25, 0.25, 0.72), (1.4, 0.25 * 25, 0.25, 0.72)], foot_in=1.25)
    for ax, po in zip(axs, POSTS):
        ax.imshow(np.zeros((25, nc)), cmap="Greys", vmin=0, vmax=1, aspect="auto")
        for gi, t in enumerate(TECHS):
            cm = seq_cmap(COL[t])
            for i, ch in enumerate(CH):
                for k, ((_, bs), d) in enumerate(zip(G_, D)):
                    v = gmax(ch, po, t, bs); j = gi * ng + k; lvl = v / d * 0.85
                    ax.add_patch(Rectangle((j - 0.5, i - 0.5), 1, 1, color=cm(lvl), lw=0))
                    ax.text(j, i, f"{v:.0f}", ha="center", va="center", fontsize=8 if key == "five" else 9, color="white" if lvl > 0.75 else "#222")
            ax.text(gi * ng + (ng - 1) / 2, -2.4, TL[t], ha="center", va="center", fontsize=11, weight="medium", color=COL[t] if t != "adt49" else "#00785A")
        for x in range(ng, nc, ng): ax.axvline(x - 0.5, color="white", lw=3)
        short = {"Earliest": "Earl-\niest", "Early": "Early", "Middle": "Mid", "Late": "Late", "Latest": "Lat-\nest",
                 "First half": "1st half", "Second half": "2nd half"}
        ax.set_xticks(range(nc), [f"{short[n]}\n{d}" for _ in TECHS for (n, _), d in zip(G_, D)], fontsize=7 if key == "five" else 8)
        ax.set_yticks(range(25), CH, fontsize=8.5); ax.tick_params(length=0); ax.xaxis.tick_top()
        for sp in ax.spines.values(): sp.set_visible(False)
        ax.text(-0.5, -4.0, PL[po], ha="left", va="center", fontsize=14, weight="medium")
    labels = "; ".join(f"{n} = {brange(bs)} ({d} timings)" for (n, bs), d in zip(G_, D))
    foot(fig, H, f"Groups: {labels}. Each number is the most lasers from that group one press frame catches for that character.\n" + JNOTE)
    save(fig, f"jump{num + 1}_fire_{key}_characters")

# ---------- 21-25. planning: timings to learn, stand or crouch, best plan
from jcover import frame_masks, best_cover, min_cover
FM, _ = frame_masks(cells)
COV, NEED = {}, {}
for _ch in CH:
    for _po in POSTS:
        for _t in TECHS:
            _k = (_ch, _po, _t); COV[_k], _reach = best_cover(FM[_k], 6)
            _full = 0
            for _m in FM[_k].values(): _full |= _m
            NEED[_k] = (min_cover(FM[_k], _full), _reach)
PASS = collections.Counter()
for _f in RESULTS:
    for _r in csv.DictReader(open(_f, encoding="utf-8")):
        if _r["posture"] in POSTS and _r["technique"] == "digital" and _r["baseline_no_shield"] == "passed":
            PASS[(_r["character"], _r["posture"])] += 1 + (_r["laser_id"] in DUPES)
KS = list(range(1, 7))

# 21. timings to learn: summary
fig, axs, H = stack_fig("How many press timings would you need to learn?",
                        [(0.5, 1.7, 0.11, 0.86), (0.75, 1.7, 0.11, 0.86), (0.75, 1.7, 0.11, 0.86), (0.75, 1.7, 0.11, 0.86),
                         (1.8, 1.6, 0.13, 0.85)], foot_in=1.55)
for ax, (po, gname, chs) in zip(axs[:4], GROUPS):
    for t in TECHS:
        ys = [statistics.mean(COV[(ch, po, t)][k] for ch in chs) for k in KS]
        reach = statistics.mean(NEED[(ch, po, t)][1] for ch in chs)
        ax.plot(KS, ys, color=COL[t], lw=2, marker="o", ms=5, mec="white", mew=1, label=f"{TL[t]}  (can reach {reach:.1f})")
    ax.set_xticks(KS, [f"{k}" for k in KS]); ax.set_xlim(0.85, 6.15); ax.set_ylim(0, 64); ax.set_yticks([0, 10, 20, 30, 40, 49])
    ax.grid(axis="y", color="#e6e6e6", lw=0.8); ax.set_axisbelow(True)
    ax.set_ylabel("Lasers caught (of 49)", fontsize=10); ax.tick_params(labelsize=10)
    ax.set_title(GTITLE[(po, gname)], loc="left", fontsize=13)
    ax.legend(fontsize=8.5, frameon=False, loc="upper left", ncol=2, handlelength=1.4, columnspacing=1.0)
axs[3].set_xlabel("Number of different press frames you use (the best set for each character)", fontsize=10.5)
M = []; cols = []
for po, gname, chs in GROUPS: cols += ["With\n2", "With\n3", "Frames\nfor all"]
for t in TECHS:
    row = []
    for po, gname, chs in GROUPS:
        row += [statistics.mean(COV[(ch, po, t)][2] for ch in chs), statistics.mean(COV[(ch, po, t)][3] for ch in chs),
                statistics.mean(NEED[(ch, po, t)][0] for ch in chs)]
    M.append(row)
TB = axs[4]
TB.imshow(np.zeros((4, 12)), cmap="Greys", vmin=0, vmax=1, aspect="auto")
for i in range(4):
    for j in range(12):
        v = M[i][j]; frames = j % 3 == 2
        lvl = (v / 14 if frames else v / 40) * 0.8
        TB.add_patch(Rectangle((j - 0.5, i - 0.5), 1, 1, color=(plt.get_cmap("Purples") if frames else plt.get_cmap("Blues"))(lvl), lw=0))
        TB.text(j, i, f"{v:.1f}", ha="center", va="center", fontsize=9, color="white" if lvl > 0.62 else "#222")
TB.set_xticks(range(12), cols, fontsize=8.5); TB.set_yticks(range(4), [TL[t] for t in TECHS]); TB.tick_params(length=0); TB.xaxis.tick_top()
for sp in TB.spines.values(): sp.set_visible(False)
for k, (po, gname, chs) in enumerate(GROUPS):
    TB.text(1 + 3 * k, -1.75, {("stand", "All 25"): "Standing, all 25", ("crouch", "All 25"): "Crouching, all 25",
                               ("crouch", "Normal crouch (22)"): "Crouch, normal (22)", ("crouch", "Bugged crouch (3)"): "Crouch, bugged (3)"}[(po, gname)],
            ha="center", fontsize=9.5, weight="medium", color="#333")
for x in (2.5, 5.5, 8.5): TB.axvline(x, color="white", lw=4)
TB.set_title("Average character", loc="left", pad=62, fontsize=13)
foot(fig, H, "Each point: the most laser timings a character catches using that many different press frames (counted from the jump), with the "
     "best set of frames found by exact search, averaged over the characters. Using several frames assumes you can tell which one a laser "
     "needs. With 2 / With 3: lasers caught with the best 2 or 3 press frames. Frames for all: fewest press frames that together catch "
     "every timing that technique can reach for that character (can reach = how many timings that is). " + BUGNOTE + "\n" + JNOTE)
save(fig, "jump21_timings_to_learn")

# 22. timings to learn: every character
fig, axs, H = stack_fig("How many press timings would you need to learn,\nevery character",
                        [(1.0, 0.25 * 25, 0.25, 0.72), (1.3, 0.27 * 25, 0.25, 0.72)], foot_in=1.25)
for ax, panel in zip(axs, ("two", "all")):
    ax.imshow(np.zeros((25, 8)), cmap="Greys", vmin=0, vmax=1, aspect="auto")
    for i, ch in enumerate(CH):
        for j, (po, t) in enumerate([(po, t) for po in POSTS for t in TECHS]):
            cm = seq_cmap(COL[t])
            if panel == "two":
                v = COV[(ch, po, t)][2]; lvl = v / 30 * 0.85; txt = f"{v:.0f}"
            else:
                n_, r_ = NEED[(ch, po, t)]; lvl = min(n_ / 16, 1) * 0.85; txt = f"{n_}\n({r_})" if r_ else "—"
            ax.add_patch(Rectangle((j - 0.5, i - 0.5), 1, 1, color=cm(lvl), lw=0))
            ax.text(j, i, txt, ha="center", va="center", fontsize=8 if panel == "two" else 7, linespacing=0.95,
                    color="white" if lvl > (0.72 if t == "zps" else 0.6) else "#222")
    ax.axvline(3.5, color="white", lw=4)
    ax.set_xticks(range(8), [TL[t].replace(" ", "\n") for _ in POSTS for t in TECHS], fontsize=8.5)
    ax.set_yticks(range(25), CH, fontsize=8.5); ax.tick_params(length=0); ax.xaxis.tick_top()
    for sp in ax.spines.values(): sp.set_visible(False)
    ax.text(1.5, -2.0, "Standing", ha="center", fontsize=11, weight="medium", color="#333")
    ax.text(5.5, -2.0, "Crouching", ha="center", fontsize=11, weight="medium", color="#333")
    ax.text(-0.29, 1.0 + 3.3 / 25 * 25 / (25 if panel == "two" else 25) * 0 + (0.105 if panel == "two" else 0.098),
            "Lasers caught (of 49) with the best 2 press frames" if panel == "two" else
            "Fewest press frames to catch every timing it can reach (and how many that is)", ha="left", va="center",
            fontsize=12.5, weight="medium", transform=ax.transAxes)
foot(fig, H, "Best sets of press frames found by exact search. — = the technique can't reach any timing for that character.\n" + JNOTE)
save(fig, "jump22_timings_to_learn_characters")

# 23. stand or crouch
fig, (e1, e2), H = stack_fig("Stand or crouch? Best press frame, crouching vs standing",
                             [(0.95, 0.4 * 4, 0.2, 0.6), (1.2, 0.36 * 25, 0.25, 0.72)], foot_in=1.25)
M = []
for t in TECHS:
    d = [bestc(ch, "crouch", t) - bestc(ch, "stand", t) for ch in CH]
    M.append([sum(x > 0 for x in d), sum(x == 0 for x in d), sum(x < 0 for x in d), statistics.mean(d)])
e1.imshow(np.zeros((4, 4)), cmap="Greys", vmin=0, vmax=1, aspect="auto")
for i, row in enumerate(M):
    for j, v in enumerate(row):
        e1.text(j, i, f"{v:+.1f}" if j == 3 else f"{v:.0f}", ha="center", va="center", fontsize=11)
e1.set_xticks(range(4), ["Crouching\ncatches more", "Same", "Standing\ncatches more", "Avg diff\n(lasers)"], fontsize=9.5)
e1.set_yticks(range(4), [TL[t] for t in TECHS]); e1.tick_params(length=0); e1.xaxis.tick_top()
for sp in e1.spines.values(): sp.set_visible(False)
for y in range(1, 4): e1.axhline(y - 0.5, color="#e2e2e2", lw=0.8)
e1.set_title("Characters (of 25) by which posture's best press frame catches more", loc="left", pad=40, fontsize=13, x=-0.27)
D = np.array([[bestc(ch, "crouch", t) - bestc(ch, "stand", t) for t in TECHS] for ch in CH])
m = np.abs(D).max()
e2.imshow(np.zeros((25, 6)), cmap="Greys", vmin=0, vmax=1, aspect="auto")
cmD = plt.get_cmap("PuOr")   # high (crouching catches more) = purple, low (standing catches more) = orange
for i, ch in enumerate(CH):
    for j, t in enumerate(TECHS):
        v = D[i, j]; lvl = 0.5 + 0.42 * v / m
        e2.add_patch(Rectangle((j - 0.5, i - 0.5), 1, 1, color=cmD(lvl), lw=0))
        e2.text(j, i, f"{bestc(ch, 'stand', t):.0f} → {bestc(ch, 'crouch', t):.0f}  ({v:+.0f})", ha="center", va="center", fontsize=8.5,
                color="white" if abs(lvl - 0.5) > 0.33 else "#222")
    for j, po in ((4, "stand"), (5, "crouch")):
        v = PASS[(ch, po)]
        e2.add_patch(Rectangle((j - 0.5, i - 0.5), 1, 1, color=plt.get_cmap("Greys")(v / 49 * 0.6), lw=0))
        e2.text(j, i, f"{v}", ha="center", va="center", fontsize=8.5, color="white" if v / 49 * 0.6 > 0.45 else "#222")
e2.axvline(3.5, color="white", lw=4)
e2.set_xticks(range(6), [TL[t] for t in TECHS] + ["Pass over\nstanding", "Pass over\ncrouching"], fontsize=9)
e2.set_yticks(range(25), CH, fontsize=9); e2.tick_params(length=0); e2.xaxis.tick_top()
for sp in e2.spines.values(): sp.set_visible(False)
e2.set_title("Each character: standing best → crouching best (difference)", loc="left", pad=34, fontsize=13)
foot(fig, H, "Purple: crouching's best press frame catches more of the 49 timings; orange: standing's does. Pass over: timings that miss the character "
     "completely when they don't shield (crouching low-profiles many lasers, which matters as much as powershielding them).\n" + JNOTE)
save(fig, "jump23_stand_or_crouch")

# 24. stand or crouch by height type
fig, axs, H = stack_fig("Stand or crouch, by height type", [(1.0, 0.25 * 26, 0.25, 0.72)], foot_in=1.1)
ax = axs[0]
rows_ = ["Average"] + CH
ax.imshow(np.zeros((26, 20)), cmap="Greys", vmin=0, vmax=1, aspect="auto")
vals = {}
for gi, t in enumerate(TECHS):
    for hi, ht in enumerate(HT):
        for i, ch in enumerate(CH):
            vals[(i + 1, gi * 5 + hi)] = tmax(ch, "crouch", t, ht) - tmax(ch, "stand", t, ht)
        vals[(0, gi * 5 + hi)] = statistics.mean(vals[(i + 1, gi * 5 + hi)] for i in range(25))
mm = max(abs(v) for v in vals.values())
for (i, j), v in vals.items():
    lvl = 0.5 + 0.42 * v / mm
    ax.add_patch(Rectangle((j - 0.5, i - 0.5), 1, 1, color=cmD(lvl), lw=0))
    ax.text(j, i, ((f"{v:+.1f}" if abs(v) >= 0.05 else "0.0") if i == 0 else (f"{v:+.0f}" if v else "0")), ha="center", va="center", fontsize=7.5 if i else 6.8,
            color="white" if abs(lvl - 0.5) > 0.33 else "#222", weight="medium" if i == 0 else "normal")
for gi, t in enumerate(TECHS):
    ax.text(gi * 5 + 2, -2.4, TL[t], ha="center", va="center", fontsize=11, weight="medium", color=COL[t] if t != "adt49" else "#00785A")
for x in (4.5, 9.5, 14.5): ax.axvline(x, color="white", lw=3)
ax.axhline(0.5, color="white", lw=3)
ax.set_xticks(range(20), [f"{ {'Very low': 'VL', 'Very high': 'VH'}.get(h, h)}\n{NT[h]}" for _ in TECHS for h in HT], fontsize=7)
ax.set_yticks(range(26), rows_, fontsize=8.5); ax.tick_params(length=0); ax.xaxis.tick_top()
for sp in ax.spines.values(): sp.set_visible(False)
foot(fig, H, "Each number: most timings of that height type one press frame catches crouching, minus standing (each posture's best frame for that type). "
     "Purple: crouching catches more; orange: standing does. Columns: height type and how many timings it has (VL = very low, VH = very high).\n" + JNOTE)
save(fig, "jump24_stand_or_crouch_height_types")

# 25. best plan per character
plans = []
for ch in CH:
    opts = sorted(((bestc(ch, po, t), po, t) for po in POSTS for t in TECHS), key=lambda x: (-x[0], x[1] != "crouch"))
    dps = max((bestc(ch, po, "digital"), po) for po in POSTS)
    plans.append((ch, opts[0], opts[1], dps))
plans.sort(key=lambda p: -p[1][0])
fig, (pa,), H = stack_fig("Each character's best plan against short-hop lasers", [(0.75, 0.32 * 25, 0.25, 0.36)], foot_in=1.25)
for i, (ch, (v, po, t), second, (dv, dpo)) in enumerate(plans):
    pa.barh(i, v, color=COL[t], alpha=1 if po == "crouch" else 0.5, height=0.66)
    pa.plot([dv, dv], [i - 0.36, i + 0.36], color="#222", lw=2)
    pa.text(v + 0.4, i, f"{v:.0f}", va="center", fontsize=9.5, weight="medium")
    tr = pa.get_yaxis_transform()
    pa.text(1.40, i, f"{dv:.0f}, {PL[dpo].lower()}", va="center", ha="right", fontsize=9, color="#444", transform=tr)
    pa.text(1.62, i, f"+{v - dv:.0f}", va="center", ha="right", fontsize=9, weight="medium", transform=tr)
    pa.text(1.90, i, f"{PASS[(ch, po)]}", va="center", ha="right", fontsize=9, color="#444", transform=tr)
tr = pa.get_yaxis_transform()
for x_, lab in ((1.40, "Best DPS plan"), (1.62, "ZPS\ngain"), (1.90, "Pass\nover")):
    pa.text(x_, -0.9, lab, ha="right", va="bottom", fontsize=9, color="#333", weight="medium", transform=tr)
pa.set_yticks(range(25), [p[0] for p in plans], fontsize=9); pa.set_ylim(24.6, -0.6); pa.set_xlim(0, 30)
pa.set_xticks([0, 10, 20, 30]); pa.tick_params(axis="y", length=0); pa.grid(axis="x", color="#eee"); pa.set_axisbelow(True)
pa.set_xlabel("Lasers caught (of 49)\nby the best press frame", fontsize=10)
from matplotlib.patches import Patch
pa.legend(handles=[Patch(color=COL["zps"], label="ZPS, crouching"), Patch(color=COL["zps"], alpha=0.5, label="ZPS, standing"),
                   Line2D([], [], color="#222", lw=2, label="best DPS plan")], fontsize=8.5, frameon=False, loc="lower right",
          handlelength=1.4)
foot(fig, H, "Best plan = the posture and technique whose best press frame (counted from the jump) catches the most of the 49 timings; ties go to "
     "crouching. Best DPS plan = DPS in whichever posture catches more. Pass over = timings that miss the character entirely in the best "
     "plan's posture without shielding. Standing and crouching only.\n" + JNOTE)
save(fig, "jump25_best_plan")
print("done", METRIC)
