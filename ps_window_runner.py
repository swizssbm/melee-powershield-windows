"""
ps_window_runner.py - measure powershield windows against every Falco short-hop laser,
inside the real game.

Runs in Felk's Dolphin build with Python scripting (https://github.com/Felk/dolphin),
with an NTSC 1.02 Melee ISO. Falco is player 1, the character being tested is player 2,
both on human ports (Dolphin: Controllers -> Port 1 and Port 2 = Standard Controller).

How to run: View -> Scripting -> Add New Script -> pick this file
            (or start Dolphin with:  Dolphin.exe --script ps_window_runner.py)
Set MODE below first. Progress and errors go to Dolphin's log (View -> Show Log, with the
"Scripting" log type enabled) and to runner_log.txt in the work folder.

MODES (run them in this order)
  "capture"   - Start a VS match on Final Destination: P1 Falco, P2 the character to test
                (no items). The script saves a savestate during the countdown and measures
                when GO happens, then tells you to quit and set up the next character.
                Repeat for every character you want. Files go to <work>/states/.
  "calibrate" - Checks memory reads, input timing, savestate behaviour, the analog trigger
                values for the 49 / 94 lightshields, and that Falco's lasers come out at the
                predicted heights. Writes <work>/calib.json. Read the log: it must say PASS.
  "dashback"  - Sets up the dash back for every captured character: walks them to
                DASHBACK_WALK_TO_X, measures their turnaround, times the dash so the laser is
                DASHBACK_DISTANCE away on dash frame 1, and checks that an ADT 49 lightshield
                on dash frame 1 touches no laser. Writes <work>/dashback.json.
  "run"       - The full sweep. Results go to <work>/results/ (resumable: stop any time and
                start "run" again to continue where it left off).

Window frames are numbered by "laser frame": laser frame 1 is the first frame Falco's laser
exists. For each attempt the frame is the frame the shield input starts on (for ADT that is
the one-frame lightshield; the digital press is the next frame).
"""

# =============================== SETTINGS ===================================
MODE = "capture"              # "capture" | "calibrate" | "dashback" | "run"
WORK_DIR = None               # None = the folder this script is in
CHARACTERS = "all"            # "all" (every captured savestate) or e.g. ["Fox", "Marth"]
POSTURES = ["stand", "crouch", "dash_forward", "dash_back"]
TECHNIQUES = ["digital", "zps", "adt49", "adt94"]
LASER_IDS = "all"             # "all" or a list of ids from the LASERS table below
CALIBRATE_CHARACTER = "Marth"  # capture that calibrate uses (falls back to the first captured one)
DASHBACK_DISTANCE = 25.0      # dash back: on dash frame 1 the laser is at least this far from the
                              # defender (horizontally). Raised in steps of 5 (one frame of laser
                              # travel) if an ADT 49 lightshield on dash frame 1 touches any laser.
DASHBACK_WALK_TO_X = 0.0      # dash back: the defender first walks here (None = stay at the spawn)
DASHBACK_CHECK_LASERS = "all" # lasers used for the dash frame 1 lightshield check
WALK_STICK = 0.75             # stick tilt used to walk (under the 0.8 dash threshold)
WALK_SETTLE = 40              # frames standing still after the walk, before Falco jumps
DASH_FWD_FRAME5_AT = 1        # dash-forward: dash frame 5 lands on this laser frame
DASH_FWD_MIN_DASH_FRAME = 5   # only test presses from this dash frame on (dash forward)
DASH_BACK_MIN_DASH_FRAME = 1  # dash back: test presses from this dash frame on (1 = first Dash frame)
SCAN_BEFORE, SCAN_AFTER = 12, 6    # press frames tested around the laser's arrival
STOP_AFTER_MISSES = 5         # smarter scan: stop going earlier after this many presses in a row
                              # without a reflect, beyond the earliest reflect found...
MIN_SCAN_BELOW = 8            # ...but always test at least this far below the laser's arrival
SMART_SCAN = True             # False = test every press frame in the full range (slower)
EXTEND_STEP, EXTEND_MAX = 3, 12    # widen the scan when a window touches its edge
ADT_VALUES = {"adt49": 49, "adt94": 94}
LEAD_IN = 40                  # frames after GO before Falco jumps (room for early dash-backs)
# ============================================================================

import csv
import json
import os
import time
import traceback
import zlib

from dolphin import controller, event, gui, memory, registers, savestate

# ----------------------------------------------------------------------------
# Falco short-hop lasers on flat ground (from replay-verified physics, see README):
# (id, height above floor, B press airborne frame, fast-fall airborne frame or None)
LASERS = [
    (1, 20.7527, 2, None), (2, 20.4427, 3, None), (3, 19.9627, 4, None),
    (4, 19.3127, 5, None), (5, 18.8527, 1, None), (6, 18.4927, 6, None),
    (7, 17.5027, 7, None), (8, 17.2527, 3, 14), (9, 16.9427, 4, 15),
    (10, 16.4627, 5, 16), (11, 16.3427, 8, None), (12, 15.8127, 6, 17),
    (13, 15.0127, 9, None), (14, 14.9927, 7, 18), (15, 14.0027, 8, 19),
    (16, 13.7527, 4, 14), (17, 13.5127, 10, None), (18, 13.4427, 5, 15),
    (19, 12.9627, 6, 16), (20, 12.8427, 9, 20), (21, 12.3127, 7, 17),
    (22, 11.8427, 11, None), (23, 11.5127, 10, 21), (24, 11.4927, 8, 18),
    (25, 10.5027, 9, 19), (26, 10.2527, 5, 14), (27, 10.0127, 11, 22),
    (28, 10.0027, 12, None), (29, 9.9427, 6, 15), (30, 9.4627, 7, 16),
    (31, 9.3427, 10, 20), (32, 8.8127, 8, 17), (33, 8.3427, 12, 23),
    (34, 8.0127, 11, 21), (35, 7.9927, 9, 18), (36, 7.0027, 10, 19),
    (37, 6.7527, 6, 14), (38, 6.5127, 12, 22), (39, 6.5027, 13, 24),
    (40, 6.4427, 7, 15), (41, 5.9627, 8, 16), (42, 5.8427, 11, 20),
    (43, 5.8127, 14, None), (44, 5.3127, 9, 17), (45, 4.8427, 13, 23),
    (46, 4.5127, 12, 21), (47, 4.4927, 10, 18),
]
LASER_BY_ID = {l[0]: l for l in LASERS}
LASER_SPAWN_DELAY = 12        # frames from the B press to laser frame 1 (first frame it's in the item list)
LASER_OFFSET_Y = 9.3127       # laser spawns this far above Falco's position

CHAR_NAMES = {
    0: "Mario", 1: "Fox", 2: "Captain Falcon", 3: "Donkey Kong", 4: "Kirby", 5: "Bowser",
    6: "Link", 7: "Sheik", 8: "Ness", 9: "Peach", 10: "Ice Climbers", 11: "Nana",
    12: "Pikachu", 13: "Samus", 14: "Yoshi", 15: "Jigglypuff", 16: "Mewtwo", 17: "Luigi",
    18: "Marth", 19: "Zelda", 20: "Young Link", 21: "Dr. Mario", 22: "Falco", 23: "Pichu",
    24: "Mr. Game & Watch", 25: "Ganondorf", 26: "Roy",
}
FALCO = 22
FALCO_LASER_ITEM = 0x37

# Action states
WAIT, KNEE_BEND, DASH, RUN, SQUAT, SQUAT_WAIT = 14, 24, 20, 21, 39, 40
GUARD_ON, GUARD, GUARD_SET_OFF, GUARD_REFLECT = 178, 179, 181, 182
DAMAGE_STATES = set(range(75, 92))
YOSHI = 14                     # Yoshi's egg shield has its own action states


