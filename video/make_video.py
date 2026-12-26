#!/usr/bin/env python3
"""
Build the explainer video: narrated scenes drawn with PIL, a closed-loop tank episode replayed
from a trace made by run_episode.py, encoded with ffmpeg. macOS only (uses `say` for narration).

  python video/run_episode.py --out video/out/demo        # needs a running executor model
  python video/make_video.py --trace video/out/demo/trace.json --out video/out/underwater_vla_explainer.mp4
"""
import argparse
import json
import math
import os
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_music  # noqa: E402
from tank_sim import Rov, render_fpv, render_map  # noqa: E402

W, H, FPS = 1920, 1080, 30
BG, PANEL, LINE = (8, 20, 32), (16, 38, 58), (40, 72, 98)
INK, DIM = (232, 240, 245), (140, 168, 184)
YEL, TEAL, RED, GRN = (255, 214, 90), (96, 204, 196), (240, 104, 92), (112, 220, 144)
VOICE, RATE = "Samantha", 172
MUSIC_DB = -4  # level of the background tune before it is ducked under speech

_fonts = {}


def font(kind, size):
    paths = {"r": ("/System/Library/Fonts/Avenir Next.ttc", 7), "m": ("/System/Library/Fonts/Avenir Next.ttc", 5),
             "b": ("/System/Library/Fonts/Avenir Next.ttc", 2), "h": ("/System/Library/Fonts/Avenir Next.ttc", 0),
             "mono": ("/System/Library/Fonts/Menlo.ttc", 0), "monob": ("/System/Library/Fonts/Menlo.ttc", 1)}
    if (kind, size) not in _fonts:
        p, i = paths[kind]
        _fonts[(kind, size)] = ImageFont.truetype(p, size, index=i)
    return _fonts[(kind, size)]


def clamp(x):
    return max(0.0, min(1.0, x))


