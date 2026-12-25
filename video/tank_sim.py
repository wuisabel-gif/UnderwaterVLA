"""
Toy tank simulator for the explainer video and for closed-loop smoke tests.

A flat tank with three vertical pillars, an ROV with a pose (x, y, heading), a rendered
first-person camera view and a top-down map. Kinematics are deliberately simple step sizes per
action: this is NOT a hydrodynamic model (see sim_horizon.py and issue #26 for that). Its job is
to close the loop: frame -> executor -> action -> new frame.
"""
import math
import random

from PIL import Image, ImageDraw

TANK = (-3.0, 3.0, 0.0, 10.0)             # x_min, x_max, y_min, y_max (metres)
PILLARS = [(-1.3, 3.4), (0.35, 5.6), (1.5, 8.6)]   # near-left, middle (obstacle), far-right (goal)
GOAL = 2
PILLAR_R = 0.16
ROV_R = 0.25
FOV = math.radians(80)
CAM_H, PILLAR_TOP = 0.6, 2.2              # camera height above floor, pillar height

FORWARD_STEP = {"low": 0.25, "medium": 0.5, "high": 0.9}       # metres per action
STRAFE_STEP = {"low": 0.15, "medium": 0.3, "high": 0.5}
TURN_STEP = {"low": 10, "medium": 20, "high": 35}              # degrees per action

WATER_TOP, WATER_BOTTOM = (16, 78, 124), (30, 118, 150)
FLOOR, PILLAR, PILLAR_EDGE = (58, 92, 96), (214, 200, 160), (120, 110, 88)


class Rov:
    def __init__(self, x=0.0, y=0.6, heading_deg=0.0):
        self.x, self.y, self.th = x, y, math.radians(heading_deg)   # th = 0 faces +y, positive = right

    def pose(self):
        return (round(self.x, 3), round(self.y, 3), round(math.degrees(self.th), 1))

    def apply(self, direction, speed):
        """Apply one discrete action. Returns 'ok', 'wall' or 'collision'."""
        s = speed if speed in FORWARD_STEP else "low"
        dx = dy = 0.0
        if direction in ("forward", "backward"):
            d = FORWARD_STEP[s] * (1 if direction == "forward" else -1)
            dx, dy = d * math.sin(self.th), d * math.cos(self.th)
        elif direction in ("left", "right"):
            d = STRAFE_STEP[s] * (1 if direction == "right" else -1)
            dx, dy = d * math.cos(self.th), -d * math.sin(self.th)
        elif direction in ("turn_left", "turn_right"):
            self.th += math.radians(TURN_STEP[s]) * (1 if direction == "turn_right" else -1)
            return "ok"
        else:                                   # stop, up, down: no planar motion in this toy
            return "ok"
        nx, ny = self.x + dx, self.y + dy
        x0, x1, y0, y1 = TANK
        if not (x0 + ROV_R <= nx <= x1 - ROV_R and y0 + ROV_R <= ny <= y1 - ROV_R):
            return "wall"
        for px, py in PILLARS:                  # sample along the path so we cannot tunnel through
            for k in range(1, 11):
                if math.hypot(self.x + dx * k / 10 - px, self.y + dy * k / 10 - py) < PILLAR_R + ROV_R:
                    self.x, self.y = self.x + dx * (k - 1) / 10, self.y + dy * (k - 1) / 10
                    return "collision"
        self.x, self.y = nx, ny
        return "ok"

    def goal_distance(self):
        gx, gy = PILLARS[GOAL]
        return math.hypot(self.x - gx, self.y - gy)