def shield_states(char_id, kind):
    """Shield action states for a character: kind is 'on', 'hold', 'stun' or 'reflect'."""
    common = {"on": {GUARD_ON}, "hold": {GUARD}, "stun": {GUARD_SET_OFF}, "reflect": {GUARD_REFLECT}}
    yoshi = {"on": {GUARD_ON, 345}, "hold": {GUARD, 342}, "stun": {GUARD_SET_OFF, 344},
             "reflect": {GUARD_REFLECT}}
    return (yoshi if char_id == YOSHI else common)[kind]
STATE_NAMES = {14: "Wait", 15: "WalkSlow", 16: "WalkMiddle", 17: "WalkFast", 18: "Turn",
               19: "TurnRun", 20: "Dash", 21: "Run", 22: "RunDirect", 23: "RunBrake",
               29: "Fall", 39: "Squat", 40: "SquatWait", 178: "GuardOn", 179: "Guard"}


# Melee NTSC 1.02 memory (same fields Slippi's recorder reads)
STATIC_BLOCK, BLOCK_LEN = 0x80453080, 0xE90
OFS_GOBJ, OFS_GOBJ2, OFS_DATA = 0xB0, 0xB4, 0x2C
F_CHAR, F_ACTION, F_FACING, F_X, F_Y = 0x04, 0x10, 0x2C, 0xB0, 0xB4
F_ANIM, F_AIR, F_TRIGGER, F_PERCENT, F_SHIELD = 0x894, 0xE0, 0x650, 0x1830, 0x1998
I_TYPE, I_SPAWN, I_VX, I_X, I_Y, I_OWNER = 0x10, 0x1C, 0x40, 0x4C, 0x50, 0x518
# Scene controller: byte 0 = major scene, byte 3 = minor scene (VS mode in-game = major 2, minor 2)
SCENE_CTRL, VS_MAJOR, VS_INGAME_MINOR = 0x80479D30, 0x02, 0x02

# ----------------------------------------------------------------------------
# Paths & logging
try:
    _HERE = os.path.dirname(os.path.abspath(__file__))
except NameError:
    _HERE = os.getcwd()
WORK = WORK_DIR or _HERE
STATES = os.path.join(WORK, "states")
RESULTS = os.path.join(WORK, "results")
for _d in (STATES, RESULTS):
    os.makedirs(_d, exist_ok=True)
_logf = open(os.path.join(WORK, "runner_log.txt"), "a", encoding="utf-8")


def log(msg, osd=False):
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line)
    _logf.write(line + "\n")
    _logf.flush()
    if osd:
        try:
            gui.add_osd_message(msg, 6000)
        except Exception:
            pass


def char_slug(name):
    return name.lower().replace(".", "").replace("&", "and").replace(" ", "_")


# ----------------------------------------------------------------------------
# Memory access
def valid(addr):
    return 0x80000000 <= addr < 0x81800000


def in_vs_match():
    """True only while a VS-mode match is on screen (not the CSS, stage select or results)."""
    return (memory.read_u8(SCENE_CTRL) == VS_MAJOR and
            memory.read_u8(SCENE_CTRL + 3) == VS_INGAME_MINOR)


def gobj(port, follower=False):
    a = memory.read_u32(STATIC_BLOCK + BLOCK_LEN * port + (OFS_GOBJ2 if follower else OFS_GOBJ))
    return a if valid(a) else 0


def fdata(port):
    g = gobj(port)
    if not g:
        return 0
    d = memory.read_u32(g + OFS_DATA)
    return d if valid(d) else 0


def fighter(port):
    d = fdata(port)
    if not d:
        return None
    return {
        "char": memory.read_u32(d + F_CHAR), "action": memory.read_u32(d + F_ACTION),
        "facing": memory.read_f32(d + F_FACING), "x": memory.read_f32(d + F_X),
        "y": memory.read_f32(d + F_Y), "anim": memory.read_f32(d + F_ANIM),
        "air": memory.read_u32(d + F_AIR), "trigger": memory.read_f32(d + F_TRIGGER),
        "percent": memory.read_f32(d + F_PERCENT), "shield": memory.read_f32(d + F_SHIELD),
    }


_R13 = None


def item_list_head():
    global _R13
    if _R13 is None:
        r = registers.read_gpr(13)
        _R13 = r if valid(r) else 0x804DB6A0
    lst = memory.read_u32(_R13 - 0x3E74)
    if not valid(lst):
        return 0
    g = memory.read_u32(lst + 0x24)
    return g if valid(g) else 0


def items():
    out = []
    g = item_list_head()
    n = 0
    while g and n < 64:
        d = memory.read_u32(g + OFS_DATA)
        if valid(d):
            out.append({"gobj": g, "type": memory.read_u32(d + I_TYPE) & 0xFFFF,
                        "spawn": memory.read_u32(d + I_SPAWN), "x": memory.read_f32(d + I_X),
                        "y": memory.read_f32(d + I_Y), "vx": memory.read_f32(d + I_VX),
                        "owner": memory.read_u32(d + I_OWNER)})
        nxt = memory.read_u32(g + 0x08)
        g = nxt if valid(nxt) else 0
        n += 1
    return out


def signature():
    """Compact fingerprint of the game state, used to confirm savestate loads."""
    a, b = fighter(0), fighter(1)
    if not a or not b:
        return None
    return (a["action"], round(a["anim"], 3), round(a["x"], 3), round(a["y"], 3),
            b["action"], round(b["anim"], 3), round(b["x"], 3), round(b["y"], 3))


# ----------------------------------------------------------------------------
# Inputs
NEUTRAL = {"A": False, "B": False, "X": False, "Y": False, "Z": False, "Start": False,
           "Up": False, "Down": False, "Left": False, "Right": False, "L": False, "R": False,
           "StickX": 0.0, "StickY": 0.0, "CStickX": 0.0, "CStickY": 0.0,
           "TriggerLeft": 0.0, "TriggerRight": 0.0}


def pad(**kw):
    d = dict(NEUTRAL)
    d.update(kw)
    return d


TIMING = {"frames": 0.0, "loads": 0.0, "after_load": 0.0, "n_frames": 0, "n_loads": 0}


async def step(p0=None, p1=None):
    controller.set_gc_buttons(0, p0 or NEUTRAL)
    controller.set_gc_buttons(1, p1 or NEUTRAL)
    t = time.perf_counter()
    await event.frameadvance()
    TIMING["frames"] += time.perf_counter() - t
    TIMING["n_frames"] += 1


def load_bytes(data):
    t = time.perf_counter()
    savestate.load_from_bytes(data)
    TIMING["loads"] += time.perf_counter() - t
    TIMING["n_loads"] += 1


# ----------------------------------------------------------------------------
# Savestates / checkpoints
class Checkpoint:
    """Game state at the END of frame `n` (frames counted from the capture savestate)."""

    def __init__(self, data, n, sig_here, sig_next_falco):
        self.data, self.n, self.sig_here, self.sig_next_falco = data, n, sig_here, sig_next_falco


def falco_sig(sig):
    return sig[:4] if sig else None


async def restore(cp, first_inputs):
    """Load a checkpoint and emulate frame cp.n+1 with `first_inputs` (p0, p1).

    Works whether Dolphin applies the load immediately, at the next frame boundary, or
    loads-then-emulates: we keep feeding frame n+1's inputs until Falco's fingerprint shows
    frame n+1 has happened from the loaded state. If a load doesn't take effect, it is retried."""
    seen = None
    for attempt in range(3):
        load_bytes(cp.data)
        for _ in range(4):
            t = time.perf_counter()
            await step(*first_inputs)
            TIMING["after_load"] += time.perf_counter() - t
            s = signature()
            if falco_sig(s) == cp.sig_next_falco:
                if attempt:
                    log(f"  (a savestate load took {attempt + 1} tries)")
                return
            if s == cp.sig_here or falco_sig(s) == falco_sig(cp.sig_here):
                continue     # load landed on the boundary; frame n+1 not emulated yet
        seen = signature()
    raise RuntimeError("savestate load did not land where expected after 3 tries "
                       f"(got {seen}, wanted next={cp.sig_next_falco})")


