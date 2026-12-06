# On-vehicle run: Jetson AGX Orin, 2026-12-05

**Read this first.** Same caveat as `results_synthetic_2026-10-26.md`: drawn synthetic frames
(320×240), the 11 decisions from the September 2025 log. The *model-behaviour* columns here are
pipeline validation. The *latency, power, temperature and memory* numbers are real measurements of
real hardware and do not depend on what the frames show.

Board: Jetson AGX Orin Developer Kit, 64 GB, JetPack 6 (R36.4.7), MAXN power mode, otherwise idle.
Models: `qwen2.5vl:7b` and `qwen2.5vl:3b` (Q4_K_M) in a dedicated `ollama/ollama` container
(`--runtime nvidia -e JETSON_JETPACK=6`), replay in a `python:3.12-slim` container.
Reproduce with `tools/jetson_job.sh`.

## Decision latency

| model | cold (first pass) mean / max s | warm mean / max s | valid JSON |
|---|---|---|---|
| qwen2.5vl:7b | 9.7 / 16.8 | **3.5 / 3.9** | 11/11, 11/11 |
| qwen2.5vl:3b | 6.1 / 11.0 | **1.5 / 2.5** | 11/11, 10/11 |

For scale, the same 7B call: 0.9 s on an RTX 4090, 3.6 s here, 352 s on an 8 GB M3 laptop.

## 20-minute soak (7B, back-to-back decisions)

29 passes × 11 decisions = 319 decisions. Per-pass mean latency stayed between 3.42 s and 3.87 s
from the first pass to the last; no drift, no throttling, 319/319 valid JSON.

| phase | GPU load | junction temp mean / max | GPU_SOC + CPU_CV + SYS_5V0 rails mean / peak | RAM in use |
|---|---|---|---|---|
| idle baseline | 0% | 44.2 / 44.3 °C | 7.3 / 7.7 W | 3.4 GB |
| soak, first 5 min | 84% | 61.3 / 63.2 °C | 40.1 / 45.2 W | 30.0 GB (7B and 3B both resident) |
| soak, last 5 min | 84% | 63.7 / 64.4 °C | 40.7 / 44.5 W | 20.4 GB (7B only) |

The three rails are what `tegrastats` reports on this board; they are not total board power.
Temperature rose 2.4 °C between the first and last five minutes and was still on the developer
kit's fan in open air. **A sealed hull is a different thermal problem and is not tested here.**

Agreement with the log across the 29 identical passes ranged from 0.09 to 0.64 (temperature 0.5).
That spread on fixed inputs is the clearest evidence so far that n = 11 cannot rank anything.

## Offline operation

Run on a Docker `--internal` network: the executor container could reach the model container and
nothing else (`github.com` unreachable, confirmed in the run).

- Cloud planner: failed, logged "Task plan generation failed, executing decisions directly".
- Local executor: carried on, 5 actions in 20 s (`forward ×4, turn_right`), stopped by `max_steps`.

The loop degrades cleanly to executor-only when the network is gone, which is the paper's stated
reason for the dual-brain split.

## What this means for the action horizon (issue #26)

`sim_horizon.py` with the measured latencies, 5 m goal, stock config:

| horizon s | latency s | decisions | time s | overshoot m |
|---|---|---|---|---|
| 1.0 | 3.6 (7B) | 16 | 72.6 | 0.00 |
| 2.0 | 3.6 (7B) | 11 | 59.6 | 0.07 |
| 3.0 | 3.6 (7B) | 9 | 56.4 | 0.33 |
| 1.0 | 1.5 (3B) | 22 | 54.0 | 0.00 |
| 2.0 | 1.5 (3B) | 14 | 47.0 | 0.03 |
| 3.0 | 1.5 (3B) | 11 | 46.5 | 0.22 |

With the paper's 1 s horizon and the 7B on this board, the vehicle spends 3.6 s thinking for every
1 s moving: a 22% duty cycle. A 2 s horizon cuts task time by 18% for 7 cm of overshoot; 3 s buys
little more and overshoots 33 cm. **On an Orin, 2 s is the better default for either model.** The toy
model's thrust scale is still a guess (see #26), so treat the ratio, not the absolute times.

## Not tested

Camera capture (no camera attached), MAVLink over serial to a flight controller, a sealed
enclosure, battery power, and anything in water.

## Raw job log

