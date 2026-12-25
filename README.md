# Powershield windows against Falco's short-hop lasers

> **This project was coded entirely with Claude**, Anthropic's AI model, using Claude Code. That covers the test script, the chart scripts, the charts, the PDF report and this README. A person came up with the project, decided what to test, set up the matches and ran the tests in Dolphin.

Every frame on which a powershield works against a Falco short-hop laser in Super Smash Bros. Melee (NTSC 1.02), measured inside the real game: 25 characters, 4 postures, 4 techniques and all 47 laser heights. That makes 18,800 windows, from about 220,000 logged presses.

<img src="charts/snap1_overview.png" width="420" alt="Average window for each technique"> <img src="charts/snap2_height_posture.png" width="420" alt="Average window by laser height and by posture">

| Technique | Average window | Tests with at least one working frame |
|---|---|---|
| **ZPS** (Z-powershield): hold A, then Z and R together | 2.74 frames | 84% |
| **DPS** (digital): R pressed all the way | 1.35 frames | 55% |
| **ADT 94**: light press at analog 94, full press on the next frame | 1.16 frames | 73% |
| **ADT 49**: light press at analog 49, full press on the next frame | 1.12 frames | 82% |

For the full write-up, read the [65-page report (PDF, 17 MB)](powershield-report.pdf): the main findings, every chart, and every character's windows laser by laser.