# ----------------------------------------------------------------------------
# Scenario: Falco's short-hop laser + the defender's posture, frame by frame
class Scenario:
    def __init__(self, meta, calib, laser, posture, db=None, hold_a=False):
        """db: this character's dash-back setup (walk_frames, turn_lag, dash_input_offset)."""
        self.meta, self.calib = meta, calib
        self.laser_id, self.height, self.b, self.ff = laser
        self.posture = posture
        self.hold_a = hold_a
        self.lat = calib["lat"]
        self.toward = -1.0 if meta["defender_x"] > meta["falco_x"] else 1.0
        self.t0 = meta["go"] + LEAD_IN                 # Falco's jumpsquat starts here
        self.walk_end = None                          # last frame of walking (dash back)
        if posture == "dash_back" and db and db.get("walk_frames"):
            self.walk_end = meta["go"] + db["walk_frames"] - 1
            self.t0 = max(self.t0, self.walk_end + WALK_SETTLE + 1)
        self.spawn = self.t0 + 4 + self.b + LASER_SPAWN_DELAY   # expected laser frame 1
        self.dash_start = None
        self.min_press = 0
        if posture == "dash_forward":
            self.dash_start = self.spawn + (DASH_FWD_FRAME5_AT - 1) - 4
            self.min_press = self.dash_start + DASH_FWD_MIN_DASH_FRAME - 1
        elif posture == "dash_back":
            self.dash_start = self.spawn + db["dash_input_offset"]
            self.dash_frame1 = self.dash_start + db.get("turn_lag", 0)
            self.min_press = self.dash_frame1 + DASH_BACK_MIN_DASH_FRAME - 1

    def falco(self, n):
        """Falco's inputs for frame n (shifted by input latency)."""
        t = n + self.lat - self.t0          # frame whose action these inputs produce
        d = dict(NEUTRAL)
        if t == 0:
            d["X"] = True
        if t == 4 + self.b:
            d["B"] = True
        if self.ff is not None and t == 4 + self.ff:
            d["StickY"] = -1.0
        return d

    def defender(self, n, tech=None, press=None):
        t = n + self.lat                    # frame these inputs act on
        d = dict(NEUTRAL)
        if self.hold_a:
            d["A"] = True
        if self.walk_end is not None and self.meta["go"] <= t <= self.walk_end:
            d["StickX"] = self.toward * WALK_STICK
        if self.posture == "crouch" and t >= self.t0:
            d["StickY"] = -1.0
        elif self.posture == "dash_forward" and t >= self.dash_start:
            d["StickX"] = self.toward
        elif self.posture == "dash_back" and t >= self.dash_start:
            d["StickX"] = -self.toward
        if tech and press is not None and t >= press:
            if tech == "digital":
                d["R"], d["TriggerRight"] = True, 1.0
            elif tech == "zps":
                d["Z"], d["R"], d["TriggerRight"] = True, True, 1.0
            elif tech in ADT_VALUES:
                if t == press:
                    d["TriggerRight"] = self.calib["trigger"][str(ADT_VALUES[tech])]
                else:
                    d["R"], d["TriggerRight"] = True, 1.0
        return d


def find_laser(spawn_id=None):
    fg = gobj(0)
    for it in items():
        if it["type"] != FALCO_LASER_ITEM:
            continue
        if spawn_id is None and it["owner"] == fg:
            return it
        if spawn_id is not None and it["spawn"] == spawn_id:
            return it
    return None


def resolve(state, n):
    """Per-frame outcome check. Returns None (keep going) or an outcome string."""
    it = find_laser(state["spawn_id"]) if state["spawn_id"] is not None else find_laser()
    if state["spawn_id"] is None:
        if it is not None:
            state["spawn_id"], state["spawn_n"], state["laser_y"] = it["spawn"], n, it["y"]
            state["laser_x"], state["laser_vx"] = it["x"], it["vx"]
        return None
    d = fighter(1)
    if d and d["percent"] > state["pct0"] + 0.01:
        return "hit"
    if it is None:
        if d and d["action"] in shield_states(d["char"], "stun"):
            return "blocked"
        if d and d["action"] in DAMAGE_STATES:
            return "hit"
        return "gone"
    owners = {g for g in (gobj(1), gobj(1, follower=True)) if g}
    if it["owner"] in owners:
        return "reflected"
    if d is not None:
        rel = (it["x"] - d["x"]) * (1 if it["vx"] >= 0 else -1)
        if rel >= 0 and state.get("closest_n") is None:
            state["closest_n"] = n           # laser has reached the defender's x
        if rel > 30:
            return "passed"
    return None


async def play(sc, start_cp, until, tech=None, press=None, stop_on_outcome=True,
               save_at=None):
    """Run the scenario from a checkpoint up to frame `until`.

    Returns (outcome, info, saved): saved maps frame -> Checkpoint for frames in save_at."""
    st = {"spawn_id": None, "pct0": 0.0}
    info = {"shield_start": None, "state_before_press": None, "laser_y": None,
            "spawn_n": None, "ref_n": None, "closest_n": None, "actions": {}, "falco_floor_y": None,
            "defender_first_air_n": None, "def": {}}
    pending, saved = {}, {}
    n = start_cp.n + 1
    await restore(start_cp, (sc.falco(n), sc.defender(n, tech, press)))
    d0 = fighter(1)
    st["pct0"] = d0["percent"] if d0 else 0.0
    outcome = None
    while True:
        # the game is now at the end of frame n
        if pending:
            for k, (data, sig) in list(pending.items()):
                saved[k] = Checkpoint(data, k, sig, falco_sig(signature()))
            pending.clear()
        f0 = fighter(0)
        if f0 and f0["action"] == KNEE_BEND:      # jumpsquat: Falco is standing on the floor
            info["falco_floor_y"] = f0["y"]
        d = fighter(1)
        if d:
            info["def"][n] = (d["action"], d["facing"], d["x"])
        if d and d["air"] and info["defender_first_air_n"] is None:
            info["defender_first_air_n"] = n
        if press is not None and d:
            if press - 2 <= n <= press + 3:
                info["actions"][n] = d["action"]
            if n == press - 1:
                info["state_before_press"] = d["action"]
            if (info["shield_start"] is None and n >= press - 2 and
                    d["action"] in shield_states(d["char"], "on") | shield_states(d["char"], "reflect")):
                info["shield_start"] = n
        res = resolve(st, n)
        if res and outcome is None:
            outcome, info["ref_n"] = res, n
            if stop_on_outcome:
                break
        if save_at and n in save_at:
            pending[n] = (savestate.save_to_bytes(), signature())
        if n >= until and not pending:
            break
        n += 1
        await step(sc.falco(n), sc.defender(n, tech, press))
    info["laser_y"], info["spawn_n"] = st.get("laser_y"), st.get("spawn_n")
    info["closest_n"] = st.get("closest_n")
    info["laser_x"], info["laser_vx"] = st.get("laser_x"), st.get("laser_vx")
    return outcome or "timeout", info, saved


# ----------------------------------------------------------------------------
# Window formatting
def window_strings(okframes):
    if not okframes:
        return 0, "0", "-"
    lo, hi = min(okframes), max(okframes)
    ox = "".join("O" if f in okframes else "x" for f in range(lo, hi + 1))
    runs = [len(r) for r in ox.split("x") if r]
    return len(okframes), "+".join(str(r) for r in runs), ox


