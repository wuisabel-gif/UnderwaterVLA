#!/usr/bin/env python3
"""
Closed-loop episode in the toy tank: rendered camera frame -> real small-brain executor -> action
-> new frame. Writes a JSON trace plus the frames the model saw, for make_video.py.

  LMSTUDIO_API_URL=http://127.0.0.1:11435/v1 LMSTUDIO_MODEL=qwen2.5vl:7b \
      python video/run_episode.py --out video/out/ep1 --steps 30
"""
import argparse
import io
import base64
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from dual_brain_core import SmallBrain          # noqa: E402
from rov_backend import LEGACY_DIRECTIONS, LEGACY_STATUS, RovBackend, DIRECTIONS  # noqa: E402
from tank_sim import Rov, render_fpv            # noqa: E402

INSTRUCTION = ("Go to the farthest pillar and stop next to it without touching any pillar. "
               "Output the next action strictly in the JSON format shown in the example.")


class NoBackend(RovBackend):
    def execute(self, direction, speed):
        pass

    def stop(self):
        pass


def b64(img):
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode()


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--out", required=True)
    p.add_argument("--steps", type=int, default=30)
    p.add_argument("--size", default="480x360")
    a = p.parse_args(argv)
    size = tuple(int(x) for x in a.size.split("x"))
    os.makedirs(a.out, exist_ok=True)

    brain = SmallBrain(backend=NoBackend(), decision_timeout=120.0)
    rov, steps, outcome = Rov(), [], "max_steps"
    prev = render_fpv(rov, size, seed=0)
    for i in range(a.steps):
        frame = render_fpv(rov, size, seed=i + 1)
        frame.save(os.path.join(a.out, f"fpv_{i:02d}.png"))
        t0 = time.time()
        dec = brain.call_lmstudio_api(b64(prev), INSTRUCTION, None, None, b64(frame))
        latency = time.time() - t0
        pose_before = rov.pose()
        if not isinstance(dec, dict) or "action" not in dec:
            steps.append({"i": i, "pose": pose_before, "invalid": True, "latency": latency})
            outcome = "invalid_answer"
            break
        act = dec["action"]
        direction = LEGACY_DIRECTIONS.get(act.get("direction"), act.get("direction"))
        speed = act.get("speed")
        if direction not in DIRECTIONS:
            direction, speed = "stop", "stop"
        result = rov.apply(direction, speed)
        brain.history.append({"direction": direction, "speed": speed, "step_completed": dec.get("step_completed", True)})
        status = LEGACY_STATUS.get(dec.get("status"), dec.get("status"))
        steps.append({"i": i, "pose": pose_before, "pose_after": rov.pose(), "direction": direction, "speed": speed,
                      "confidence": act.get("confidence"), "reasoning": dec.get("reasoning", ""), "status": status,
                      "result": result, "latency": latency, "goal_distance": round(rov.goal_distance(), 2)})
        print(f"{i:2d} {direction:10s} {str(speed):6s} {result:9s} dist {rov.goal_distance():4.2f} {latency:4.1f}s  {dec.get('reasoning', '')[:70]}")
        prev = frame
        if result == "collision":
            outcome = "collision"
            break
        if status == "done":
            outcome = "done_near_goal" if rov.goal_distance() <= 1.0 else "done_far_from_goal"
            break
    summary = {"outcome": outcome, "steps": len(steps), "final_goal_distance": round(rov.goal_distance(), 2),
               "mean_latency": round(sum(s["latency"] for s in steps) / max(1, len(steps)), 2),
               "model": brain.LMSTUDIO_MODEL, "instruction": INSTRUCTION, "frame_size": a.size}
    with open(os.path.join(a.out, "trace.json"), "w", encoding="utf-8") as f:
        json.dump({"summary": summary, "steps": steps}, f, ensure_ascii=False, indent=1)
    print("SUMMARY", json.dumps(summary))
    return 0


if __name__ == "__main__":
    sys.exit(main())
