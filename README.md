# repo-banner-cli

Generate animated GIF or static PNG banners for GitHub READMEs from local PNGs and GIFs. The CLI fits up to six images beside the title, samples GIFs by their real frame durations, and exports a review sheet and PNG cover alongside the banner.

![Animated warm specular sheen](examples/warm-specular-final.gif)

Automatic three-asset layout, with each GIF keeping its original timing:

![Automatic layout with car, monster and dolphin](examples/auto-layout.gif)

Light preset: [static PNG example](examples/light-minimal.png). The animated example also includes a [four-frame review sheet](examples/auto-layout-preview.png) and [static cover](examples/auto-layout.png).

```bash
pip install -e .
repobanner --title "My Project" --tagline "ART IN MOTION" --preset chrome --image art/car.gif --image art/monster.gif -o assets/banner.gif --markdown
```

This writes `banner.gif`, `banner.png` (a static cover), and `banner-preview.png` (four sampled frames). The JSON result reports layer placement, output size, palette, and actual export frame rate. Use `--no-preview` to skip the review sheet.

Presets: `pixel` (grid and cyan), `glass` (blue glow and reflection), `chrome` (violet glow and warm reflection), `minimal` (light and static background). Override any preset with flags such as `--theme light`, `--effect none`, or `--sheen-color '#fff1c4'`. Size presets: `readme` (1200×360), `wide` (1600×500), `social` (1280×640).

The warm reflection is angled `/`. Its speed defaults to 2×; adjust with `--sheen-speed`. The `--sheen-opacity` default is 0.7. Source GIFs keep their own timing when sampled on the output clock.

To limit GIF size, pass `--max-bytes 500000`. The exporter tries fewer colors and then a lower frame rate. If no combination meets the limit, it reports the smallest size it found instead of silently exceeding the budget. `--gif-colors 128` sets the starting palette size.

Agent shortcut: provide only the project name, one or more `--image` paths, and `-o`. The tool chooses a dark theme, README dimensions, and sensible image placement. It prints a JSON result for machine consumption. Use `--markdown` for an embed snippet.

Example `banner.json`:

```json
{
  "title": "My Project",
  "tagline": "PIXEL ART IN MOTION",
  "theme": "dark",
  "preset": "chrome",
  "size": "readme",
  "width": 1200,
  "height": 360,
  "fps": 12,
  "seconds": 4,
  "background": "#101426",
  "accent": "#8b7cff",
  "effect": "glow",
  "sheen": true,
  "layers": [
    {"path": "art/character.gif"}
  ]
}
```

Effects: `none`, `grid`, `glow`, `scanlines`, `sheen`. Layer placement is automatic unless `x` or `y` is specified. Manual layers support `x`, `y`, `width`, `height`, `offset_ms`, and `opacity`. GIFs loop; a PNG output renders one frame. Resizing uses nearest-neighbor sampling to preserve pixel art. The renderer reads local files only and never changes a README automatically.

Python 3.10+ and Pillow 10+ are required. Output GIF frame timing is rounded to 10 ms, as required by GIF.

Run `python -m unittest discover -s tests` to check animation timing, automatic placement, and GIF export.

MIT license.
