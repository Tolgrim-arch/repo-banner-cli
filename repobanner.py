"""Small, deterministic renderer for GitHub README banners."""

from __future__ import annotations

import argparse
import bisect
import io
import json
import math
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont


THEMES = {
    "dark": {"background": "#101426", "accent": "#a78bfa", "text_color": "#f5f5ff", "muted_color": "#b9aedf"},
    "light": {"background": "#f4f5fa", "accent": "#5b46bb", "text_color": "#18172b", "muted_color": "#57536c"},
}
SIZES = {"readme": (1200, 360), "wide": (1600, 500), "social": (1280, 640)}
PRESETS = {
    "pixel": {"theme": "dark", "effect": "grid", "accent": "#79d8e8", "sheen": False},
    "glass": {"theme": "dark", "effect": "glow", "accent": "#78c9e8", "sheen": True},
    "chrome": {"theme": "dark", "effect": "glow", "accent": "#a78bfa", "sheen": True},
    "minimal": {"theme": "light", "effect": "none", "accent": "#5b46bb", "sheen": False},
}


@dataclass
class Layer:
    spec: dict
    frames: list[Image.Image]
    ends_ms: list[int]
    total_ms: int
    bounds: tuple[int, int, int, int]

    @classmethod
    def load(cls, spec: dict) -> "Layer":
        image = Image.open(spec["path"])
        frames: list[Image.Image] = []
        ends: list[int] = []
        union = None
        elapsed = 0
        for index in range(getattr(image, "n_frames", 1)):
            image.seek(index)
            frame = image.convert("RGBA")
            frames.append(frame)
            elapsed += max(20, int(image.info.get("duration", 100)))
            ends.append(elapsed)
            box = frame.getchannel("A").getbbox()
            if box:
                union = box if union is None else (
                    min(union[0], box[0]), min(union[1], box[1]),
                    max(union[2], box[2]), max(union[3], box[3]),
                )
        result = cls(spec, frames, ends, elapsed, union or (0, 0, image.width, image.height))
        image.close()
        return result

    def at(self, milliseconds: int) -> Image.Image:
        index = bisect.bisect_right(self.ends_ms, milliseconds % self.total_ms)
        return self.frames[index]


def auto_layout(layers: list[Layer], width: int, height: int) -> None:
    """Fit up to six sprites in a right-side showcase without touching title space."""
    automatic = [layer for layer in layers if "x" not in layer.spec and "y" not in layer.spec]
    if not automatic:
        return
    if len(automatic) > 6:
        raise ValueError("Automatic layout supports up to six images; position additional layers explicitly")
    cols = min(3, len(automatic))
    rows = math.ceil(len(automatic) / cols)
    left = round(width * .58)
    cell_w = (width - left) / cols
    cell_h = height / rows
    for index, layer in enumerate(automatic):
        x0, y0, x1, y1 = layer.bounds
        source_w, source_h = max(1, x1 - x0), max(1, y1 - y0)
        scale = min(cell_w * .82 / source_w, cell_h * .82 / source_h)
        target_w = max(1, round(source_w * scale))
        target_h = max(1, round(source_h * scale))
        column, row = index % cols, index // cols
        layer.spec.update({
            "x": round(left + column * cell_w + (cell_w - target_w) / 2),
            "y": round(row * cell_h + (cell_h - target_h) / 2),
            "width": target_w, "height": target_h, "trim": True,
        })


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


def source_frame(layer: Layer, milliseconds: int, size: tuple[int, int]) -> Image.Image:
    frame = layer.at(milliseconds)
    if layer.spec.get("trim"):
        frame = frame.crop(layer.bounds)
    else:
        frame = frame.copy()
    scale = min(size[0] / frame.width, size[1] / frame.height)
    return frame.resize((max(1, round(frame.width * scale)), max(1, round(frame.height * scale))), Image.Resampling.NEAREST)