# ----------------------------------------------------------------------------
# Loading capture metadata
def load_meta(name):
    with open(os.path.join(STATES, f"falco_vs_{char_slug(name)}.json"), encoding="utf-8") as fh:
        return json.load(fh)


def captured_characters():
    out = []
    for f in sorted(os.listdir(STATES)):
        if f.startswith("falco_vs_") and f.endswith(".json"):
            with open(os.path.join(STATES, f), encoding="utf-8") as fh:
                out.append(json.load(fh)["defender"])
    return out


def state_paths(meta):
    """(compressed in-memory state, Dolphin .sav file) for a capture."""
    stem = os.path.join(STATES, f"falco_vs_{char_slug(meta['defender'])}")
    return stem + ".state", stem + ".sav"


async def base_checkpoint(meta):
    """Load the capture savestate and wrap it as a checkpoint at the end of frame 1 (or later).

    Prefers the .state file (the same in-memory savestate copy every trial uses); falls back to a
    Dolphin .sav file from older captures. If the load lands a few frames late, the checkpoint is
    numbered accordingly. Every fingerprint seen is logged if it can't line up."""
    expected = tuple(meta["sig1_falco"])
    state_path, sav_path = state_paths(meta)
    log(f"Loading Falco vs {meta['defender']}...")
    state_bytes = None
    if os.path.exists(state_path):
        with open(state_path, "rb") as fh:
            state_bytes = zlib.decompress(fh.read())
        how = "in-memory copy (.state)"
    else:
        how = "Dolphin savestate file (.sav)"
    for attempt in range(2):
        if state_bytes is not None:
            savestate.load_from_bytes(state_bytes)
        else:
            savestate.load_from_file(sav_path)
        seen, late, found = await _line_up(expected)
        if found:
            break
    if found and attempt:
        log(f"  (loading {meta['defender']} took 2 tries)")
    if not found:
        log(f"Savestate check for {meta['defender']} ({how}): wanted Falco "
            f"(action, anim frame, x, y) = {expected}")
        for i, fs in enumerate(seen, 1):
            log(f"  frame {i} after load: {fs}")
        log(f"  scene bytes: major {memory.read_u8(SCENE_CTRL)}, minor {memory.read_u8(SCENE_CTRL + 3)}")
        raise RuntimeError(
            f"capture savestate for {meta['defender']} did not load as expected; "
            "the lines above show what it saw. Send runner_log.txt")
    if late:
        log(f"{meta['defender']}: savestate ({how}) landed {late} frame(s) later than captured; "
            "frame numbers adjusted.")
    sig = signature()
    data = savestate.save_to_bytes()
    await step()
    return Checkpoint(data, 1 + late, sig, falco_sig(signature()))


async def _line_up(expected):
    """Step up to 12 frames after a load looking for the capture's Falco fingerprint."""
    seen, late, found = [], 0, False
    for _ in range(12):
        await step()
        fs = falco_sig(signature())
        seen.append(fs)
        if fs == expected:
            found = True
            break
        # same entry action and x, animation further along by whole frames = landed late
        if fs and fs[0] == expected[0] and fs[2] == expected[2] and fs[1] > expected[1]:
            d = fs[1] - expected[1]
            if abs(d - round(d)) < 1e-6 and 1 <= round(d) <= 10:
                late, found = int(round(d)), True
                break
    return seen, late, found


# ----------------------------------------------------------------------------
# Measuring one window
async def smart_scan(trial, results, c):
    """Test only the press frames that can matter.

    Late side: once the laser has hit the defender in the no-shield run (frame ref), a press two
    or more frames later can't change anything - the inputs up to the press are identical - so
    nothing after ref + 1 is tested. Early side: going earlier from there, stop after
    STOP_AFTER_MISSES presses in a row without a reflect beyond the earliest reflect, once at least
    MIN_SCAN_BELOW frames below ref. A window that reaches either end keeps being followed."""
    ref, floor = c["ref"], c["lo"]
    late_cut = c["baseline"] in ("hit", "gone")
    top = ref + 1 if late_cut else c["hi"]
    hard_floor = floor - EXTEND_MAX
    P, misses = top, 0
    while P >= hard_floor:
        r = results[P] = await trial(P)
        misses = 0 if r == "reflected" else misses + 1
        if misses >= STOP_AFTER_MISSES and (P <= ref - MIN_SCAN_BELOW or P <= floor):
            break
        P -= 1
    lo = min(results)
    if not late_cut and results.get(top) == "reflected":     # window reaches the top: follow it
        P, misses = top + 1, 0
        while P <= top + EXTEND_MAX and misses < STOP_AFTER_MISSES:
            r = results[P] = await trial(P)
            misses = 0 if r == "reflected" else misses + 1
            P += 1
    return lo, max(results)


async def measure_cell(base, meta, calib, laser, posture, tech, db, raw_writer, cache):
    """Scan press frames for one (character, posture, laser, technique)."""
    key = (laser[0], posture, json.dumps(db, sort_keys=True) if db else None)
    if key not in cache:
        # baseline: no shield at all -> when does the laser reach / pass the defender?
        sc0 = Scenario(meta, calib, laser, posture, db)
        until = sc0.spawn + 90
        out0, info0, _ = await play(sc0, base, until)
        if info0["spawn_n"] is None:
            raise RuntimeError(f"laser {laser[0]} never spawned")
        if out0 in ("hit", "gone"):
            ref = info0["ref_n"]                 # laser reached the body
        elif info0["closest_n"] is not None:
            ref = info0["closest_n"]             # laser flew past: the frame it was overhead
        else:
            raise RuntimeError(f"laser {laser[0]} never reached the defender ({out0})")
        lo = max(ref - SCAN_BEFORE, sc0.min_press, sc0.t0 + 1)
        hi = ref + SCAN_AFTER
        cp_n = max(lo - EXTEND_MAX - calib["lat"] - 2, sc0.t0 - 1, base.n + 1)
        cps = {}
        for hold_a in (False, True):
            sc = Scenario(meta, calib, laser, posture, db, hold_a)
            _, _, saved = await play(sc, base, cp_n, stop_on_outcome=False, save_at={cp_n})
            cps[hold_a] = saved[cp_n]
        cache[key] = {"lo": lo, "hi": hi, "cps": cps, "spawn": info0["spawn_n"],
                      "laser_y": info0["laser_y"], "baseline": out0, "ref": ref,
                      "min_press": sc0.min_press, "first_air": info0["defender_first_air_n"]}
    c = cache[key]
    hold_a = tech == "zps"
    sc = Scenario(meta, calib, laser, posture, db, hold_a)
    results = {}

    press_state = {}

    async def trial(P):
        if P < c["min_press"] or P - calib["lat"] <= c["cps"][hold_a].n:
            return None
        out, info, _ = await play(sc, c["cps"][hold_a], P + 60, tech, P)
        press_state[P] = info["state_before_press"]
        lf = P - c["spawn"] + 1
        raw_writer.writerow([meta["defender"], posture, laser[0], laser[1], laser[2],
                             laser[3] or "", tech,
                             db.get("dash_frame1_laser_frame", "") if (db and posture == "dash_back") else "",
                             P, lf, out, info["shield_start"], info["state_before_press"]])
        return out

    if SMART_SCAN:
        lo, hi = await smart_scan(trial, results, c)
    else:
        for P in range(c["lo"], c["hi"] + 1):
            results[P] = await trial(P)
        lo, hi, grown = c["lo"], c["hi"], 0
        while grown < EXTEND_MAX:
            ok = [p for p, r in results.items() if r == "reflected"]
            need_lo = ok and min(ok) <= lo
            need_hi = ok and max(ok) >= hi
            if not (need_lo or need_hi):
                break
            for _ in range(EXTEND_STEP):
                if need_lo:
                    lo -= 1
                    results[lo] = await trial(lo)
                if need_hi:
                    hi += 1
                    results[hi] = await trial(hi)
            grown += EXTEND_STEP
    okframes = {P - c["spawn"] + 1 for P, r in results.items() if r == "reflected"}
    total, notation, ox = window_strings(okframes)
    states = sorted({STATE_NAMES.get(press_state.get(P), str(press_state.get(P)))
                     for P, r in results.items() if r == "reflected"})
    # Inputs are identical up to the press, so a press after the frame the defender left the floor
    # in the no-shield run is a press made off the stage.
    fa = c["first_air"]
    off_from = (fa + 1 - c["spawn"] + 1) if (fa is not None and fa + 1 <= hi) else ""
    return {"total": total, "notation": notation, "ox": ox, "press_states": "+".join(states),
            "off_stage_from": off_from,
            "first": min(okframes) if okframes else "", "last": max(okframes) if okframes else "",
            "tested_from": lo - c["spawn"] + 1, "tested_to": hi - c["spawn"] + 1,
            "laser_y": c["laser_y"], "baseline": c["baseline"]}