def _lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def render_fpv(rov, size=(480, 360), seed=0):
    """First-person camera view from the ROV."""
    W, H = size
    img = Image.new("RGB", size)
    d = ImageDraw.Draw(img)
    horizon = int(H * 0.46)
    focal = (W / 2) / math.tan(FOV / 2)
    for y in range(H):
        d.line([(0, y), (W, y)], fill=_lerp(WATER_TOP, WATER_BOTTOM, y / H))
    for y in range(horizon, H):                # floor, darker near the horizon (fog)
        t = (y - horizon) / (H - horizon)
        d.line([(0, y), (W, y)], fill=_lerp(WATER_BOTTOM, FLOOR, 0.35 + 0.65 * t))

    def to_cam(px, py):
        rx, ry = px - rov.x, py - rov.y
        return rx * math.cos(rov.th) - ry * math.sin(rov.th), rx * math.sin(rov.th) + ry * math.cos(rov.th)

    # floor grid lines every metre give a motion cue
    for gy in range(0, 11):
        pts = []
        for gx10 in range(-30, 31, 3):
            lat, fwd = to_cam(gx10 / 10, gy)
            if fwd > 0.3:
                pts.append((W / 2 + lat / fwd * focal, horizon + CAM_H / fwd * focal))
        if len(pts) > 1:
            d.line(pts, fill=(48, 80, 86), width=1)

    drawn = []
    for i, (px, py) in enumerate(PILLARS):
        lat, fwd = to_cam(px, py)
        if fwd > 0.25:
            drawn.append((fwd, lat))
    for fwd, lat in sorted(drawn, reverse=True):          # far first
        cx = W / 2 + lat / fwd * focal
        w = max(2.0, 2 * PILLAR_R / fwd * focal)
        top = horizon - (PILLAR_TOP - CAM_H) / fwd * focal
        bottom = horizon + CAM_H / fwd * focal
        fog = 1 - math.exp(-fwd / 7.0)
        d.rectangle([cx - w / 2, top, cx + w / 2, bottom],
                    fill=_lerp(PILLAR, WATER_BOTTOM, fog * 0.8), outline=_lerp(PILLAR_EDGE, WATER_BOTTOM, fog * 0.8))
        d.rectangle([cx - w / 2, top, cx - w / 2 + w * 0.22, bottom], fill=_lerp((236, 226, 196), WATER_BOTTOM, fog * 0.8))

    rnd = random.Random(seed)                              # suspended particles
    for _ in range(70):
        x, y, r = rnd.uniform(0, W), rnd.uniform(0, H), rnd.choice((1, 1, 1, 2))
        d.ellipse([x, y, x + r, y + r], fill=(150, 190, 200))
    return img


def render_map(rov, trail=(), size=(300, 460), collided=False):
    """Top-down map with the trail, the camera cone and the goal marked."""
    W, H = size
    img = Image.new("RGB", size, (10, 22, 34))
    d = ImageDraw.Draw(img)
    x0, x1, y0, y1 = TANK
    m = 18
    sx, sy = (W - 2 * m) / (x1 - x0), (H - 2 * m) / (y1 - y0)

    def P(x, y):
        return (m + (x - x0) * sx, H - m - (y - y0) * sy)

    d.rectangle([P(x0, y1), P(x1, y0)], fill=(18, 60, 92), outline=(120, 170, 200), width=2)
    for gy in range(1, 10):
        d.line([P(x0, gy), P(x1, gy)], fill=(26, 74, 108))
    gx, gy = PILLARS[GOAL]
    r = 0.9 * sx
    c = P(gx, gy)
    d.ellipse([c[0] - r, c[1] - r, c[0] + r, c[1] + r], outline=(110, 220, 140), width=2)
    for i, (px, py) in enumerate(PILLARS):
        c, r = P(px, py), max(4, PILLAR_R * sx * 1.6)
        d.ellipse([c[0] - r, c[1] - r, c[0] + r, c[1] + r], fill=PILLAR, outline=(60, 50, 40))
    if len(trail) > 1:
        d.line([P(x, y) for x, y in trail], fill=(255, 200, 90), width=2)
    c = P(rov.x, rov.y)
    for a in (-FOV / 2, FOV / 2):                           # camera cone
        d.line([c, P(rov.x + 2.2 * math.sin(rov.th + a), rov.y + 2.2 * math.cos(rov.th + a))], fill=(120, 190, 220))
    tip = P(rov.x + 0.45 * math.sin(rov.th), rov.y + 0.45 * math.cos(rov.th))
    l = P(rov.x + 0.28 * math.sin(rov.th + 2.5), rov.y + 0.28 * math.cos(rov.th + 2.5))
    rr = P(rov.x + 0.28 * math.sin(rov.th - 2.5), rov.y + 0.28 * math.cos(rov.th - 2.5))
    d.polygon([tip, l, rr], fill=(240, 90, 80) if collided else (255, 220, 70), outline=(30, 30, 30))
    return img


if __name__ == "__main__":      # self-check: geometry and collision behave
    r = Rov()
    assert r.apply("forward", "high") == "ok" and abs(r.y - 1.5) < 1e-9
    r.apply("turn_right", "medium"); assert abs(math.degrees(r.th) - 20) < 1e-9
    r = Rov(PILLARS[1][0], PILLARS[1][1] - 0.8)
    assert r.apply("forward", "high") == "collision"
    r = Rov(-2.7, 1.0); assert r.apply("left", "high") == "wall"
    render_fpv(Rov()).save("/tmp/_fpv_check.png") if False else None
    print("tank_sim ok")