def sheen(image: Image.Image, tick: int, count: int, light: tuple[int, int, int], *, opacity: float = .7, speed: float = 2.0) -> Image.Image:
    """Sweep a smooth specular gradient with no visible band edges."""
    width, height = image.size
    phase = min(1.0, tick * speed / max(1, count - 1))
    center_x = -height - width * .1 + phase * (width + height * 2 + width * .2)
    scale = width / 1200
    core_sigma = max(8, 15 * scale)
    warm_sigma = max(24, 46 * scale)
    bloom_sigma = max(48, 105 * scale)
    band = Image.new("RGB", image.size)
    pixels = band.load()
    for y in range(height):
        line_x = center_x - y + height / 2
        left = max(0, int(line_x - bloom_sigma * 3))
        right = min(width, int(line_x + bloom_sigma * 3 + 1))
        for x in range(left, right):
            across = abs(x - line_x)
            core = math.exp(-.5 * (across / core_sigma) ** 2)
            warm = math.exp(-.5 * (across / warm_sigma) ** 2)
            bloom = math.exp(-.5 * (across / bloom_sigma) ** 2)
            pixels[x, y] = tuple(
                min(255, round(opacity * (
                    light[channel] * core * .95
                    + (255, 169, 40)[channel] * warm * .48
                    + (255, 88, 12)[channel] * bloom * .19
                )))
                for channel in range(3)
            )
    return ImageChops.add(image.convert("RGB"), band).convert("RGBA")


def fit_text(draw: ImageDraw.ImageDraw, text: str, max_width: int, preferred: int, path: str | None) -> ImageFont.ImageFont:
    size = preferred
    while size > 12:
        candidate = font(size, path)
        if draw.textbbox((0, 0), text, font=candidate)[2] <= max_width:
            return candidate
        size -= 2
    return font(12, path)


def resolve_theme(config: dict) -> dict:
    preset = config.get("preset")
    if preset:
        if preset not in PRESETS:
            raise ValueError("preset must be pixel, glass, chrome or minimal")
        config = {**PRESETS[preset], **config}
    theme = config.get("theme", "dark")
    if theme not in THEMES:
        raise ValueError("theme must be dark or light")
    return {**THEMES[theme], "theme": theme, **config}


def backdrop(width: int, height: int, base: tuple[int, int, int], accent: tuple[int, int, int], effect: str, tick: int) -> Image.Image:
    image = Image.new("RGB", (width, height), base)
    draw = ImageDraw.Draw(image)
    if effect in ("grid", "scanlines"):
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


