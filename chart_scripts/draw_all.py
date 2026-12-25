"""Draws all 37 charts into charts/ (or the folder in PS_OUT). Needs numpy and matplotlib. Takes about a minute."""
import pathlib, subprocess, sys
HERE = pathlib.Path(__file__).resolve().parent
runs = [(s, subprocess.Popen([sys.executable, s], cwd=HERE)) for s in ("snapshot_images.py", "jump_images.py", "jump_hitters.py", "jump_dash_sim.py")]
failed = [s for s, p in runs if p.wait()]
sys.exit("Failed: " + ", ".join(failed) if failed else print("All charts drawn."))