# ----------------------------------------------------------------------------
# MODES
async def replace_file(src, dst, max_frames=300):
    """Move src over dst, retrying while the emulator still has the file open (Windows)."""
    for _ in range(max_frames):
        try:
            os.replace(src, dst)
            return True
        except PermissionError:
            await event.frameadvance()
    return False


def remove_quietly(path):
    try:
        if os.path.exists(path):
            os.remove(path)
    except OSError:
        pass


async def mode_capture():
    log("CAPTURE: start a VS match on Final Destination, P1 Falco, P2 the character to test.",
        osd=True)
    armed, seen_frames = True, 0
    while True:
        await event.frameadvance()
        g0, g1 = gobj(0), gobj(1)
        # Only a VS match that has just started counts. After a capture, nothing happens again
        # until the game has left the match (results screen, CSS, ...) and a new one starts.
        if not (in_vs_match() and g0 and g1):
            armed, seen_frames = True, 0
            continue
        if not armed:
            continue
        seen_frames += 1
        if seen_frames < 30:
            continue
        armed = False
        a, b = fighter(0), fighter(1)
        if a["char"] != FALCO:
            log(f"Player 1 is {CHAR_NAMES.get(a['char'])}, not Falco - skipped.", osd=True)
            continue
        name = CHAR_NAMES.get(b["char"], f"char{b['char']}")
        fname = f"falco_vs_{char_slug(name)}.state"
        final_path = os.path.join(STATES, fname)
        tmp_path = final_path + ".partial"
        log(f"Capturing Falco vs {name} - hands off until it says Saved.", osd=True)
        remove_quietly(tmp_path)
        snap = savestate.save_to_bytes()
        await step()
        sig1 = signature()
        # find the first actionable frame: Falco presses X on alternate frames, two runs
        go = []
        for parity in (0, 1):
            savestate.load_from_bytes(snap)
            for _ in range(4):
                await step()
                if falco_sig(signature()) == falco_sig(sig1):
                    break
            n = 1
            while n < 600:
                p0 = pad(X=(n + 1) % 2 == parity)
                await step(p0)
                n += 1
                f = fighter(0)
                if f and f["action"] == KNEE_BEND:
                    go.append(n)
                    break
        # put the match back where it was
        savestate.load_from_bytes(snap)
        for _ in range(4):
            await step()
            if falco_sig(signature()) == falco_sig(sig1):
                break
        if len(go) < 2:
            log(f"Could not find GO for {name}; nothing was saved. Quit and start the match again.",
                osd=True)
            continue
        a, b = fighter(0), fighter(1)
        try:
            with open(tmp_path, "wb") as fh:      # becomes the real file only now that GO is found
                fh.write(zlib.compress(snap, 1))
            written = await replace_file(tmp_path, final_path)
        except OSError:
            written = False
        if not written:
            log(f"The savestate file for {name} could not be written; nothing was saved. "
                "Quit and start the match again.", osd=True)
            remove_quietly(tmp_path)
            continue
        meta = {"defender": name, "defender_id": b["char"], "state_file": fname,
                "go": min(go), "sig1_falco": list(falco_sig(sig1)),
                "falco_x": a["x"], "falco_y": a["y"], "defender_x": b["x"], "defender_y": b["y"],
                "captured": time.strftime("%Y-%m-%d %H:%M:%S")}
        with open(os.path.join(STATES, fname.replace(".state", ".json")), "w", encoding="utf-8") as fh:
            json.dump(meta, fh, indent=2)
        remove_quietly(os.path.join(STATES, fname.replace(".state", ".sav")))   # from older versions
        log(f"Saved Falco vs {name} (GO {min(go)} frames after the savestate). "
            "Quit the match and set up the next character.", osd=True)


async def measure_lat(base):
    """Frames between setting an input and the action it causes (expected 0)."""
    meta = CURRENT_META
    target = meta["go"] + 6
    await restore(base, (NEUTRAL, NEUTRAL))
    n = base.n + 1
    while n < target - 1:
        await step()
        n += 1
    await step(pad(X=True))          # inputs set before frame `target`
    if fighter(0)["action"] == KNEE_BEND:
        return 0
    await step()
    if fighter(0)["action"] == KNEE_BEND:
        return 1
    raise RuntimeError("jump input produced no jumpsquat within 2 frames")


async def find_trigger_value(base, target_n, lat):
    """Analog trigger setting (0..1) that Melee reads as target_n/140 (bisection)."""
    meta = CURRENT_META
    goal = target_n / 140.0
    n_probe = meta["go"] + 6
    sc = Scenario(meta, {"lat": lat, "trigger": {}}, LASER_BY_ID[16], "stand")
    _, _, saved = await play(sc, base, n_probe - 2, stop_on_outcome=False, save_at={n_probe - 2})
    cp = saved[n_probe - 2]

    async def read(v):
        await restore(cp, (NEUTRAL, pad(TriggerRight=v)))
        if lat:
            await step(NEUTRAL, pad(TriggerRight=v))
        return fighter(1)["trigger"]

    lo, hi, best = 0.0, 1.0, None
    for _ in range(14):
        mid = (lo + hi) / 2
        val = await read(mid)
        err = abs(val - goal)
        if best is None or err < best[0]:
            best = (err, mid, val)
        if val < goal:
            lo = mid
        else:
            hi = mid
    # prefer a setting safely inside the step that reads as the goal
    for k in (0.25, 0.5, 0.75):
        v = (round(best[1] * 255) + k - 0.5) / 255.0
        val = await read(v)
        if abs(val - goal) < 1e-4:
            return (abs(val - goal), v, val)
    return best


CURRENT_META = None


class _LoggedList(list):
    """A list that also logs each line as it's added (calibration progress)."""
    def append(self, line):
        log(line)
        super().append(line)


