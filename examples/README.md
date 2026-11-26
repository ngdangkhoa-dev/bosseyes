# BossEye demo

A tiny fake "workshop screen" (`render_app.py`) whose car wheel can regress
into a solid black barrel — the exact bug BossEye was born to catch.

The reference in `refs/workshop-screen.png` is already blessed from the
good (`OK`) render.

## Run it

```bash
cd examples

# 1. Everything matches the blessed reference:
bosseye check
#    -> PASS, exit code 0

# 2. Introduce the regression (wheel loses its spokes, becomes a barrel):
echo BROKEN > state.txt
bosseye check
#    -> FAIL, exit code 1
#    -> open bosseye-report/workshop-screen.diff.png:
#       left = reference, right = captured, changed pixels in red

# 3. Restore:
echo OK > state.txt
bosseye check
#    -> PASS again
```

## How it works

`bosseye.json` defines one shot. Its capture command is
`python3 render_app.py`, which reads `state.txt` and writes its render to
the path BossEye puts in `$BOSSEYE_OUT`. The shot's tolerance is `0.005`
(0.5% of pixels) — the barrel regression changes ~1.7% of the frame, so it
fails, while the good render matches at 0.00%.