Want to try a press yourself, or check your own replays? See the [powershield simulator](https://swizssbm.github.io/melee-powershield-simulator/) and its [code](https://github.com/swizssbm/melee-powershield-simulator).

Looking for other projectiles, or how often this comes up in real matches? See the [simulation page](https://swizssbm.github.io/melee-powershield-data/), the [real replays page](https://swizssbm.github.io/melee-powershield-data/matches.html) and their [code and data](https://github.com/swizssbm/melee-powershield-data).

## What's here

| File | What it is |
|---|---|
| `ps_window_runner.py` | the script that runs the tests in Dolphin |
| **`data/windows_corrected.csv`** | **the results to use:** one row per character, posture, technique and laser |
| `data/corrections.csv` | the 659 windows that were wrong in the original run, with the old frames, the right frames and why |
| `data/windows_original.csv` | the same table exactly as the run produced it |
| `data/trials_*.csv` | every press the run tried and what happened (two files, split by character) |
| `data/dashback.json`, `data/calib.json` | the dash-back timing for each character, and the trigger settings that read as 49 and 94 |
| `data/dashes_timed_to_the_jump.zip` | simulator results behind chart 27 (not from the Dolphin run, see below) |
| [`powershield-report.pdf`](powershield-report.pdf) | the full report: findings, how it was measured, all the charts, and a page of windows for each character |
| `charts/` | 37 charts, all drawn from the corrected results |
| `chart_scripts/` | the Python scripts that draw them |

There are no game files here. The script needs your own copy of Melee, and you make your own savestates with it.

## Use the corrected results

The original run got 659 of the 18,800 windows wrong. They came to light when a frame-by-frame simulator disagreed with the run.

- **577 windows: stopped too early.** The script stops watching once the front of the laser is 30 units past the defender. Lasers are long, and the tail can still be reflected after that.
- **57 windows: stuck in a jab.** In some ZPS dash-back tests, Marth, Roy, Mewtwo, Zelda and Donkey Kong were still jabbing from holding A when the press came.
- **25 windows: never tried a press that early.** These are ADT presses before the first frame tested.

The fixes add 1,089 working frames and remove 62. All of them were confirmed by playing those presses again in the game.

`ps_window_runner.py` is published as it was used, apart from the settings at the top and one log message. A new run would repeat these mistakes.

## The columns

In the `windows` files:

| Column | Meaning |
|---|---|
| `posture` | `stand`, `crouch`, `dash_forward` or `dash_back` |
| `technique` | `digital` (DPS), `zps`, `adt49` or `adt94` |
| `laser_id`, `height` | the laser, from 1 (highest) to 47 (lowest), and its height above the floor in game units |
| `b_frame`, `ff_frame` | the airborne frames on which Falco presses B and fast falls (blank = no fast fall) |
| `window_frames` | how many press frames work |
| `window` | the same, split where there are gaps: `4+2+1` |
| `frames_O_x` | first to last working frame: `O` works, `x` doesn't |
| `first_laser_frame`, `last_laser_frame` | the first and last press that work |
| `tested_from`, `tested_to` | the range of presses the original run tried |
| `baseline_no_shield` | what the laser does with no press: `hit`, `passed`, or `gone` (stopped by Link's or Young Link's shield, or by Nana) |
| `dash_frame1_on_laser_frame` | dash back only: the laser frame that dash frame 1 lands on |
| `pressed_from` | the action the working presses came out of |
| `off_stage_from_laser_frame` | ignore this one. It was meant to flag characters who ran off the stage, but it was set off by them dropping in before the match starts |
| `corrected` | `yes` if this row was fixed (only in `windows_corrected.csv`) |

**Laser frame 1** is the first frame the laser exists. A press counts from the frame its first shield input lands on, so for ADT that is the light press.

In the `trials` files, `press_laser_frame` is the press and `outcome` is what happened: `reflected`, `blocked`, `hit`, `passed`, `gone`, or `timeout` (nothing happened before the script stopped watching). These are the original logs, so they include the mistakes above. Ten presses appear twice, from when the run was stopped and restarted.

## How the tests work

Nothing in the run is simulated. The script loads a savestate, plays Falco's and the defender's inputs frame by frame, and reads from the game's memory whether the laser was reflected.

- **Setup:** Final Destination, full shield. Falco short hops in place. Standing, crouching and dash-forward tests start from the normal spawn points.
- **Crouch:** down is held from before the laser.
- **Dash forward:** timed so that dash frame 5 lands on laser frame 1. Presses are tested from dash frame 5 on.
- **Dash back:** starts from the middle of the stage, with the laser about 25 units away on dash frame 1. Presses are tested from dash frame 1 on.
- **The 47 heights** are every height a Falco short-hop laser can have on flat ground. Two more timings (B on frame 13 with no fast fall, and B on frame 14 with a fast fall on frame 25) repeat the heights of lasers 35 and 47, so some charts count 49.
- **Yoshi** wasn't tested as the defender, because his shield works differently.

The run took roughly 14 hours, with two copies of Dolphin side by side.

## Run it yourself

You need Windows, [Felk's Dolphin build with Python scripting](https://github.com/Felk/dolphin) (Preview 4 was used here) and an NTSC 1.02 Melee ISO. Keep this Dolphin separate from the one you use for Slippi.

**Dolphin settings**

1. **Controllers:** set Port 1 and Port 2 to *Standard Controller*. The script drives both.
2. **Options → Configuration → General → Speed Limit:** *Unlimited*.
3. **View → Show Log Configuration:** tick *Scripting*. Messages also go to `runner_log.txt`.
4. Untick *Pause on Focus Loss* so it keeps running in the background.

**Steps**

Set `MODE` at the top of the script, then add it with **View → Scripting → Add New Script**. To change modes, remove the script and add it again.

1. **`capture`:** start a stock match on Final Destination with items off, Falco as P1 and the character to test as P2, both human. Keep your hands off the controller until it says *Saved*. Quit, pick the next character and repeat. For Sheik, pick Zelda and hold A while the match loads.
2. **`calibrate`:** checks that the script reads the game correctly. The log has to end with *CALIBRATION PASS*.
3. **`dashback`:** works out the dash-back timing for each character.
4. **`run`:** the full test. You can stop at any time, and `run` picks up where it left off. Results go to `results/` next to `Dolphin.exe`.

To use several Dolphin windows at once, give each its own Dolphin folder with a copy of `states`, `calib.json` and `dashback.json`, and a different `CHARACTERS` list.

## The charts

Height types: very low 4.49 to 7.00, low 7.99 to 9.46, mid 9.94 to 14.00, high 14.99 to 17.50, very high 18.49 to 20.75.

**Windows, counted from the laser**

| Chart | Shows |
|---|---|
| [snap1](charts/snap1_overview.png) | how the four powershields compare |
| [snap2](charts/snap2_height_posture.png) | average window by laser height and posture |
| [snap3](charts/snap3_characters.png) | which characters have the biggest windows |
| [snap4](charts/snap4_gain_marth.png) | who gains most from ZPS, and tall characters against Marth |
| [snap5](charts/snap5_tall_laser_counts.png) | how many laser heights tall characters can ZPS, against Marth's DPS |
| [snap6](charts/snap6_each_height_by_posture.png) | each laser height type, by posture |
| [snap7](charts/snap7_each_posture_by_height.png) | each posture, by laser height type |
| [snap8](charts/snap8_at_least_n_frames.png) | how often you get at least N frames |
| [snap9](charts/snap9_split_windows.png) | windows with gaps in them |
| [snap10](charts/snap10_cheat_sheet.png) | cheat sheet: the best technique in each posture |

**Press timing, counted from Falco's jump** (standing and crouching)

| Chart | Shows |
|---|---|
| [1](charts/jump1_overview.png) | how the four powershields compare |
| [2](charts/jump2_curves.png) | lasers caught on each press frame |
| [3](charts/jump3_zps_gain.png) | what ZPS adds over DPS |
| [4](charts/jump4_breakdown_standing.png), [5](charts/jump5_breakdown_crouching.png) | lasers caught on each press frame, every character |
| [6](charts/jump6_height_types.png) | which laser heights the best press frame catches |
| [7](charts/jump7_height_type_max.png), [8](charts/jump8_height_type_max_characters.png) | most lasers of each height type one press frame catches |
| [9](charts/jump9_fire_frame_max.png), [10](charts/jump10_fire_frame_max_standing.png), [11](charts/jump11_fire_frame_max_crouching.png) | most lasers fired on the same frame that one press frame catches |
| [12](charts/jump12_forgiveness.png), [13](charts/jump13_forgiveness_characters.png) | how forgiving each technique is when your timing is off |
| [14](charts/jump14_blind_spots.png), [15](charts/jump15_blind_spots_standing.png), [16](charts/jump16_blind_spots_crouching.png) | laser timings that can't be powershielded at all |
| [17](charts/jump17_fire_five.png), [18](charts/jump18_fire_five_characters.png) | most lasers one press frame catches, by when Falco fires (5 groups) |
| [19](charts/jump19_fire_halves.png), [20](charts/jump20_fire_halves_characters.png) | the same in two halves |
| [21](charts/jump21_timings_to_learn.png), [22](charts/jump22_timings_to_learn_characters.png) | how many press timings you would need to learn |
| [23](charts/jump23_stand_or_crouch.png), [24](charts/jump24_stand_or_crouch_height_types.png) | stand or crouch? |
| [25](charts/jump25_best_plan.png) | each character's best plan |
| [26](charts/jump26_crouch_low_profile.png) | crouching under some lasers and powershielding the rest |
| [27](charts/jump27_dash_low_profile.png) | dashing under some lasers and powershielding the rest |

**Chart 27 is different.** The Dolphin run timed every dash to the laser, so dashes timed to Falco's jump come from the simulator instead. Its plans were then played in the real game: all 3,381 attempts came out as simulated.

## Redraw the charts

You need Python with `numpy` and `matplotlib`. From this folder, run:

```
python chart_scripts/draw_all.py
```

It takes about a minute and writes all 37 charts to `charts/`. To save them somewhere else, set `PS_OUT` to that folder. To see what the charts looked like before the corrections, set `PS_RESULTS` to `original` (chart 27 always uses the simulator's results for the dashes).

| Script | Draws |
|---|---|
| `snapshot_images.py` | snap1 to snap10 |
| `jump_images.py` | 1 to 25 |
| `jump_hitters.py` | 26 |
| `jump_dash_sim.py` | 27 |

The other files in the folder are shared code, the list of laser heights and the font.

## License

[MIT-0](LICENSE): use, change and share the scripts, data, charts and report however you like, no credit needed. The one exception is the Inter font in `chart_scripts/fonts`, which has its own free license, the [SIL Open Font License 1.1](https://openfontlicense.org).

Not affiliated with Nintendo or HAL Laboratory.
