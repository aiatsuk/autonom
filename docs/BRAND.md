# Autonom's logo and colors

The logo is a flower with a four-point star cut out of it, next to the name in
italic letters. The flower on its own is called the **mark**.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../plugins/autonom/assets/autonom-logo-dark.svg">
  <img src="../plugins/autonom/assets/autonom-logo-light.svg" alt="Autonom" width="300">
</picture>

## Using the logo

- **Which one.** Use the horizontal logo where the name has to be read, the
  vertical one where the space is narrow and tall, and the mark alone where the
  word Autonom is already close by. For an icon use a tile: the mark on a
  colored square.
- **Color.** One color for the whole logo. On a light page it is wine
  `#9E1938`, on a dark page `#FFE5E7`. On a palette it is that palette's
  foreground. In an interface with neutral colors, such as Mobile Canvas, the
  mark takes the color of the text beside it.
- **Clear space.** Keep a fifth of the mark's height free on every side.
- **Smallest size.** 80 px wide for the horizontal logo, 64 px for the vertical
  one, 14 px for the mark, 16 px for a tile. Below 48 px use
  `autonom-favicon.svg`: a tile with rounded corners and a larger mark, because
  the star closes up in a small one.

## Six palettes, one for each chapter

A palette is a pair: a background and the one color that stands on it. The
documentation has six chapters, and each chapter owns a palette. A skill wears
the tile of the chapter closest to its work. Wine is also the color of Autonom
as a whole: the plugin icon and the favicon.

Contrast says how far apart the two colors are in brightness. Text needs at
least 4.5; every pair here has more.

| | Palette | Chapter | Background | Foreground | Contrast | Skills |
| --- | --- | --- | --- | --- | --- | --- |
| <img src="../plugins/autonom/assets/palettes/wine.svg" alt="" width="32"> | wine | Start | `#9E1938` | `#FFE5E7` | 6.65 | `autonom`, `autonom-setup`, `project-router`, `toolchain-doctor`, `mobile-session` |
| <img src="../plugins/autonom/assets/palettes/cream.svg" alt="" width="32"> | cream | Drive | `#FFECBA` | `#B63319` | 5.17 | `mobile-screen`, `android-emulator-browser`, `android-app-actions`, `android-debugger-agent`, `ios-debugger-agent`, `flutter-debugger-agent` |
| <img src="../plugins/autonom/assets/palettes/lavender.svg" alt="" width="32"> | lavender | Observe | `#C5BEFF` | `#2B1958` | 8.81 | `mobile-network`, `android-runtime-performance`, `android-memory-leaks`, `compose-performance-audit`, `flutter-performance-audit`, `flutter-memory-leaks` |
| <img src="../plugins/autonom/assets/palettes/forest.svg" alt="" width="32"> | forest | Automate | `#113D39` | `#C8FABB` | 10.20 | `mobile-flow`, `mobile-memory`, `ticket-pretest` |
| <img src="../plugins/autonom/assets/palettes/coral.svg" alt="" width="32"> | coral | Runs | `#FF754B` | `#39172F` | 5.90 | `flutter-testing`, `flutter-release-validation` |
| <img src="../plugins/autonom/assets/palettes/cobalt.svg" alt="" width="32"> | cobalt | Reference | `#203ED1` | `#FFF3C9` | 7.08 | `android-project-setup`, `ios-project-setup`, `flutter-android-platform` |

`brand_color` in a skill's `agents/openai.yaml` is the background of its
palette. Cream is the exception: that background would vanish on a white page,
so those skills name the foreground, `#B63319`.

The pre-test page uses two of these colors for links and the selected filter:
`#203ED1` on a light page and `#C5BEFF` on a dark one. Wine is left out there,
because next to the red of a failure it would read as one.

## Files

The files are in `plugins/autonom/assets/`.

| File | What it is |
| --- | --- |
| `autonom-logo.svg`, `autonom-logo-vertical.svg` | the logo, horizontal and vertical |
| `autonom-mark.svg`, `autonom-wordmark.svg` | the mark alone, the name alone |
| `autonom-logo-light.svg`, `autonom-logo-dark.svg` | the horizontal logo in a fixed color, for a light and for a dark page |
| `palettes/<palette>.svg` | the six tiles, without rounded corners: the program that shows an icon rounds them |
| `autonom-favicon.svg` | the wine tile for small sizes, with rounded corners and a larger mark |
| `autonom.png` | the wine tile at 1024 × 1024, the icon of the plugin |

The first four have no color of their own (`currentColor`), so they take the
text color when the SVG is part of a page. In an `<img>` they turn black: use
the light and dark files there.

Each skill keeps a copy of its tile as `assets/icon.svg`, because a skill can
be installed without the rest of the plugin. The mark is also in the code of
the Canvas (`canvas-ui.mjs`) and of the reports (`scripts/autonom_lib/brand.py`),
which are single files that load nothing. `tests/test_brand.py` compares every
copy with the approved drawing.

## What not to do

- Do not redraw, turn, stretch or outline the mark, and do not cover the star.
- Do not type the name in a font to make a logo. The letters in the files are
  shapes, drawn from Fraunces Bold Italic.
- Do not mix two palettes: on a background, use the color it is paired with.
- Do not use a palette to say pass, fail or warning. Results have their own
  colors, and always a word beside them.