def encode_gif(frames: list[Image.Image], fps: int, colors: int, max_bytes: int) -> tuple[bytes, dict]:
    if not 16 <= colors <= 256:
        raise ValueError("gif_colors must be between 16 and 256")
    if max_bytes < 0:
        raise ValueError("max_bytes cannot be negative")
    attempts = []
    for target_fps in dict.fromkeys((fps, max(1, fps * 3 // 4), max(1, fps // 2))):
        indices = [min(len(frames) - 1, round(i * fps / target_fps)) for i in range(max(1, round(len(frames) * target_fps / fps)))]
        selected = [frames[i] for i in indices]
        for palette_size in dict.fromkeys((colors, min(colors, 96), min(colors, 64), min(colors, 32))):
            sample = Image.new("RGB", (256 * min(4, len(selected)), 128))
            for i, frame in enumerate(selected[:4]):
                sample.paste(frame.resize((256, 128)), (i * 256, 0))
            palette = sample.quantize(colors=palette_size, method=Image.Quantize.FASTOCTREE)
            indexed = [frame.quantize(palette=palette, dither=Image.Dither.NONE) for frame in selected]
            stream = io.BytesIO()
            indexed[0].save(stream, format="GIF", save_all=True, append_images=indexed[1:],
                            duration=max(20, round(1000 / target_fps / 10) * 10), loop=0, optimize=True)
            data = stream.getvalue()
            attempts.append((len(data), data, {"fps": target_fps, "colors": palette_size, "frames": len(selected)}))
            if not max_bytes or len(data) <= max_bytes:
                return data, attempts[-1][2]
    smallest = min(attempts, key=lambda item: item[0])
    raise ValueError(f"Cannot meet max_bytes={max_bytes}; smallest result is {smallest[0]} bytes")


def save_preview(frames: list[Image.Image], path: Path) -> None:
    indices = [round((len(frames) - 1) * fraction) for fraction in (0, .33, .66, 1)]
    width = 480
    height = round(width * frames[0].height / frames[0].width)
    sheet = Image.new("RGB", (width * 2, (height + 24) * 2), "#171927")
    draw = ImageDraw.Draw(sheet)
    for slot, index in enumerate(indices):
        x, y = slot % 2 * width, slot // 2 * (height + 24)
        sheet.paste(frames[index].resize((width, height), Image.Resampling.LANCZOS), (x, y + 24))
        draw.text((x + 8, y + 5), f"Frame {index + 1}/{len(frames)}", fill="white")
    sheet.save(path)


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
    layers = [Layer.load(dict(spec)) for spec in config.get("layers", [])]
    auto_layout(layers, width, height)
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
        for layer in layers:
            spec = layer.spec
            x, y = int(spec.get("x", 0)), int(spec.get("y", 0))
            box = (int(spec.get("width", layer.frames[0].width)), int(spec.get("height", layer.frames[0].height)))
            offset_ms = int(spec.get("offset_ms", 0))
            art = source_frame(layer, round(tick * 1000 / fps) + offset_ms, box)
            if spec.get("opacity") is not None:
                art.putalpha(art.getchannel("A").point(lambda a: round(a * float(spec["opacity"]))))
            frame.alpha_composite(art, (x, y))
        if effect == "sheen" or config.get("sheen"):
            opacity = float(config.get("sheen_opacity", .7))
            if not 0 <= opacity <= 1:
                raise ValueError("sheen_opacity must be between 0 and 1")
            frame = sheen(frame, tick if count > 1 else .25, count if count > 1 else 2, color(config.get("sheen_color", "#fff1c4")), opacity=opacity, speed=float(config.get("sheen_speed", 2.0)))
        frames.append(frame.convert("RGB"))
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.suffix.lower() == ".gif":
        data, export = encode_gif(frames, fps, int(config.get("gif_colors", 128)), int(config.get("max_bytes", 0)))
        output.write_bytes(data)
        encoded = Image.open(io.BytesIO(data))
        exported_frames = []
        for index in range(encoded.n_frames):
            encoded.seek(index)
            exported_frames.append(encoded.convert("RGB"))
        poster = output.with_suffix(".png")
        exported_frames[len(exported_frames) // 4].save(poster)
        if config.get("preview", True):
            preview = output.with_name(output.stem + "-preview.png")
            save_preview(exported_frames, preview)
    elif output.suffix.lower() == ".png":
        frames[0].save(output)
    else:
        raise ValueError("Output must be .gif or .png")
    result = {"output": str(output), "width": width, "height": height, "frames": len(frames), "effect": effect, "theme": config["theme"], "layers": [layer.spec for layer in layers]}
    if output.suffix.lower() == ".gif":
        result.update({"bytes": len(data), "gif_colors": export["colors"], "export_fps": export["fps"], "export_frames": len(exported_frames), "poster": str(poster)})
        if config.get("preview", True):
            result["preview"] = str(preview)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(prog="repobanner", description="Compose a GitHub README banner from images or a JSON recipe.")
    parser.add_argument("recipe", type=Path, nargs="?", help="Optional JSON recipe; flags can create a banner directly")
    parser.add_argument("-o", "--output", type=Path, required=True, help="Output .gif or .png")
    parser.add_argument("--markdown", action="store_true", help="Print README image markup")
    parser.add_argument("--title", help="Project name")
    parser.add_argument("--tagline", help="Short subtitle")
    parser.add_argument("--theme", choices=THEMES, help="Light or dark palette")
    parser.add_argument("--preset", choices=PRESETS, help="Complete visual preset")
    parser.add_argument("--size", choices=SIZES, help="Canvas preset")
    parser.add_argument("--effect", choices=("none", "grid", "glow", "scanlines", "sheen"))
    parser.add_argument("--sheen", action="store_true", help="Sweep a chrome-like reflection across the full banner")
    parser.add_argument("--sheen-color", help="Specular highlight color (default: #fff1c4)")
    parser.add_argument("--sheen-opacity", type=float, help="Specular intensity 0–1 (default: 0.7)")
    parser.add_argument("--sheen-speed", type=float, help="Sweep speed multiplier (default: 2)")
    parser.add_argument("--image", action="append", type=Path, help="Image/GIF layer; repeat for multiple assets")
    parser.add_argument("--fps", type=int)
    parser.add_argument("--seconds", type=float)
    parser.add_argument("--gif-colors", type=int, help="Maximum GIF palette colors (16–256)")
    parser.add_argument("--max-bytes", type=int, help="GIF size budget; reduces colors and frame rate when needed")
    parser.add_argument("--no-preview", action="store_true", help="Skip four-frame review sheet")
    args = parser.parse_args()
    config = json.loads(args.recipe.read_text(encoding="utf-8")) if args.recipe else {}
    for key in ("title", "tagline", "theme", "preset", "size", "effect", "fps", "seconds", "sheen_color", "sheen_opacity", "sheen_speed", "gif_colors", "max_bytes"):
        if getattr(args, key) is not None:
            config[key] = getattr(args, key)
    if args.sheen:
        config["sheen"] = True
    if args.image:
        config.setdefault("layers", [])
        for path in args.image:
            config["layers"].append({"path": str(path.resolve())})
    if args.no_preview:
        config["preview"] = False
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
