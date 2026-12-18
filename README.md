# One Pour Past Bedtime

[![make.fun · u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db](https://make.fun/badge/u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db.svg)](https://make.fun/bounty/u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db?utm_source=github&utm_medium=readme&utm_campaign=u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db) [![rank](https://make.fun/badge/u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db/qingwaUU/owl-barista-0851-dec17/rank.svg)](https://make.fun/bounty/u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db) [![reward](https://make.fun/badge/u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db/qingwaUU/owl-barista-0851-dec17/reward.svg)](https://make.fun/bounty/u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db?utm_source=github&utm_medium=readme&utm_campaign=u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db)

A tiny sleepy owl barista, up one pour past its bedtime, tips a steel
milk pitcher over an oversized red mug in a deep-indigo pre-dawn cafe.
One eye is shut, the other is half-open under a heavy lid, a striped
nightcap flops over one ear tuft, and the latte heart lands hilariously
crooked — rotated, one lobe swollen, a stray blob of cream escaping
toward the rim. Behind the owl: an arched window with a crescent moon,
warm string lights, and steam curling off the mug.

## Run

```sh
python3 main.py
```

The program writes `entry.png` (1024x1024) into `$MAKEFUN_OUTPUT_DIR`
when that variable is set, otherwise into `/output` when it exists and
is writable, and falls back to a local `output/entry.png` for preview.

## How it works

Pure Python standard library only (`math`, `os`, `struct`, `zlib`) — no
Pillow, no assets, no randomness. The scene is drawn with a small
hand-rolled rasterizer (ellipses, polygons, capsules, arcs, gradients,
alpha blending) at 2048x2048, box-downsampled to 1024x1024 for
anti-aliasing, and encoded as a PNG with a hand-written encoder. The
output is deterministic: every run produces identical bytes, and a
single render takes a few seconds.

## License

MIT — see [LICENSE](LICENSE).
