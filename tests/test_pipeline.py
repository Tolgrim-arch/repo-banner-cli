import tempfile
import unittest
from pathlib import Path

from PIL import Image

from repobanner import Layer, auto_layout, render


class BannerPipelineTests(unittest.TestCase):
    def test_source_gif_uses_real_frame_durations(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "uneven.gif"
            frames = [Image.new("RGBA", (8, 8), color) for color in ("red", "blue")]
            frames[0].save(path, save_all=True, append_images=frames[1:], duration=[100, 300], loop=0)
            layer = Layer.load({"path": str(path)})
            self.assertEqual(layer.ends_ms, [100, 400])
            self.assertEqual(layer.at(50).getpixel((0, 0))[:3], (255, 0, 0))
            self.assertEqual(layer.at(200).getpixel((0, 0))[:3], (0, 0, 255))
            self.assertEqual(layer.at(450).getpixel((0, 0))[:3], (255, 0, 0))

    def test_auto_layout_reserves_title_and_separates_assets(self):
        with tempfile.TemporaryDirectory() as directory:
            layers = []
            for index in range(3):
                path = Path(directory) / f"asset-{index}.png"
                Image.new("RGBA", (40 + index * 20, 60), "red").save(path)
                layers.append(Layer.load({"path": str(path)}))
            auto_layout(layers, 1200, 360)
            rectangles = [(layer.spec["x"], layer.spec["y"], layer.spec["x"] + layer.spec["width"], layer.spec["y"] + layer.spec["height"]) for layer in layers]
            self.assertTrue(all(left >= 696 for left, _, _, _ in rectangles))
            self.assertTrue(all(right <= next_left for (_, _, right, _), (next_left, _, _, _) in zip(rectangles, rectangles[1:])))

    def test_gif_exports_cover_and_matching_preview(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "banner.gif"
            result = render({"title": "Demo", "width": 320, "height": 120, "fps": 4, "seconds": 1, "effect": "none", "max_bytes": 20000}, output)
            self.assertLessEqual(result["bytes"], 20000)
            self.assertTrue(Path(result["poster"]).is_file())
            self.assertTrue(Path(result["preview"]).is_file())
            with Image.open(output) as image:
                self.assertEqual(image.n_frames, result["export_frames"])


if __name__ == "__main__":
    unittest.main()
