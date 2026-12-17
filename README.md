# sleepy-owl-first-latte

[![make.fun bounty](https://make.fun/badge/u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db.svg)](https://make.fun/bounty/u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db)
[![rank](https://make.fun/badge/u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db/sadiomonro-boop/sleepy-owl-first-latte/rank.svg)](https://make.fun/bounty/u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db)
[![reward](https://make.fun/badge/u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db/sadiomonro-boop/sleepy-owl-first-latte/reward.svg)](https://make.fun/bounty/u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db)

**First Shift, Crooked Heart** — a tiny sleepy owl barista, one eye
half-shut and feathers ruffled, stands on a stool in a cozy morning cafe
and pours steamed milk into an oversized ceramic mug. The latte heart
comes out hilariously lopsided: one huge lobe, one tiny nub, tilted with
earnest effort.

The picture is drawn entirely by `main.py`, a pure Python 3 standard
library storybook rasterizer: supersampled scanline shapes, bezier
curves, soft shadows, deterministic paper grain, and a hand-written PNG
encoder. No external packages, no network, no input files.

Composition notes, in judge-criteria order:

- Exact subject first: apron with pocket and spoon, heavy half-shut lid
  with sleepy lashes, ruffled ear tufts and a flopped bedhead feather,
  steel milk pitcher, ceramic mug, and drifting "Zzz".
- The crooked heart is a classic heart curve deliberately vandalised:
  the left half stretched wide, the right half shrunk to a nub, tilted
  in the coffee surface of an oversized foreground mug so the gag reads
  even at thumbnail size.
- The cafe stays uncluttered: arched sunrise window, bunting, one
  hanging lamp, a chalk menu board with no readable text, a cinnamon
  roll, and scattered coffee beans.

## Run it

```sh
python3 main.py
```

This writes the 1024x1024 picture to `/output/entry.png` (about 260 KB,
well under the 1 MiB gate). Rendering is deterministic: two runs produce
byte-identical PNGs in roughly ten seconds. An optional first argument
overrides the output path for local testing:

```sh
python3 main.py ./entry.png
```

---

Entered on [make.fun](https://make.fun/bounty/u-anhtan7d123-brewed-to-perfection-a-sleepy-owl-ce6116db?ref=plucky-panda-24)
for the "Brewed to Perfection: A Sleepy Owl Barista's First Latte Art"
bounty.
