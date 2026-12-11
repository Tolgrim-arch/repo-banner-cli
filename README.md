# repo-banner-cli

Generate animated GIF or static PNG banners for GitHub READMEs from local PNGs and GIFs. A one-line command covers common work; a short JSON recipe gives full placement control.

![Animated warm specular sheen](examples/warm-specular-final.gif)

```bash
pip install -e .
repobanner --title "My Project" --tagline "ART IN MOTION" --image art/character.gif --theme dark --size readme --effect glow --sheen -o assets/banner.gif --markdown
```

For a static light version, change `--theme light` and use a `.png` output. The `--sheen` option sweeps a warm reflection angled `/` across the banner. A bright champagne center, amber middle and orange bloom add light to the image without hard band edges. The default sweep is twice as fast as the loop; change it with `--sheen-speed 2`. Adjust color and intensity with `--sheen-color '#fff1c4'` and `--sheen-opacity 0.7`. It combines with `grid`, `glow`, or `scanlines`. `--effect sheen` uses the reflection alone. Preset sizes are `readme` (1200×360), `wide` (1600×500), and `social` (1280×640).

Agent shortcut: provide only the project name, one or more `--image` paths, and `-o`. The tool chooses a dark theme, README dimensions, and sensible image placement. It prints a JSON result for machine consumption. Use `--markdown` for an embed snippet.

Example `banner.json`:

```json
{
  "title": "My Project",
  "tagline": "PIXEL ART IN MOTION",
  "theme": "dark",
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
    {"path": "art/character.gif", "x": 700, "y": 48, "width": 280, "height": 280}
  ]
}
```

Effects: `none`, `grid`, `glow`, `scanlines`, `sheen`. Layers support `x`, `y`, `width`, `height`, `offset`, and `opacity`. GIFs loop; PNG renders the first frame. Resizing uses nearest-neighbor sampling to preserve pixel art. The renderer reads local files only and never changes a README automatically.

Python 3.10+ and Pillow 10+ are required. Output GIF frame timing is rounded to 10 ms, as required by GIF.

MIT license.
