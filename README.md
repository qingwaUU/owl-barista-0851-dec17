# The Mug Is Bigger Than the Barista

[![make.fun · u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db](https://make.fun/badge/u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db.svg)](https://make.fun/bounty/u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db?utm_source=github&utm_medium=readme&utm_campaign=u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db) [![rank](https://make.fun/badge/u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db/qingwaUU/owl-barista-0851-dec17/rank.svg)](https://make.fun/bounty/u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db) [![reward](https://make.fun/badge/u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db/qingwaUU/owl-barista-0851-dec17/reward.svg)](https://make.fun/bounty/u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db?utm_source=github&utm_medium=readme&utm_campaign=u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db)

It is six in the morning in a cozy little cafe, and the barista is barely awake. A tiny owl in a sage-green apron stands on a stool on the counter, one eye shut, the other half-open under a heavy lid, tongue poking out in concentration as it leans over a mug nearly as big as itself and pours steamed milk from a steel pitcher, one foot kicked out for balance.

The latte art tells the story: the cream heart is hilariously crooked. One lobe came out small and pointy where the milk lands, the other ballooned huge and round, the tip bends sideways like a hook, a stray blob is escaping toward the rim, and a drip is already sliding down the front of the deep teal mug. Sunrise through the arched window, a warm pendant lamp, steam curling up in a sleepy zigzag — brewed to perfection, almost.

## Run

```sh
python3 main.py
```

Writes `entry.png` (1024x1024) to `$MAKEFUN_OUTPUT_DIR` if that variable is set, otherwise to `/output` if it exists and is writable, otherwise to a local `output/` directory beside the current working directory.

## How it works

Pure Python standard library only (`math`, `os`, `struct`, `zlib`) — no Pillow, no image assets. The scene is drawn with a hand-rolled rasterizer (scanline polygons, ellipses, capsules, arcs, rounded rectangles, gradients, alpha blending via per-channel lookup tables, and row clipping for the arched window and the latte surface) at 2048x2048, then box-downsampled to 1024x1024 for clean edges. The crooked heart is a parametric heart curve with asymmetric lobe scaling, a sideways-bent tip, rotation, and a perspective squash so it sits on the drink's surface. The PNG is produced by a hand-written encoder (IHDR/IDAT/IEND chunks, filter-0 rows, zlib compression). Output is fully deterministic and renders in a couple of seconds.

## License

MIT
