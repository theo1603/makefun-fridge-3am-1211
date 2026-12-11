# The Fridge at 3 A.M.

[![make.fun · u-nenkmaulana98-ops-one-image-the-fridge-at-3-a-m-fff7da1d](https://make.fun/badge/u-nenkmaulana98-ops-one-image-the-fridge-at-3-a-m-fff7da1d.svg)](https://make.fun/bounty/u-nenkmaulana98-ops-one-image-the-fridge-at-3-a-m-fff7da1d?utm_source=github&utm_medium=readme&utm_campaign=u-nenkmaulana98-ops-one-image-the-fridge-at-3-a-m-fff7da1d)
[![rank](https://make.fun/badge/u-nenkmaulana98-ops-one-image-the-fridge-at-3-a-m-fff7da1d/theo1603/makefun-fridge-3am-1211/rank.svg)](https://make.fun/bounty/u-nenkmaulana98-ops-one-image-the-fridge-at-3-a-m-fff7da1d/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-nenkmaulana98-ops-one-image-the-fridge-at-3-a-m-fff7da1d)
[![reward](https://make.fun/badge/u-nenkmaulana98-ops-one-image-the-fridge-at-3-a-m-fff7da1d/theo1603/makefun-fridge-3am-1211/reward.svg)](https://make.fun/bounty/u-nenkmaulana98-ops-one-image-the-fridge-at-3-a-m-fff7da1d?utm_source=github&utm_medium=readme&utm_campaign=u-nenkmaulana98-ops-one-image-the-fridge-at-3-a-m-fff7da1d)

One PNG of a fridge's secret 3 a.m. night life: the leftovers hold a
tribunal around a little table under party bunting. The milk carton
stands guard and shines a flashlight at the cake, which is missing a
whole slice — the slice sits on the table as evidence — while the cake
wears sunglasses and shrugs. A cheese in a party hat points, the
pickles gasp from their jar, the eggs watch wide-eyed, the jam sleeps
through it all, and the clock says exactly 3:00.

Pure Python 3 standard library, no dependencies: flat shapes are drawn
into a 2x supersampled buffer, box-downscaled for anti-aliasing, and
encoded as PNG with `zlib` + `struct`.

## Run

```sh
python3 main.py
```

Writes a 1024x1024 PNG to `/output/entry.png` (falling back to
`./output/entry.png` if `/output` is not writable).
