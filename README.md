# Half Past Dawn, Heart Sideways

[![make.fun · u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db](https://make.fun/badge/u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db.svg)](https://make.fun/bounty/u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db?utm_source=github&utm_medium=readme&utm_campaign=u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db) [![rank](https://make.fun/badge/u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db/qingwaUU/owl-barista-0851-dec17/rank.svg)](https://make.fun/bounty/u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db) [![reward](https://make.fun/badge/u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db/qingwaUU/owl-barista-0851-dec17/reward.svg)](https://make.fun/bounty/u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db?utm_source=github&utm_medium=readme&utm_campaign=u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db)

A tiny owl barista, up far past his bedtime, pours his very first latte art
in a warm morning cafe. One eye is half-shut under a heavy lid, his beak is
caught mid-yawn, his ear tufts stick up every which way — and the heart
blooming on the milk is hilariously, proudly crooked, tilted and skewed
with one stray blob escaping toward the rim.

## Scene

- The owl fills the left of the frame: ruffled tufts, drooping eyelid,
  yawning beak, sage-green apron with a pocket and a spoon poking out,
  a towel limp in one wing.
- The other wing tips a steel pitcher; a wobbly stream of steamed milk
  falls into an oversized red mug in the right foreground.
- On the tilted latte surface, a big cream heart leans at a jaunty angle —
  the comedic payoff, readable at a glance.
- Behind them: an arched morning window, a hanging lamp, a menu board of
  blurred shapes (no lettering anywhere), and steam curls rising off
  the mug.

## Run

```sh
python3 main.py
```

Writes `output/entry.png` (1024x1024, under 1 MiB). Pure Python standard
library — no Pillow. A small hand-rolled rasterizer (ellipses, polygons,
capsules, gradients, an implicit-equation heart) renders at 2x and
box-downsamples for anti-aliasing; the PNG is encoded deterministically
with `zlib`/`struct`, so repeated runs produce identical bytes.

## License

MIT — see [LICENSE](LICENSE).
