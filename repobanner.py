"""Small, deterministic renderer for GitHub README banners."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont


def color(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    if len(value) != 6:
        raise ValueError("Colors must be six-digit hex values")
    return tuple(bytes.fromhex(value))


def font(size: int, path: str | None) -> ImageFont.ImageFont:
    for candidate in (path, "C:/Windows/Fonts/segoeuib.ttf", "DejaVuSans-Bold.ttf"):
        if candidate:
            try:
                return ImageFont.truetype(candidate, size)
            except OSError:
                pass
    return ImageFont.load_default()


def source_frame(image: Image.Image, index: int, size: tuple[int, int]) -> Image.Image:
    image.seek(index % getattr(image, "n_frames", 1))
    frame = image.convert("RGBA")
    frame.thumbnail(size, Image.Resampling.NEAREST)
    return frame


def backdrop(width: int, height: int, base: tuple[int, int, int], accent: tuple[int, int, int], effect: str, tick: int) -> Image.Image:
    image = Image.new("RGB", (width, height), base)
    draw = ImageDraw.Draw(image)
    if effect in ("grid", "glow", "scanlines"):
        step = max(16, height // 12)
        grid = tuple(min(255, int(c * .78 + a * .22)) for c, a in zip(base, accent))
        for x in range(0, width, step):
            draw.line((x, 0, x, height), fill=grid)
        for y in range(0, height, step):
            draw.line((0, y, width, y), fill=grid)
    if effect == "glow":
        glow = Image.new("RGB", (width, height), (0, 0, 0))
        gd = ImageDraw.Draw(glow)
        x = int(width * (.7 + .05 * math.sin(tick * .12)))
        gd.ellipse((x - height, -height // 2, x + height, height * 3 // 2), fill=accent)
        image = Image.blend(image, glow.filter(ImageFilter.GaussianBlur(height // 2)), .18)
    if effect == "scanlines":
        draw = ImageDraw.Draw(image)
        shade = tuple(int(c * .8) for c in base)
        for y in range(tick % 4, height, 4):
            draw.line((0, y, width, y), fill=shade)
    return image


def render(config: dict, output: Path) -> dict:
    width, height = int(config.get("width", 1200)), int(config.get("height", 360))
    if not (320 <= width <= 3840 and 120 <= height <= 2160):
        raise ValueError("Use width 320–3840 and height 120–2160")
    fps, seconds = int(config.get("fps", 12)), float(config.get("seconds", 4))
    if not (1 <= fps <= 30 and 0 < seconds <= 20):
        raise ValueError("Use fps 1–30 and seconds 0–20")
    count = max(1, round(fps * seconds))
    base, accent = color(config.get("background", "#101426")), color(config.get("accent", "#8b7cff"))
    effect = config.get("effect", "grid")
    if effect not in ("none", "grid", "glow", "scanlines"):
        raise ValueError("effect must be none, grid, glow or scanlines")
    layers = []
    for spec in config.get("layers", []):
        path = Path(spec["path"])
        layers.append((spec, Image.open(path)))
    frames = []
    for tick in range(count):
        frame = backdrop(width, height, base, accent, effect, tick).convert("RGBA")
        draw = ImageDraw.Draw(frame)
        margin = max(24, width // 32)
        title = str(config["title"])
        title_font = font(max(25, min(72, width // max(12, len(title) // 2))), config.get("font"))
        draw.text((margin, height * .35), title, font=title_font, fill=config.get("text_color", "#f5f5ff"), stroke_width=0)
        tagline = config.get("tagline")
        if tagline:
            draw.text((margin, height * .65), str(tagline), font=font(max(12, height // 20), config.get("font")), fill=config.get("muted_color", "#b9aedf"))
        draw.line((margin, int(height * .62), min(width // 2, margin + width // 3), int(height * .62)), fill=accent, width=max(2, height // 120))
        for spec, source in layers:
            x, y = int(spec.get("x", 0)), int(spec.get("y", 0))
            box = (int(spec.get("width", source.width)), int(spec.get("height", source.height)))
            art = source_frame(source, tick + int(spec.get("offset", 0)), box)
            if spec.get("opacity") is not None:
                art.putalpha(art.getchannel("A").point(lambda a: round(a * float(spec["opacity"]))))
            frame.alpha_composite(art, (x, y))
        frames.append(frame.convert("RGB"))
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.suffix.lower() == ".gif":
        frames[0].save(output, save_all=True, append_images=frames[1:], duration=round(1000 / fps / 10) * 10, loop=0, optimize=True)
    elif output.suffix.lower() == ".png":
        frames[0].save(output)
    else:
        raise ValueError("Output must be .gif or .png")
    return {"output": str(output), "width": width, "height": height, "frames": len(frames), "effect": effect}


def main() -> None:
    parser = argparse.ArgumentParser(prog="repobanner", description="Render a GitHub README banner from a JSON recipe.")
    parser.add_argument("recipe", type=Path, help="JSON recipe containing title, dimensions and layers")
    parser.add_argument("-o", "--output", type=Path, required=True, help="Output .gif or .png")
    parser.add_argument("--markdown", action="store_true", help="Print README image markup")
    args = parser.parse_args()
    config = json.loads(args.recipe.read_text(encoding="utf-8"))
    for layer in config.get("layers", []):
        path = Path(layer["path"])
        if not path.is_absolute():
            layer["path"] = str(args.recipe.parent / path)
    result = render(config, args.output)
    print(json.dumps(result))
    if args.markdown:
        print(f'![{config["title"]}]({args.output.as_posix()})')


if __name__ == "__main__":
    main()