async def mode_calibrate():
    global CURRENT_META
    chars = captured_characters()
    if not chars:
        log("No captures found. Run MODE='capture' first.", osd=True)
        return
    name = CALIBRATE_CHARACTER if CALIBRATE_CHARACTER in chars else chars[0]
    meta = load_meta(name)
    CURRENT_META = meta
    report, ok = [], True
    report = _LoggedList()
    base = await base_checkpoint(meta)
    report.append(f"Using Falco vs {name}. GO {meta['go']} frames after capture.")
    a, b = fighter(0), fighter(1)
    report.append(f"P1 char {CHAR_NAMES.get(a['char'])} at x={a['x']:.2f}; P2 {CHAR_NAMES.get(b['char'])} "
                  f"at x={b['x']:.2f}. Item list reachable: {item_list_head() is not None}")
    lat = await measure_lat(base)
    report.append(f"Input latency: {lat} frame(s)")
    trig = {}
    for nval in sorted(set(ADT_VALUES.values())):
        err, v, val = await find_trigger_value(base, nval, lat)
        trig[str(nval)] = v
        flag = "OK" if err < 0.004 else "CHECK"
        ok &= flag == "OK"
        report.append(f"Lightshield {nval}: controller setting {v:.4f} -> Melee reads {val:.4f} "
                      f"(want {nval/140:.4f}) {flag}")
    calib = {"lat": lat, "trigger": trig}
    # laser height / timing checks
    for lid in (5, 16, 26, 37, 43, 47, 1, 22):
        laser = LASER_BY_ID[lid]
        sc = Scenario(meta, calib, laser, "stand")
        out, info, _ = await play(sc, base, sc.spawn + 80)
        if info["spawn_n"] is None:
            report.append(f"Laser {lid} (B{laser[2]}{'+FF'+str(laser[3]) if laser[3] else ''}): "
                          "DID NOT SPAWN  FAIL")
            ok = False
            continue
        floor = info["falco_floor_y"] if info["falco_floor_y"] is not None else 0.0
        h = info["laser_y"] - floor
        good = abs(h - laser[1]) < 0.002 and info["spawn_n"] == sc.spawn
        ok &= good
        report.append(f"Laser {lid} (B{laser[2]}{'+FF'+str(laser[3]) if laser[3] else ''}): height "
                      f"{h:.4f} (want {laser[1]:.4f}), frame {info['spawn_n']} (want {sc.spawn}) "
                      f"-> {out}  {'PASS' if good else 'FAIL'}")
    # each technique must produce the right shield states (and Z must not grab)
    sc_base = Scenario(meta, calib, LASER_BY_ID[16], "stand")
    probe = sc_base.spawn + 2
    expect = {"digital": "GuardReflect on the press frame", "zps": "GuardReflect on the press frame",
              "adt49": "GuardOn then GuardReflect", "adt94": "GuardOn then GuardReflect"}
    for tech in TECHNIQUES:
        sc = Scenario(meta, calib, LASER_BY_ID[16], "stand", hold_a=(tech == "zps"))
        out, info, _ = await play(sc, base, probe + 4, tech, probe, stop_on_outcome=False)
        a0, a1 = info["actions"].get(probe), info["actions"].get(probe + 1)
        if tech in ("digital", "zps"):
            good = a0 == GUARD_REFLECT
        else:
            good = a0 == GUARD_ON and a1 == GUARD_REFLECT
        ok &= good
        report.append(f"Technique {tech}: states {a0}, {a1} on press frame and next "
                      f"(want {expect[tech]})  {'PASS' if good else 'FAIL'}")
    # shielding from each posture must start a powershield on the press frame
    for posture in [p for p in POSTURES if p != "stand"]:
        sc = Scenario(meta, calib, LASER_BY_ID[16], posture,
                      {"walk_frames": 0, "dash_input_offset": 0, "turn_lag": 0})
        probe = max(sc.min_press + 1, sc.spawn + 2)
        out, info, _ = await play(sc, base, probe + 3, "digital", probe, stop_on_outcome=False)
        before, a0 = info["actions"].get(probe - 1), info["actions"].get(probe)
        good = a0 == GUARD_REFLECT
        ok &= good
        report.append(f"Posture {posture}: state {STATE_NAMES.get(before, before)} before the press, "
                      f"{a0} on the press frame (want 182)  {'PASS' if good else 'FAIL'}")
    # one real window as a smoke test
    with open(os.path.join(RESULTS, "calibration_trials.csv"), "w", newline="") as fh:
        w = csv.writer(fh)
        res = await measure_cell(base, meta, calib, LASER_BY_ID[16], "stand", "digital", None,
                                 w, {})
    report.append(f"Smoke test - {name} standing, digital, laser 16: window {res['notation']} "
                  f"({res['ox']}) from laser frame {res['first']}")
    if res["total"] == 0:
        report.append("  (an empty window here is suspicious: check the log above)")
    calib["checked"] = time.strftime("%Y-%m-%d %H:%M:%S")
    calib["pass"] = ok
    with open(os.path.join(WORK, "calib.json"), "w", encoding="utf-8") as fh:
        json.dump(calib, fh, indent=2)
    log("Calibration summary:")
    for line in report:
        log("  " + line)
    log("CALIBRATION " + ("PASS" if ok else "FAILED - see runner_log.txt"), osd=True)


def load_calib():
    with open(os.path.join(WORK, "calib.json"), encoding="utf-8") as fh:
        c = json.load(fh)
    if not c.get("pass"):
        log("calib.json says calibration did not pass; continuing anyway", osd=True)
    return c


DASHBACK_VERSION = 2


def _db_probe(go, walk_frames):
    """A dash-back setup that walks but never dashes (for positioning and measuring)."""
    return {"walk_frames": walk_frames, "dash_input_offset": 10 ** 6, "turn_lag": 0}


async def walked_checkpoint(meta, calib, base, walk_frames):
    """Play the walk and the stand-still that follows; checkpoint just before Falco jumps."""
    sc = Scenario(meta, calib, LASER_BY_ID[16], "dash_back", _db_probe(meta["go"], walk_frames))
    end = sc.t0 - 1
    if end <= base.n:
        return base, fighter(1)
    _, info, saved = await play(sc, base, end, stop_on_outcome=False, save_at={end})
    act, facing, x = info["def"].get(end, (None, None, None))
    return saved[end], {"action": act, "facing": facing, "x": x}


async def find_walk(meta, calib, base, target):
    """How many frames to walk so the defender stops as close to `target` as possible."""
    if target is None:
        return 0, meta["defender_x"]
    x0 = meta["defender_x"]
    sign = 1.0 if target > x0 else -1.0             # direction of travel along x
    cache = {}

    async def x_after(n):
        if n not in cache:
            _, d = await walked_checkpoint(meta, calib, base, n)
            cache[n] = d["x"]
        return cache[n]

    if abs(target - x0) < 0.5:
        return 0, x0
    x1 = await x_after(30)                           # estimate the walking speed
    speed = max(abs(x1 - x0) / 30.0, 0.2)
    n = max(1, int(round(abs(target - x0) / speed)))
    # step until the stop position brackets the target, then keep the closer one
    if (await x_after(n) - target) * sign < 0:       # short of the target: walk longer
        while (await x_after(n) - target) * sign < 0 and n < 600:
            n += 1
        lo, hi = n - 1, n
    else:
        while n > 1 and (await x_after(n - 1) - target) * sign >= 0:
            n -= 1
        lo, hi = n - 1, n
    best = min((lo, hi), key=lambda k: abs(cache.get(k, x0) - target) if k in cache else 1e9)
    return best, await x_after(best)


async def measure_turn(meta, calib, wcp, walk_frames):
    """Frames from the dash-back input to the first Dash frame facing away (the turnaround)."""
    probe = dict(_db_probe(meta["go"], walk_frames))
    sc = Scenario(meta, calib, LASER_BY_ID[16], "dash_back", probe)
    start = wcp.n + 4                               # well before the laser exists
    probe["dash_input_offset"] = start - sc.spawn
    sc = Scenario(meta, calib, LASER_BY_ID[16], "dash_back", probe)
    _, info, _ = await play(sc, wcp, start + 8, stop_on_outcome=False)
    away = -sc.toward
    for n in range(start, start + 9):
        act, facing, _ = info["def"].get(n, (None, None, None))
        if act == DASH and facing is not None and facing * away > 0:
            seq = [STATE_NAMES.get(info["def"].get(k, (None,))[0], info["def"].get(k, (None,))[0])
                   for k in range(start, n + 1)]
            # can this character put up a shield on dash frame 1?
            _, info2, _ = await play(sc, wcp, n + 3, "adt49", n, stop_on_outcome=False)
            cid = meta["defender_id"]
            can = info2["actions"].get(n) in (shield_states(cid, "on") | shield_states(cid, "hold") |
                                              shield_states(cid, "reflect"))
            return n - start, seq, can
    raise RuntimeError("no dash-back Dash state within 8 frames of the input")