def ease(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def appear(t, start, dur=0.5):
    return ease((t - start) / dur)


def mix(c, a, bg=BG):
    return tuple(int(bg[i] + (c[i] - bg[i]) * clamp(a)) for i in range(3))


def wrap(s, f, width):
    out, line = [], ""
    for word in s.split():
        trial = (line + " " + word).strip()
        if f.getlength(trial) <= width:
            line = trial
        else:
            if line:
                out.append(line)
            line = word
    if line:
        out.append(line)
    return out


def text(d, xy, s, f, fill=INK, a=1.0, bg=BG, anchor="la"):
    if a > 0.01:
        d.text(xy, s, font=f, fill=mix(fill, a, bg), anchor=anchor)


def panel(d, box, a=1.0, fill=PANEL, outline=LINE, r=18):
    if a > 0.01:
        d.rounded_rectangle(box, r, fill=mix(fill, a), outline=mix(outline, a), width=2)


def arrow(d, p0, p1, a=1.0, color=DIM, width=4):
    if a <= 0.01:
        return
    c = mix(color, a)
    d.line([p0, p1], fill=c, width=width)
    ang = math.atan2(p1[1] - p0[1], p1[0] - p0[0])
    for da in (2.6, -2.6):
        d.line([p1, (p1[0] + 18 * math.cos(ang + da), p1[1] + 18 * math.sin(ang + da))], fill=c, width=width)


def tick(d, x, y, a=1.0, color=GRN, s=14):
    if a > 0.01:
        d.line([(x, y), (x + s * 0.4, y + s * 0.45), (x + s, y - s * 0.5)], fill=mix(color, a), width=5)


def ring(d, x, y, a=1.0, color=DIM, s=14):
    if a > 0.01:
        d.ellipse([x, y - s * 0.6, x + s, y + s * 0.4], outline=mix(color, a), width=3)


def cross(d, x, y, a=1.0, color=RED, s=13):
    if a > 0.01:
        d.line([(x, y - s / 2), (x + s, y + s / 2)], fill=mix(color, a), width=5)
        d.line([(x, y + s / 2), (x + s, y - s / 2)], fill=mix(color, a), width=5)


def heading(d, t, title, sub=None):
    text(d, (110, 78), title, font("h", 60), INK, appear(t, 0.1))
    if sub:
        text(d, (112, 158), sub, font("r", 32), DIM, appear(t, 0.4))


# --------------------------------------------------------------------------- scenes

def s_hook(img, d, t, T, ctx):
    split = T * 0.66
    a = 1 - appear(t, split, 0.6)
    if a > 0.01:
        panel(d, (110, 150, 1130, 760), a, fill=(6, 12, 18))
        for i, c in enumerate(((240, 96, 86), (250, 190, 60), (60, 200, 80))):
            d.ellipse([140 + i * 34, 176, 160 + i * 34, 196], fill=mix(c, a))
        lines = [("$ python dual_brain_oop.py", INK), ("screenshot saved: FIG/2025-09-11_21-31-02.png", DIM),
                 ("task plan: 4 steps", DIM), ('decision: {"direction": "forward", "speed": "medium"}', TEAL),
                 ("Simulated ROV forward, speed: 200", YEL), ("Finished executing?  [press Enter]", RED)]
        for i, (s, c) in enumerate(lines):
            st = 0.4 + i * (split - 1.6) / len(lines)
            n = int(clamp((t - st) / 0.7) * len(s))
            text(d, (150, 250 + i * 74), s[:n], font("mono", 29), c, a, bg=(6, 12, 18))
        notes = [("screenshots the desktop", 1), ("prints the move, sends nothing", 4), ("waits for a keypress every step", 5)]
        for s, i in notes:
            st = 0.9 + i * (split - 1.6) / len(lines)
            aa = appear(t, st) * a
            arrow(d, (1370, 268 + i * 74), (1160, 268 + i * 74), aa, YEL)
            text(d, (1392, 250 + i * 74), s, font("m", 30), YEL, aa)
        text(d, (112, 800), "The code released with the paper (output translated from Chinese).", font("r", 28), DIM, a * appear(t, 0.5))
    b = appear(t, split + 0.3, 0.7)
    text(d, (W / 2, 430), "UnderwaterVLA", font("h", 132), INK, b, anchor="mm")
    text(d, (W / 2, 560), "from a demo to a system you can test", font("r", 50), YEL, appear(t, split + 0.8), anchor="mm")


def s_idea(img, d, t, T, ctx):
    heading(d, t, "The idea", "A camera frame and a sentence go in. One move comes out.")
    y, bw, bh = 560, 360, 200
    xs = [110, 560, 1010, 1460]
    names = [("Camera frame", "what the vehicle sees"), ("Small brain", "on the vehicle, every step"),
             ("Controller", "turns a move into thrust"), ("Thrusters", "")]
    for i, (n, s) in enumerate(names):
        a = appear(t, 1.2 + i * T * 0.13)
        panel(d, (xs[i], y, xs[i] + bw, y + bh), a, outline=YEL if i == 1 else LINE)
        text(d, (xs[i] + bw / 2, y + 70), n, font("b", 40), INK, a, PANEL, "mm")
        text(d, (xs[i] + bw / 2, y + 130), s, font("r", 26), DIM, a, PANEL, "mm")
        if i < 3:
            arrow(d, (xs[i] + bw + 14, y + bh / 2), (xs[i + 1] - 14, y + bh / 2), appear(t, 1.5 + i * T * 0.13))
    a = appear(t, 1.2)
    if a > 0.5:
        img.paste(ctx["thumb"], (xs[0] + 60, y + 220))
        d.rectangle([xs[0] + 60, y + 220, xs[0] + 300, y + 400], outline=LINE, width=2)
    a = appear(t, T * 0.34)
    panel(d, (xs[1] - 60, 250, xs[1] + bw + 60, 420), a, outline=TEAL)
    text(d, (xs[1] + bw / 2, 305), "Big brain", font("b", 40), INK, a, PANEL, "mm")
    text(d, (xs[1] + bw / 2, 365), "in the cloud, plans once", font("r", 26), DIM, a, PANEL, "mm")
    arrow(d, (xs[1] + bw / 2, 432), (xs[1] + bw / 2, y - 14), appear(t, T * 0.4), TEAL)
    text(d, (xs[1] + bw / 2 + 24, 470), "task plan", font("m", 26), TEAL, appear(t, T * 0.4))
    a = appear(t, T * 0.2)
    panel(d, (110, 290, 470, 400), a)
    text(d, (290, 345), '"go to the farthest pillar"', font("m", 27), YEL, a, PANEL, "mm")
    arrow(d, (480, 380), (xs[1] - 14, y + 30), a)
    a = appear(t, T * 0.62)
    panel(d, (xs[1] - 40, y + 240, xs[2] + bw - 60, y + 320), a, fill=(6, 12, 18))
    text(d, (xs[1] - 10, y + 264), '{"direction": "forward", "speed": "medium"}', font("mono", 28), TEAL, a, (6, 12, 18))


def _rows(d, t, T, x, y0, rows, draw_mark, start, width, step=86, size=34):
    for i, row in enumerate(rows):
        a = appear(t, start + i * (T * 0.5) / max(1, len(rows)))
        panel(d, (x, y0 + i * step, x + width, y0 + i * step + step - 16), a)
        draw_mark(d, x + 28, y0 + i * step + (step - 16) / 2, a)
        text(d, (x + 70, y0 + i * step + (step - 16) / 2), row, font("m", size), INK, a, PANEL, "lm")


def s_built(img, d, t, T, ctx):
    heading(d, t, "What changed, and what I found")
    text(d, (110, 220), "Before  /  now", font("b", 36), TEAL, appear(t, 0.6))
    rows = [("desktop screenshot", "camera or video stream"), ("press Enter after every move", "runs unattended"),
            ("prints the move", "drives the ArduSub autopilot")]
    for i, (b, n) in enumerate(rows):
        a = appear(t, 0.9 + i * T * 0.09)
        panel(d, (110, 290 + i * 150, 900, 290 + i * 150 + 126), a)
        text(d, (140, 326 + i * 150), b, font("r", 30), DIM, a, PANEL, "lm")
        arrow(d, (150, 376 + i * 150), (200, 376 + i * 150), a, YEL)
        text(d, (222, 376 + i * 150), n, font("b", 36), INK, a, PANEL, "lm")
    text(d, (1000, 220), "Faults no reading of the paper would show", font("b", 36), RED, appear(t, T * 0.38))
    faults = ["Forward thrust sent to the vertical thrusters", "Safety check stopped the vehicle at the surface",
              "Config file did not parse", "Controller reached about 1/6 of commanded speed"]
    _rows(d, t, T, 1000, 290, faults, cross, T * 0.42, 810, step=112, size=31)


def s_demo(img, d, t, T, ctx):
    tr = ctx["trace"]
    steps = [s for s in tr["steps"] if not s.get("invalid")]
    text(d, (110, 52), "Closed loop: toy tank simulation, real model on a Jetson AGX Orin", font("b", 40), INK, appear(t, 0.1))
    intro, hold = 1.2, 7.0
    per = (T - intro - hold) / len(steps)
    k = int(clamp((t - intro) / (T - intro - hold)) * len(steps))
    k = min(k, len(steps) - 1)
    s = steps[k]
    u = clamp((t - intro - k * per) / per) if t >= intro else 0.0
    move = ease((u - 0.42) / 0.5)
    p0, p1 = s["pose"], s["pose_after"]
    rov = Rov(p0[0] + (p1[0] - p0[0]) * move, p0[1] + (p1[1] - p0[1]) * move, p0[2] + (p1[2] - p0[2]) * move)
    trail = [(x["pose"][0], x["pose"][1]) for x in steps[:k + 1]] + [(rov.x, rov.y)]
    fpv = render_fpv(rov, (480, 360), seed=k + 1).resize((1120, 840), Image.LANCZOS)
    img.paste(fpv, (110, 120))
    d.rectangle([110, 120, 1230, 960], outline=LINE, width=3)
    text(d, (130, 136), "what the model sees", font("m", 26), INK, 1, (16, 78, 124))
    mp = render_map(rov, trail, (300, 460), collided=(s["result"] == "collision" and move > 0.9)).resize((390, 598), Image.LANCZOS)
    img.paste(mp, (1420, 120))
    text(d, (1420, 726), "top view (the model never sees this)", font("r", 22), DIM)
    # decision card
    panel(d, (1270, 770, 1810, 960), 1)
    text(d, (1296, 792), f"step {k + 1} of {len(steps)}", font("m", 26), DIM, 1, PANEL)
    if u < 0.42 and t >= intro:
        dots = "." * (1 + int(u * 12) % 3)
        text(d, (1296, 836), "thinking" + dots, font("b", 44), YEL, 1, PANEL)
        text(d, (1296, 900), f"{s['latency']:.1f} s on the Jetson", font("r", 28), DIM, 1, PANEL)
    else:
        col = RED if s["result"] == "collision" else (GRN if s.get("status") == "done" else TEAL)
        label = s["direction"].replace("_", " ") + ("" if s["direction"] == "stop" else "  ·  " + str(s["speed"]))
        text(d, (1296, 836), label, font("b", 46), col, 1, PANEL)
        note = {"collision": "touched a pillar", "wall": "blocked by the wall"}.get(s["result"], f"{s['goal_distance']:.1f} m from the goal")
        text(d, (1296, 902), note, font("r", 28), DIM, 1, PANEL)
    end = appear(t, T - hold + 0.4, 0.6)
    if end > 0.01:                                  # verdict, held over the final frame
        sm, eps = tr["summary"], ctx.get("episodes", [])
        ok = sm["outcome"] == "done_near_goal"
        d.rounded_rectangle([250, 380, 1090, 640], 22, fill=mix((6, 12, 18), end, (16, 78, 124)), outline=mix(GRN if ok else RED, end, (16, 78, 124)), width=4)
        text(d, (670, 440), "model reports: task complete", font("b", 44), INK, end, (6, 12, 18), "mm")
        text(d, (670, 512), f"{sm['final_goal_distance']:.1f} m from the far pillar", font("h", 54), GRN if ok else RED, end, (6, 12, 18), "mm")
        if eps:
            n_ok = sum(1 for e in eps if e["outcome"] == "done_near_goal")
            text(d, (670, 588), f"{n_ok} of {len(eps)} runs reached the goal", font("m", 34), DIM, end, (6, 12, 18), "mm")
    # the model's own stated reasoning, over the bottom of the camera view
    reason = (s.get("reasoning") or "").strip()
    if reason and t >= intro:
        f = font("r", 27)
        lines = wrap('model: "' + reason + '"', f, 1070)[:2]
        d.rectangle([113, 958 - 20 - len(lines) * 38, 1227, 957], fill=(4, 14, 22))
        for i, ln in enumerate(lines):
            d.text((134, 958 - 10 - (len(lines) - i) * 38), ln, font=f, fill=INK)


def s_jetson(img, d, t, T, ctx):
    heading(d, t, "Can it run on the vehicle?", "Seconds per decision, same model, three computers.")
    bars = [("RTX 4090 desktop, 7B", 0.9, DIM), ("Jetson AGX Orin, 3B", 1.5, TEAL), ("Jetson AGX Orin, 7B", 3.5, YEL), ("8 GB laptop, 7B", 352, RED)]
    x0, scale = 560, 150
    for i, (n, v, c) in enumerate(bars):
        a = appear(t, 0.9 + i * T * 0.1)
        if a <= 0.01:
            continue
        y = 270 + i * 96
        text(d, (x0 - 24, y + 30), n, font("m", 30), INK, a, anchor="rm")
        w = min(v * scale, 760) * ease((t - 1.0 - i * T * 0.1) / 0.8)
        d.rounded_rectangle([x0, y, x0 + max(4, w), y + 60], 8, fill=mix(c, a))
        if v > 5:
            for k in range(3):
                d.line([(x0 + 660 + k * 26, y - 6), (x0 + 640 + k * 26, y + 66)], fill=BG, width=8)
        text(d, (x0 + max(4, w) + 20, y + 30), f"{v:g} s", font("b", 34), c, a, anchor="lm")
    text(d, (110, 690), "20 minute soak on the Jetson, 7B", font("b", 36), TEAL, appear(t, T * 0.36))
    stats = ["319 decisions, 319 valid answers", "3.4 to 3.9 s per decision, no drift", "64 °C at the chip, about 40 W",
             "network unplugged: planner fails, executor keeps going"]
    text(d, (110, 940), "Timings use 320x240 frames. The tank demo used larger 480x360 frames and took about 9 s per decision.",
         font("r", 24), DIM, appear(t, T * 0.8))
    for i, s in enumerate(stats):
        a = appear(t, T * 0.40 + i * T * 0.11)
        x, y = 110 + (i % 2) * 880, 760 + (i // 2) * 84
        tick(d, x, y + 22, a)
        text(d, (x + 44, y + 20), s, font("m", 31), INK, a, anchor="lm")


def _card(d, t, st, box, title, bars, vmax, note):
    a = appear(t, st)
    if a <= 0.01:
        return
    panel(d, box, a)
    x0, y0, x1, y1 = box
    text(d, (x0 + 30, y0 + 24), title, font("b", 33), INK, a, PANEL)
    bw = (x1 - x0 - 60) / len(bars)
    for i, (lab, v, c) in enumerate(bars):
        bx = x0 + 30 + i * bw
        h = 150 * (v / vmax) * ease((t - st - 0.3) / 0.7)
        d.rounded_rectangle([bx + 10, y1 - 96 - max(3, h), bx + bw - 30, y1 - 96], 6, fill=mix(c, a))
        text(d, (bx + (bw - 20) / 2, y1 - 104 - max(3, h)), f"{v:.2f}".rstrip("0").rstrip(".") if v else "0", font("b", 28), c, a, PANEL, "mb")
        text(d, (bx + (bw - 20) / 2, y1 - 68), lab, font("r", 23), DIM, a, PANEL, "mm")
    text(d, (x0 + 30, y1 - 38), note, font("r", 22), DIM, a, PANEL)


def s_findings(img, d, t, T, ctx):
    heading(d, t, "Questions the paper did not ask")
    a = appear(t, 0.5)
    d.rounded_rectangle([110, 168, 1010, 222], 10, fill=mix((70, 52, 16), a), outline=mix(YEL, a), width=2)
    text(d, (132, 195), "drawn frames, 11 decisions: pipeline validation, not proof", font("m", 27), YEL, a, (70, 52, 16), "lm")
    g = T * 0.19
    _card(d, t, 1.0, (110, 250, 940, 590), "No plan: the model thrashes", [("with a plan", 0.10, TEAL), ("no plan", 0.60, RED)], 0.7, "share of moves that undo the previous one")
    _card(d, t, 1.0 + g, (980, 250, 1810, 590), "A generic plan did as well", [("real plan", 0.27, TEAL), ("generic plan", 0.50, YEL)], 0.7, "agreement with the logged run")
    _card(d, t, 1.0 + 2 * g, (110, 620, 940, 960), "Memory: a little helps, a lot hurts", [("0", 0.20, DIM), ("3", 0.0, GRN), ("5", 0.0, GRN), ("10 moves", 0.22, RED)], 0.7, "thrashing by length of move history")
    _card(d, t, 1.0 + 3 * g, (980, 620, 1810, 960), "Confidence tells you nothing", [("says 0.7 to 0.9", 0.50, TEAL), ("says 0.9+", 0.22, RED)], 0.7, "agreement by the model's own confidence")


def s_limits(img, d, t, T, ctx):
    heading(d, t, "What this shows, and what it does not")
    text(d, (110, 210), "Shown", font("b", 40), GRN, appear(t, 0.5))
    _rows(d, t, T * 0.9, 110, 280, ["The loop runs with nobody at the keyboard", "Autopilot commands checked on every code change",
                                    "The model runs on the vehicle's own computer", "It keeps working with the network cut"], tick, 0.8, 820, step=104, size=30)
    text(d, (990, 210), "Not yet", font("b", 40), YEL, appear(t, T * 0.42))
    _rows(d, t, T * 0.9, 990, 280, ["Real camera frames", "A physics simulator", "The flight controller on the bench", "Water"],
          lambda dd, x, y, a: ring(dd, x, y, a, YEL), T * 0.46, 820, step=104, size=30)
    a = appear(t, T * 0.78)
    text(d, (W / 2, 800), "One run with a real camera turns every drawn-frame result into a real one.", font("m", 36), INK, a, anchor="mm")


def s_outro(img, d, t, T, ctx):
    text(d, (W / 2, 330), "It is all public", font("h", 96), INK, appear(t, 0.1), anchor="mm")
    text(d, (W / 2, 470), "github.com/wuisabel-gif/UnderwaterVLA", font("mono", 52), YEL, appear(t, 0.6), anchor="mm")
    text(d, (W / 2, 570), "code  ·  tests  ·  open questions  ·  results", font("r", 36), DIM, appear(t, 1.0), anchor="mm")
    a = appear(t, 1.6)
    text(d, (W / 2, 720), "Built on: UnderwaterVLA, Wang et al., arXiv:2509.22441", font("m", 32), TEAL, a, anchor="mm")
    text(d, (W / 2, 776), "Independent continuation. Not affiliated with or endorsed by the paper's authors.", font("r", 28), DIM, a, anchor="mm")


def scenes(demo_lines):
    return [
        ("hook", s_hook, [
            "This is the code released with a paper on steering an underwater robot with a language model.",
            "It takes a screenshot of the desktop, prints each move instead of sending it, and waits for someone to press Enter.",
            "Over two months I turned it into something you can run and test."]),
        ("idea", s_idea, [
            "The idea is simple.",
            "Give a vision language model a camera frame and a sentence, such as: go to the farthest pillar.",
            "A big model in the cloud plans once.",
            "A small model on the vehicle picks one move at every step, and a controller turns that move into thrust."]),
        ("built", s_built, [
            "I swapped the screenshot for a real camera source, removed the keypress, and connected the loop to ArduSub, the autopilot real underwater vehicles use.",
            "That exposed faults the paper could not show.",
            "Forward thrust went to the vertical thrusters.",
            "A safety check stopped the vehicle at the surface, so it could never dive.",
            "And the controller delivered about a sixth of the speed it was asked for."]),
        ("demo", s_demo, demo_lines),
        ("jetson", s_jetson, [
            "Can the model run on the vehicle itself?",
            ("On a Jetson Orin, the 7B model takes three and a half seconds per decision. The smaller 3B takes one and a half.",
             "On a Jetson Orin, the seven B model takes three and a half seconds per decision. The smaller three B takes one and a half."),
            ("Over a twenty minute soak, 319 decisions, the timing never drifted and the chip stayed at 64 degrees.",
             "Over a twenty minute soak, three hundred and nineteen decisions, the timing never drifted and the chip stayed at sixty four degrees."),
            "With the network unplugged, the cloud planner fails and the vehicle's own model keeps going."]),
        ("findings", s_findings, [
            "I also asked questions the paper did not.",
            "Without a plan, the model thrashes back and forth.",
            "But a generic plan with no task detail did as well as the real one.",
            "A short memory of past moves stops the thrashing. A long one brings it back.",
            "And the model's own confidence score tells you nothing."]),
        ("limits", s_limits, [
            "Now the limits.",
            "Those findings come from drawn frames and eleven decisions. They show the pipeline works. They do not prove the method.",
            "Nothing here has been in the water.",
            "One run with a real camera turns each of them into a real result, using the same commands."]),
        ("outro", s_outro, [
            "The code, the tests, and the open questions are all public.",
            "The link is in the description."]),
    ]


class Recorder:
    """Stands in for an Image and its ImageDraw, noting each call instead of drawing it."""

    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        return lambda *args, **kw: self.calls.append((name, repr(args), repr(kw)))


def run(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def duration(path):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path]))


