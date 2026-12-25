# Explainer video

`underwater_vla_explainer.mp4` is built from this folder. Nothing here is hand-edited footage.

| file | what it does |
|---|---|
| `tank_sim.py` | Toy tank: three pillars, an ROV pose, a rendered camera view and a top-down map. Step-size kinematics, **not** hydrodynamics. |
| `run_episode.py` | Closed loop: rendered frame → the real small-brain executor → action → new frame. Writes a JSON trace. |
| `make_video.py` | Draws the narrated scenes, replays a trace, encodes with ffmpeg. macOS only (`say` for narration). |
| `traces/ep*.json` | The three episodes run on 2026-12-25 with `qwen2.5vl:7b` on a Jetson AGX Orin. `ep1` is the one in the video. |
| `demo_narration.json` | Narration for the demo scene, written after seeing what the model did. |
| `youtube.md` | Title, description and chapter list for the upload. |

```bash
# executor on a Jetson, reached through an SSH tunnel on port 11435
export LMSTUDIO_API_URL=http://127.0.0.1:11435/v1 LMSTUDIO_API_KEY=ollama LMSTUDIO_MODEL=qwen2.5vl:7b
python video/run_episode.py --out video/out/ep1
python video/make_video.py --trace video/out/ep1/trace.json --demo-narration video/demo_narration.json \
    --out video/out/underwater_vla_explainer.mp4
```

## What the episodes showed

| run | moves | outcome | distance from the goal |
|---|---|---|---|
| ep1 | 15 | reported done in front of the middle pillar | 4.7 m |
| ep2 | 18 | strafed right into the wall, reported done | 8.1 m |
| ep3 | 8 | reported done in front of the middle pillar | 4.8 m |

0 of 3 reached the far pillar. The model treats a pillar that fills the view as the goal. Decisions took
about 9 s each with 480×360 frames, against 3.5 s with 320×240 in the soak test. A toy tank with drawn
pillars is not the paper's tank, so this is not a replication of its 4-out-of-5 result in either direction.
