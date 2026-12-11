"""Small, deterministic renderer for GitHub README banners."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont


THEMES = {
    "dark": {"background": "#101426", "accent": "#a78bfa", "text_color": "#f5f5ff", "muted_color": "#b9aedf"},
    "light": {"background": "#f4f5fa", "accent": "#5b46bb", "text_color": "#18172b", "muted_color": "#57536c"},
}
SIZES = {"readme": (1200, 360), "wide": (1600, 500), "social": (1280, 640)}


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


def sheen(image: Image.Image, tick: int, count: int, light: tuple[int, int, int], *, opacity: float = .7) -> Image.Image:
    """Sweep a warm reflection with a bright specular core and soft bloom."""
    width, height = image.size
    phase = tick / max(1, count - 1)
    center_x = -height - width * .1 + phase * (width + height * 2 + width * .2)
    half_width = round(4 * max(8, width // 54) * .8)
    feather = max(2, half_width // 16)
    band = Image.new("RGB", image.size)
    core = Image.new("RGB", image.size)
    pixels, core_pixels = band.load(), core.load()
    core_width = max(5, half_width // 9)
    for y in range(height):
        line_x = center_x - y + height / 2
        left = max(0, int(line_x - half_width - feather))
        right = min(width, int(line_x + half_width + feather + 1))
        for x in range(left, right):
            across = abs(x - line_x)
            edge = min(1, max(0, (half_width + feather - across) / feather))
            warm = (.12 + .16 * max(0, 1 - across / half_width) ** 2) * edge * opacity / .7
            pixels[x, y] = tuple(round(channel * warm) for channel in light)
            glint = max(0, 1 - across / core_width) ** 2 * opacity
            if glint:
                core_pixels[x, y] = tuple(round(channel * glint) for channel in (255, 250, 224))
    halo = band.filter(ImageFilter.GaussianBlur(max(28, half_width * 2)))
    halo = halo.point(lambda value: min(255, round(value * 1.15)))
    return ImageChops.add(ImageChops.add(ImageChops.add(image.convert("RGB"), halo), band), core).convert("RGBA")


def fit_text(draw: ImageDraw.ImageDraw, text: str, max_width: int, preferred: int, path: str | None) -> ImageFont.ImageFont:
    size = preferred
    while size > 12:
        candidate = font(size, path)
        if draw.textbbox((0, 0), text, font=candidate)[2] <= max_width:
            return candidate
        size -= 2
    return font(12, path)


def resolve_theme(config: dict) -> dict:
    theme = config.get("theme", "dark")
    if theme not in THEMES:
        raise ValueError("theme must be dark or light")
    return {**THEMES[theme], "theme": theme, **config}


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
    config = resolve_theme(config)
    if "size" in config:
        if config["size"] not in SIZES:
            raise ValueError("size must be readme, wide or social")
        width_default, height_default = SIZES[config["size"]]
    else:
        width_default, height_default = SIZES["readme"]
    width, height = int(config.get("width", width_default)), int(config.get("height", height_default))
    if not (320 <= width <= 3840 and 120 <= height <= 2160):
        raise ValueError("Use width 320–3840 and height 120–2160")
    fps, seconds = int(config.get("fps", 12)), float(config.get("seconds", 4))
    if not (1 <= fps <= 30 and 0 < seconds <= 20):
        raise ValueError("Use fps 1–30 and seconds 0–20")
    count = 1 if output.suffix.lower() == ".png" else max(1, round(fps * seconds))
    base, accent = color(config.get("background", "#101426")), color(config.get("accent", "#8b7cff"))
    effect = config.get("effect", "grid")
    if effect not in ("none", "grid", "glow", "scanlines", "sheen"):
        raise ValueError("effect must be none, grid, glow, scanlines or sheen")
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
        title_font = fit_text(draw, title, int(width * .55), max(25, min(72, height // 4)), config.get("font"))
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
        if effect == "sheen" or config.get("sheen"):
            opacity = float(config.get("sheen_opacity", .7))
            if not 0 <= opacity <= 1:
                raise ValueError("sheen_opacity must be between 0 and 1")
            frame = sheen(frame, tick if count > 1 else 1, count if count > 1 else 2, color(config.get("sheen_color", "#fff1c4")), opacity=opacity)
        frames.append(frame.convert("RGB"))
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.suffix.lower() == ".gif":
        frames[0].save(output, save_all=True, append_images=frames[1:], duration=round(1000 / fps / 10) * 10, loop=0, optimize=True)
    elif output.suffix.lower() == ".png":
        frames[0].save(output)
    else:
        raise ValueError("Output must be .gif or .png")
    return {"output": str(output), "width": width, "height": height, "frames": len(frames), "effect": effect, "theme": config["theme"]}


def main() -> None:
    parser = argparse.ArgumentParser(prog="repobanner", description="Render a GitHub README banner from a JSON recipe.")
    parser.add_argument("recipe", type=Path, nargs="?", help="Optional JSON recipe; flags can create a banner directly")
    parser.add_argument("-o", "--output", type=Path, required=True, help="Output .gif or .png")
    parser.add_argument("--markdown", action="store_true", help="Print README image markup")
    parser.add_argument("--title", help="Project name")
    parser.add_argument("--tagline", help="Short subtitle")
    parser.add_argument("--theme", choices=THEMES, help="Light or dark palette")
    parser.add_argument("--size", choices=SIZES, help="Canvas preset")
    parser.add_argument("--effect", choices=("none", "grid", "glow", "scanlines", "sheen"))
    parser.add_argument("--sheen", action="store_true", help="Sweep a chrome-like reflection across the full banner")
    parser.add_argument("--sheen-color", help="Additive band color (default: #fff1c4)")
    parser.add_argument("--sheen-opacity", type=float, help="Additive band opacity 0–1 (default: 0.7)")
    parser.add_argument("--image", action="append", type=Path, help="Image/GIF layer; repeat for multiple assets")
    parser.add_argument("--fps", type=int)
    parser.add_argument("--seconds", type=float)
    args = parser.parse_args()
    config = json.loads(args.recipe.read_text(encoding="utf-8")) if args.recipe else {}
    for key in ("title", "tagline", "theme", "size", "effect", "fps", "seconds", "sheen_color", "sheen_opacity"):
        if getattr(args, key) is not None:
            config[key] = getattr(args, key)
    if args.sheen:
        config["sheen"] = True
    if args.image:
        config.setdefault("layers", [])
        for index, path in enumerate(args.image):
            canvas_width, canvas_height = SIZES.get(config.get("size", "readme"), SIZES["readme"])
            config["layers"].append({"path": str(path.resolve()), "x": int(canvas_width * .60) + index * 80, "y": int(canvas_height * .08), "width": int(canvas_width * .32), "height": int(canvas_height * .84)})
    if not config.get("title"):
        parser.error("supply --title or a recipe with title")
    for layer in config.get("layers", []):
        path = Path(layer["path"])
        if not path.is_absolute() and args.recipe:
            layer["path"] = str(args.recipe.parent / path)
    result = render(config, args.output)
    print(json.dumps(result))
    if args.markdown:
        print(f'![{config["title"]}]({args.output.as_posix()})')


if __name__ == "__main__":
    main()
