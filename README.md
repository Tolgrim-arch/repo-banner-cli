# repo-banner-cli

Generate animated GIF or static PNG banners for GitHub READMEs from local PNGs and GIFs. A short JSON recipe makes repeat runs predictable and keeps the prompt and command small.

```bash
pip install -e .
repobanner banner.json -o assets/banner.gif --markdown
```

Example `banner.json`:

```json
{
  "title": "My Project",
  "tagline": "PIXEL ART IN MOTION",
  "width": 1200,
  "height": 360,
  "fps": 12,
  "seconds": 4,
  "background": "#101426",
  "accent": "#8b7cff",
  "effect": "glow",
  "layers": [
    {"path": "art/character.gif", "x": 700, "y": 48, "width": 280, "height": 280}
  ]
}
```

Effects: `none`, `grid`, `glow`, `scanlines`. Layers support `x`, `y`, `width`, `height`, `offset`, and `opacity`. GIFs loop; PNG renders the first frame. Resizing uses nearest-neighbor sampling to preserve pixel art. The renderer reads local files only and never changes a README automatically.

Python 3.10+ and Pillow 10+ are required. Output GIF frame timing is rounded to 10 ms, as required by GIF.

MIT license.
