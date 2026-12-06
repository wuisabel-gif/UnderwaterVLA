"""Offline check: full DualBrainController loop with no internet. The cloud planner must fail
cleanly and the local executor must still act. Static frame source, print-only backend."""
import glob, sys, time, urllib.request
sys.path.insert(0, "/work")
from PIL import Image
from image_source import ImageSource
from rov_backend import SimulatedBackend
from dual_brain_oop import DualBrainController

try:
    urllib.request.urlopen("https://github.com", timeout=5)
    print("INTERNET: reachable (test invalid)")
except Exception as e:
    print("INTERNET: unreachable, as intended:", type(e).__name__)


class Frames(ImageSource):
    def __init__(self):
        self.files, self.i = sorted(glob.glob("/work/FIG_synthetic/*.png")), 0
    def capture(self):
        img = Image.open(self.files[self.i % len(self.files)]).convert("RGB"); self.i += 1
        return img


class Rov:
    def __init__(self): self.moves = []
    def move(self, d, s, t): self.moves.append(d)
    def stop(self): self.moves.append("stop")

rov = Rov()
backend = SimulatedBackend(rov=rov, total_time=0.2, control_frequency=10, sleep=lambda s: None)
ctl = DualBrainController(backend=backend, image_source=Frames(), settle_time=0, max_steps=5,
                          use_planner=True, min_confidence=0.0, decision_timeout=120)
ctl.small_brain.frame_gap = 0
t = time.time()
done = ctl.run_task(ctl.big_brain.preset_instructions["exp1"])
print(f"OFFLINE RESULT: done={done} actions={len(ctl.small_brain.history)} "
      f"history={[h['direction'] for h in ctl.small_brain.history]} wall={time.time()-t:.1f}s")