async def laser_path(meta, calib, wcp, walk_frames):
    """Where the laser is on laser frame 1 and how fast it moves (same for every laser)."""
    sc = Scenario(meta, calib, LASER_BY_ID[16], "dash_back", _db_probe(meta["go"], walk_frames))
    _, info, _ = await play(sc, wcp, sc.spawn + 2, stop_on_outcome=False)
    if info["laser_x"] is None:
        raise RuntimeError("laser did not appear while measuring its path")
    return info["laser_x"], info["laser_vx"]


def dash_timing(defender_x, laser_x1, laser_vx, distance, turn_lag):
    """Latest laser frame for dash frame 1 with the laser still >= distance away."""
    j, best = 1, None
    while j < 200:
        lx = laser_x1 + laser_vx * (j - 1)
        gap = (defender_x - lx) * (1 if laser_vx > 0 else -1)   # laser still in front if > 0
        if gap >= distance:
            best = (j, gap)
        else:
            break
        j += 1
    if best is None:
        return None
    j, gap = best
    return {"dash_frame1_laser_frame": j, "distance_at_dash_frame1": round(gap, 3),
            "dash_input_offset": (j - 1) - turn_lag}


def id_ranges(ids):
    """[1,2,3,7,9,10] -> '1-3, 7, 9-10'"""
    out, ids = [], sorted(ids)
    i = 0
    while i < len(ids):
        j = i
        while j + 1 < len(ids) and ids[j + 1] == ids[j] + 1:
            j += 1
        out.append(str(ids[i]) if i == j else f"{ids[i]}-{ids[j]}")
        i = j + 1
    return ", ".join(out)


async def lightshield_touch(meta, calib, wcp, db, laser):
    """ADT 49 pressed on dash frame 1: does its lightshield frame touch the laser?"""
    sc = Scenario(meta, calib, laser, "dash_back", db)
    P = sc.min_press if DASH_BACK_MIN_DASH_FRAME == 1 else sc.dash_frame1
    out, info, _ = await play(sc, wcp, P + 4, "adt49", P, stop_on_outcome=False)
    a0, a1 = info["actions"].get(P), info["actions"].get(P + 1)
    touch = a1 in shield_states(meta["defender_id"], "stun") or (out == "blocked" and info["ref_n"] is not None
                                    and info["ref_n"] <= P + 1)
    return touch, a0


async def mode_dashback():
    global CURRENT_META
    calib = load_calib()
    chars = captured_characters()
    check = LASERS if DASHBACK_CHECK_LASERS == "all" else [LASER_BY_ID[i] for i in DASHBACK_CHECK_LASERS]
    distance = float(DASHBACK_DISTANCE)
    setup, walked = {}, {}
    log(f"DASH-BACK SETUP for {len(chars)} characters: walk to x = {DASHBACK_WALK_TO_X}, "
        f"laser at least {distance:g} away on dash frame 1.", osd=True)
    for name in chars:
        meta = load_meta(name)
        CURRENT_META = meta
        base = await base_checkpoint(meta)
        wf, wx = await find_walk(meta, calib, base, DASHBACK_WALK_TO_X)
        wcp, d = await walked_checkpoint(meta, calib, base, wf)
        if d["action"] not in (WAIT, None) or (d["facing"] or 0) * (meta["falco_x"] - d["x"]) < 0:
            log(f"  {name}: after walking, state {STATE_NAMES.get(d['action'], d['action'])}, "
                f"facing {d['facing']} - check this character")
        tl, seq, can_shield = await measure_turn(meta, calib, wcp, wf)
        lx1, lvx = await laser_path(meta, calib, wcp, wf)
        t = dash_timing(d["x"], lx1, lvx, distance, tl)
        if t is None:
            raise RuntimeError(f"{name}: the laser is never {distance:g} away; lower DASHBACK_DISTANCE "
                               "or walk the defender further from Falco")
        setup[name] = {"walk_frames": wf, "x": round(d["x"], 3), "turn_lag": tl, "turn_states": seq,
                       "can_shield_on_dash_frame_1": can_shield,
                       "laser_x1": round(lx1, 3), "laser_vx": round(lvx, 3), **t}
        walked[name] = wcp
        log(f"  {name}: walks {wf} frames to x = {d['x']:.2f}; turnaround {' > '.join(map(str, seq))} "
            f"(dash frame 1 is {tl} frame(s) after the input); dash frame 1 on laser frame "
            f"{t['dash_frame1_laser_frame']} with the laser {t['distance_at_dash_frame1']:.2f} away" +
            ("" if can_shield else "; NOTE: a shield press on dash frame 1 did not start a shield"))
    # ADT 49 on dash frame 1 must not touch any laser; push the dash earlier until nothing does
    pending = {(name, l[0]) for name in chars for l in check}
    rounds = []
    for round_no in range(10):
        touched = set()
        for name in sorted({p[0] for p in pending}):
            meta = load_meta(name)
            CURRENT_META = meta
            for lid in sorted(l for (c, l) in pending if c == name):
                touch, _ = await lightshield_touch(meta, calib, walked[name], setup[name],
                                                   LASER_BY_ID[lid])
                if touch:
                    touched.add((name, lid))
        rounds.append({"distance": distance, "touched": sorted(f"{c} laser {l}" for c, l in touched)})
        if not touched:
            break
        by_char = {}
        for c, l in sorted(touched):
            by_char.setdefault(c, []).append(l)
        log(f"  At {distance:g} units an ADT 49 lightshield on dash frame 1 touched lasers for: " +
            "; ".join(f"{c} ({len(ls)} laser{'s' if len(ls) > 1 else ''}: {id_ranges(ls)})"
                      for c, ls in by_char.items()) + f". Trying {distance + 5:g}.")
        distance += 5.0
        for name in chars:
            s_ = setup[name]
            t = dash_timing(s_["x"], s_["laser_x1"], s_["laser_vx"], distance, s_["turn_lag"])
            if t is None:
                raise RuntimeError(f"the laser is never {distance:g} away; walk the defender "
                                   "further from Falco (DASHBACK_WALK_TO_X)")
            s_.update(t)
        pending = touched
    else:
        raise RuntimeError("dash frame 1 lightshield check did not settle after 10 rounds")
    with open(os.path.join(WORK, "dashback.json"), "w", encoding="utf-8") as fh:
        json.dump({"version": DASHBACK_VERSION, "walk_to_x": DASHBACK_WALK_TO_X,
                   "distance_asked": DASHBACK_DISTANCE, "distance_used": distance,
                   "lightshield_check_rounds": rounds, "characters": setup}, fh, indent=2)
    log(f"Dash back set up: dash frame 1 with the laser at least {distance:g} units away "
        f"(checked against {len(check)} lasers). Saved dashback.json.", osd=True)


def load_dashback(chars):
    p = os.path.join(WORK, "dashback.json")
    if not os.path.exists(p):
        return None
    with open(p, encoding="utf-8") as fh:
        dbj = json.load(fh)
    if dbj.get("version") != DASHBACK_VERSION or any(c not in dbj.get("characters", {}) for c in chars):
        return None
    return dbj