```
=== start 2026-12-05T22:30:49Z
models ['qwen2.5vl:3b', 'qwen2.5vl:7b']
=== RQ7 pass 1 (cold) 22:31:09
model                                    valid  agree  osc   done  lat_mean  lat_max
qwen2.5vl:7b                              1.00   0.36  0.00     6      9.71    16.84
qwen2.5vl:3b                              1.00   0.18  0.30     6      6.05    11.00
=== RQ7 pass 2 (warm) 22:34:05
model                                    valid  agree  osc   done  lat_mean  lat_max
qwen2.5vl:7b                              1.00   0.36  0.00  None      3.49     3.94
qwen2.5vl:3b                              0.91   0.10  0.22     7      1.47     2.51
=== 7B calibration 22:35:01
cases: 11
logged directions: {'right': 2, 'forward': 7, 'left': 1, 'stop': 1}
logged mean confidence: 0.84
replayed: 11 (skipped 0 without frames)
valid JSON: 11/11
direction agreement: 6/11
new directions: {'right': 5, 'turn_right': 1, 'stop': 1, 'forward': 3, 'left': 1}
oscillation rate: new 0.00 / logged 0.10
first 'done' at decision: never
latency s: mean 3.68 max 4.20
confidence  n  agreement
[0.0,0.5)   0  -
[0.5,0.7)   0  -
[0.7,0.9)   4  0.50
[0.9,1.0)   7  0.57
distinct confidence values: 2 (spread 0.80-0.90)
=== SOAK 7B 20 min start 22:35:44
soak pass 1 22:35:44 qwen2.5vl:7b                              1.00   0.45  0.00     8      3.73     4.29
soak pass 2 22:36:27 qwen2.5vl:7b                              1.00   0.18  0.20     6      3.58     4.13
soak pass 3 22:37:08 qwen2.5vl:7b                              1.00   0.64  0.00     6      3.87     4.21
soak pass 4 22:37:53 qwen2.5vl:7b                              1.00   0.36  0.00  None      3.54     4.15
soak pass 5 22:38:34 qwen2.5vl:7b                              1.00   0.36  0.10     6      3.59     4.04
soak pass 6 22:39:15 qwen2.5vl:7b                              1.00   0.55  0.00     7      3.62     4.10
soak pass 7 22:39:57 qwen2.5vl:7b                              1.00   0.18  0.00     6      3.62     3.99
soak pass 8 22:40:39 qwen2.5vl:7b                              1.00   0.27  0.00  None      3.58     4.25
soak pass 9 22:41:20 qwen2.5vl:7b                              1.00   0.45  0.00     7      3.64     4.55
soak pass 10 22:42:02 qwen2.5vl:7b                              1.00   0.27  0.10     7      3.55     4.24
soak pass 11 22:42:43 qwen2.5vl:7b                              1.00   0.18  0.10     6      3.60     4.07
soak pass 12 22:43:25 qwen2.5vl:7b                              1.00   0.27  0.10     7      3.47     3.78
soak pass 13 22:44:05 qwen2.5vl:7b                              1.00   0.09  0.10  None      3.67     4.15
soak pass 14 22:44:47 qwen2.5vl:7b                              1.00   0.27  0.00     6      3.69     4.24
soak pass 15 22:45:30 qwen2.5vl:7b                              1.00   0.45  0.10  None      3.66     4.10
soak pass 16 22:46:12 qwen2.5vl:7b                              1.00   0.27  0.00     7      3.42     3.94
soak pass 17 22:46:52 qwen2.5vl:7b                              1.00   0.27  0.20  None      3.71     4.31
soak pass 18 22:47:35 qwen2.5vl:7b                              1.00   0.27  0.20  None      3.59     3.97
soak pass 19 22:48:16 qwen2.5vl:7b                              1.00   0.27  0.00     6      3.51     3.94
soak pass 20 22:48:57 qwen2.5vl:7b                              1.00   0.27  0.00     7      3.47     3.88
soak pass 21 22:49:37 qwen2.5vl:7b                              1.00   0.45  0.00    10      3.67     4.31
soak pass 22 22:50:19 qwen2.5vl:7b                              1.00   0.27  0.10     6      3.60     4.09
soak pass 23 22:51:01 qwen2.5vl:7b                              1.00   0.18  0.00     7      3.64     4.13
soak pass 24 22:51:43 qwen2.5vl:7b                              1.00   0.18  0.20     6      3.56     3.89
soak pass 25 22:52:24 qwen2.5vl:7b                              1.00   0.27  0.00     7      3.71     4.21
soak pass 26 22:53:07 qwen2.5vl:7b                              1.00   0.27  0.10     7      3.63     3.92
soak pass 27 22:53:49 qwen2.5vl:7b                              1.00   0.36  0.00     6      3.65     4.39
soak pass 28 22:54:31 qwen2.5vl:7b                              1.00   0.55  0.00     6      3.70     4.16
soak pass 29 22:55:14 qwen2.5vl:7b                              1.00   0.55  0.00  None      3.68     4.00
=== SOAK end 22:55:56 passes=29
=== OFFLINE (internal docker network, no internet) 22:55:56
INTERNET: unreachable, as intended: URLError
Task plan generation failed, executing decisions directly
OFFLINE RESULT: done=False actions=5 history=['forward', 'forward', 'forward', 'forward', 'turn_right'] wall=20.0s
=== ALLDONE 2026-12-05T22:56:19Z
```