def caption_at(sents, durs, t, lead=0.35):
    acc = lead
    for (cap, _), dsec in zip(sents, durs):
        if acc <= t < acc + dsec:
            return cap
        acc += dsec
    return None


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--trace", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--demo-narration", help="JSON file with a list of sentences for the demo scene")
    p.add_argument("--only", help="render only this scene id (for previews)")
    p.add_argument("--voice", help="JSON {scene: [{caption, wav}]} of recorded lines to use instead of `say`; it sets captions and timing")
    p.add_argument("--assemble", action="store_true", help="join scenes already rendered with --only instead of drawing them")
    p.add_argument("--music", action="store_true", help="put a quiet original tune (make_music.py) under the narration")
    p.add_argument("--stills", help="directory to write one still per scene instead of a video")
    a = p.parse_args(argv)
    work = os.path.join(os.path.dirname(os.path.abspath(a.out)), "work")
    os.makedirs(work, exist_ok=True)
    trace = json.load(open(a.trace, encoding="utf-8"))
    demo_lines = [tuple(x) if isinstance(x, list) else x for x in json.load(open(a.demo_narration, encoding="utf-8"))] if a.demo_narration else [
        "Here is the loop running closed in a toy tank.", "The model is real and runs on a Jetson Orin."]
    eps = []
    for name in sorted(os.listdir(os.path.dirname(os.path.dirname(os.path.abspath(a.trace))))):
        tp = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(a.trace))), name, "trace.json")
        if name.startswith("ep") and os.path.exists(tp):
            eps.append(json.load(open(tp, encoding="utf-8"))["summary"])
    ctx = {"episodes": eps, "trace": trace, "thumb": render_fpv(Rov(), (480, 360)).resize((240, 180), Image.LANCZOS)}
    bg = Image.new("RGB", (W, H), BG)
    gd = ImageDraw.Draw(bg)
    for y in range(H):
        gd.line([(0, y), (W, y)], fill=mix((12, 34, 52), y / H))

    voice = json.load(open(a.voice, encoding="utf-8")) if a.voice else None
    plan, srt, clock = [], [], 0.0
    for sid, fn, sents in scenes(demo_lines):
        if a.only and sid != a.only:
            continue
        sents = [s if isinstance(s, tuple) else (s, s) for s in sents]
        durs, parts = [], []
        if voice:
            sents = [(ln["caption"], None) for ln in voice[sid]]
            parts = [os.path.join(os.path.dirname(os.path.abspath(a.voice)), ln["wav"]) for ln in voice[sid]]
            durs = [duration(w) + 0.30 for w in parts]
        for i, (_, spoken) in enumerate([] if voice else sents):
            aiff = os.path.join(work, f"{sid}_{i}.aiff")
            run(["say", "-v", VOICE, "-r", str(RATE), "-o", aiff, spoken])
            durs.append(duration(aiff) + 0.28)
            parts.append(aiff)
        T = 0.35 + sum(durs) + 1.0
        wav = os.path.join(work, f"{sid}.wav")
        inputs, filt = [], []
        for i, part in enumerate(parts):
            inputs += ["-i", part]
            filt.append(f"[{i}:a]aresample=48000,apad=whole_dur={durs[i]:.3f}[a{i}]")
        chain = "".join(f"[a{i}]" for i in range(len(parts)))
        fc = ";".join(filt) + f";{chain}concat=n={len(parts)}:v=0:a=1,adelay=350:all=1,apad=whole_dur={T:.3f}[out]"
        run(["ffmpeg", "-y", *inputs, "-filter_complex", fc, "-map", "[out]", "-t", f"{T:.3f}", "-ac", "2", wav])
        acc = clock + 0.35
        for (cap, _), dsec in zip(sents, durs):
            srt.append((acc, acc + dsec - 0.1, cap))
            acc += dsec
        plan.append((sid, fn, sents, durs, T, wav))
        clock += T

    def frame(fn, sents, durs, t, T):
        img = bg.copy()
        d = ImageDraw.Draw(img)
        fn(img, d, t, T, ctx)
        cap = caption_at(sents, durs, t)
        if cap:
            f = font("m", 34)
            lines = wrap(cap, f, 1500)
            y0 = H - 44 - len(lines) * 46
            d.rounded_rectangle([W / 2 - 800, y0 - 14, W / 2 + 800, H - 30], 14, fill=(0, 0, 0))
            for i, ln in enumerate(lines):
                d.text((W / 2, y0 + i * 46 + 18), ln, font=f, fill=INK, anchor="mm")
        fade = min(appear(t, 0, 0.35), 1 - appear(t, T - 0.35, 0.35))
        if fade < 0.999:
            img = Image.blend(Image.new("RGB", (W, H), BG), img, fade)
        return img

    def signature(fn, sents, durs, t, T):
        """Everything a scene would draw at time t, without rasterising it."""
        rec = Recorder()
        fn(rec, rec, t, T, ctx)
        return rec.calls, caption_at(sents, durs, t)

    if a.stills:
        os.makedirs(a.stills, exist_ok=True)
        for sid, fn, sents, durs, T, _ in plan:
            for tag, frac in (("a", 0.5), ("b", 0.93)):
                frame(fn, sents, durs, T * frac, T).save(os.path.join(a.stills, f"{sid}_{tag}.png"))
        print("stills written:", a.stills)
        return 0

    for sid, fn, sents, durs, T, _ in [] if a.assemble else plan:
        # One file per scene, so a change to one line only re-renders that scene.
        # Skipping redraws of unchanged frames is what makes this quick: most scenes are static once built.
        enc = subprocess.Popen(["ffmpeg", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                                "-c:v", "h264_videotoolbox", "-b:v", "8M", "-pix_fmt", "yuv420p", os.path.join(work, f"{sid}.mp4")],
                               stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        last, buf, drawn = None, None, 0
        n = int(round(T * FPS))
        for i in range(n):
            t = i / FPS
            fading = t < 0.4 or t > T - 0.4
            key = None if fading or fn is s_demo else signature(fn, sents, durs, t, T)
            if key is None or key != last:
                buf, drawn = frame(fn, sents, durs, t, T).tobytes(), drawn + 1
            last = key
            enc.stdin.write(buf)
        enc.stdin.close()
        if enc.wait():
            raise RuntimeError(f"ffmpeg failed on scene {sid}")
        print(f"scene {sid}: {T:.1f}s, drew {drawn} of {n} frames", flush=True)
    if a.only:
        return 0
    silent = os.path.join(work, "silent.mp4")
    with open(os.path.join(work, "video.txt"), "w") as f:
        for sid, *_ in plan:
            f.write(f"file '{os.path.join(work, sid)}.mp4'\n")
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", os.path.join(work, "video.txt"), "-c", "copy", silent])
    lst = os.path.join(work, "audio.txt")
    with open(lst, "w") as f:
        for *_, wav in plan:
            f.write(f"file '{wav}'\n")
    audio = os.path.join(work, "narration.wav")
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", audio])
    if a.music:
        tune, mixed = os.path.join(work, "music.wav"), os.path.join(work, "mixed.wav")
        make_music.main([str(duration(audio)), tune])
        # dip the tune where speech lives, then duck it further while someone is talking
        run(["ffmpeg", "-y", "-i", audio, "-i", tune, "-filter_complex",
             f"[0:a]asplit[v][key];[1:a]equalizer=f=2000:t=q:w=0.8:g=-5,volume={MUSIC_DB}dB[m];"
             "[m][key]sidechaincompress=threshold=0.02:ratio=2.5:attack=80:release=900[bed];"
             "[v][bed]amix=inputs=2:normalize=0,alimiter=limit=0.89:level=0[out]", "-map", "[out]", mixed])
        audio = mixed
    run(["ffmpeg", "-y", "-i", silent, "-i", audio, "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", a.out])

    def ts(x):
        ms = round(x * 1000)  # round first, so 25.9996 becomes 26,000 and not 25,000
        return "%02d:%02d:%02d,%03d" % (ms // 3600000, ms // 60000 % 60, ms // 1000 % 60, ms % 1000)
    with open(os.path.splitext(a.out)[0] + ".srt", "w", encoding="utf-8") as f:
        for i, (s0, s1, cap) in enumerate(srt, 1):
            f.write(f"{i}\n{ts(s0)} --> {ts(s1)}\n{cap}\n\n")
    print(f"wrote {a.out} ({clock:.1f}s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