WINDOWS_COLUMNS = ["character", "posture", "technique", "laser_id", "height", "b_frame",
                   "ff_frame", "window_frames", "window", "frames_O_x", "first_laser_frame",
                   "last_laser_frame", "tested_from", "tested_to", "baseline_no_shield",
                   "dash_frame1_on_laser_frame", "pressed_from", "off_stage_from_laser_frame"]


async def mode_run():
    global CURRENT_META
    calib = load_calib()
    chars = captured_characters() if CHARACTERS == "all" else list(CHARACTERS)
    dbj = None
    if "dash_back" in POSTURES:
        dbj = load_dashback(chars)
        if dbj is None:
            log("No up-to-date dashback.json for these characters - running the dash-back setup first.")
            await mode_dashback()
            dbj = load_dashback(chars)
    lasers = LASERS if LASER_IDS == "all" else [LASER_BY_ID[i] for i in LASER_IDS]
    win_path = os.path.join(RESULTS, "windows.csv")
    raw_path = os.path.join(RESULTS, "trials.csv")
    # results from an older version (different columns) are set aside, not appended to
    if os.path.exists(win_path):
        with open(win_path, newline="", encoding="utf-8") as fh:
            header = next(csv.reader(fh), [])
        if header != WINDOWS_COLUMNS:
            stamp = time.strftime("%Y%m%d-%H%M%S")
            for pth in (win_path, raw_path):
                if os.path.exists(pth):
                    os.replace(pth, pth.replace(".csv", f"_older_version_{stamp}.csv"))
            log("Results from an older version of the script were renamed (*_older_version_*.csv); "
                "starting a fresh windows.csv.")
    done = set()
    if os.path.exists(win_path):
        with open(win_path, newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                done.add((r["character"], r["posture"], int(r["laser_id"]), r["technique"]))
    new_win = not os.path.exists(win_path)
    new_raw = not os.path.exists(raw_path)
    wf = open(win_path, "a", newline="", encoding="utf-8")
    rf = open(raw_path, "a", newline="", encoding="utf-8")
    ww, rw = csv.writer(wf), csv.writer(rf)
    if new_win:
        ww.writerow(WINDOWS_COLUMNS)
    if new_raw:
        rw.writerow(["character", "posture", "laser_id", "height", "b_frame", "ff_frame",
                     "technique", "dash_frame1_on_laser_frame", "press_n", "press_laser_frame",
                     "outcome", "shield_start_n", "state_before_press"])
    total = len(chars) * len(POSTURES) * len(lasers) * len(TECHNIQUES)
    count, t_start, newly = len(done), time.time(), 0
    for name in chars:
        meta = load_meta(name)
        CURRENT_META = meta
        base, walked = None, None
        for posture in POSTURES:
            db = dbj["characters"][name] if posture == "dash_back" else None
            for laser in lasers:
                todo = [t for t in TECHNIQUES if (name, posture, laser[0], t) not in done]
                if not todo:
                    continue
                if base is None:
                    base = await base_checkpoint(meta)
                start = base
                if db is not None:
                    if walked is None:       # walk to the dash-back spot once per character
                        walked, _ = await walked_checkpoint(meta, calib, base, db["walk_frames"])
                    start = walked
                cache = {}
                for tech in todo:
                    res = None
                    for attempt in range(2):          # one retry before giving up on a cell
                        try:
                            res = await measure_cell(start, meta, calib, laser, posture, tech, db,
                                                     rw, cache)
                            break
                        except Exception as exc:
                            cache.clear()
                            if attempt == 0:
                                log(f"retrying {name}/{posture}/laser {laser[0]}/{tech} after: {exc}")
                            else:
                                log(f"ERROR {name}/{posture}/laser {laser[0]}/{tech}: {exc} "
                                    "(skipped; it will be redone the next time run starts)")
                                log(traceback.format_exc())
                    if res is None:
                        continue
                    ww.writerow([name, posture, tech, laser[0], laser[1], laser[2], laser[3] or "",
                                 res["total"], res["notation"], res["ox"], res["first"], res["last"],
                                 res["tested_from"], res["tested_to"], res["baseline"],
                                 db["dash_frame1_laser_frame"] if db else "", res["press_states"],
                                 res["off_stage_from"]])
                    wf.flush()
                    rf.flush()
                    count += 1
                    newly += 1
                    el = time.time() - t_start
                    eta = el / newly * (total - count) if newly else 0
                    if newly % 10 == 0:
                        tl, ta = TIMING["loads"], TIMING["after_load"]
                        tf = TIMING["frames"] - ta          # frames other than right after a load
                        other = max(el - tf - tl - ta, 0.0)
                        log(f"{count}/{total} done; ETA {eta/3600:.1f} h - last: {name} {posture} "
                            f"laser {laser[0]} {tech}: {res['notation']} {res['ox']}", osd=True)
                        nl = max(TIMING["n_loads"], 1)
                        log(f"  time so far: {el/newly:.1f} s per cell = savestate loads "
                            f"{100*tl/el:.0f}% ({1000*tl/nl:.0f} ms each), first frame after a load "
                            f"{100*ta/el:.0f}% ({1000*ta/nl:.0f} ms each), other frames "
                            f"{100*tf/el:.0f}% ({max(TIMING['n_frames'] - nl, 0)/max(tf, 1e-9):.0f}/s), "
                            f"script {100*other/el:.0f}%")
    wf.close()
    rf.close()
    write_wide(win_path)
    with open(win_path, newline="", encoding="utf-8") as fh:
        off_rows = [r for r in csv.DictReader(fh) if r.get("off_stage_from_laser_frame")]
    if off_rows:
        who = sorted({(r["character"], r["posture"]) for r in off_rows})
        log(f"{len(off_rows)} cells had presses made after the character left the stage "
            f"(see off_stage_from_laser_frame): " + ", ".join(f"{c} {p}" for c, p in who))
    log(f"RUN COMPLETE: {count}/{total} cells in {RESULTS}", osd=True)


def write_wide(win_path):
    """windows_wide.csv: one row per character/posture/technique, one column per laser."""
    with open(win_path, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    cells = {}
    for r in rows:
        cells[(r["character"], r["posture"], r["technique"], int(r["laser_id"]))] = r
    keys = sorted({k[:3] for k in cells}, key=lambda k: (k[0], POSTURES.index(k[1]) if k[1] in POSTURES
                                                         else 99, k[2]))
    with open(os.path.join(RESULTS, "windows_wide.csv"), "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["character", "posture", "technique"] +
                   [f"L{l[0]} {l[1]:.4f} (B{l[2]}{'+FF' + str(l[3]) if l[3] else ''})" for l in LASERS])
        for k in keys:
            line = list(k)
            for l in LASERS:
                r = cells.get(k + (l[0],))
                line.append("" if r is None else
                            (f"{r['window']} {r['frames_O_x']} @{r['first_laser_frame']}"
                             if r["window"] != "0" else "0"))
            w.writerow(line)


async def main():
    log(f"Script files (states, results, runner_log.txt) are in: {WORK}")
    # Dolphin ignores savestate loads while no game is running, so wait for real frames first.
    log("Waiting for Melee to be running (boot the game if it isn't)...", osd=True)
    for _ in range(10):
        await event.frameadvance()
    log("Melee is running.")
    try:
        if MODE == "capture":
            await mode_capture()
        elif MODE == "calibrate":
            await mode_calibrate()
        elif MODE == "dashback":
            await mode_dashback()
        elif MODE == "run":
            await mode_run()
        else:
            log(f"Unknown MODE {MODE!r}")
    except Exception as exc:
        log(f"FATAL: {exc}", osd=True)
        log(traceback.format_exc())

await main()
