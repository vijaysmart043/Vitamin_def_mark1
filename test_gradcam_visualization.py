import unittest

import numpy as np

from app.services.gradcam import colorize_heatmap


class GradCamVisualizationTests(unittest.TestCase):
    def test_heatmap_colorization_returns_rgb_image(self):
        image = colorize_heatmap(np.array([[0.0, 0.5], [0.75, 1.0]]))

        self.assertEqual(image.mode, "RGB")
        self.assertEqual(image.size, (2, 2))

    def test_heatmap_colorization_rejects_non_finite_values(self):
        with self.assertRaises(ValueError):
            colorize_heatmap(np.array([[float("nan")]], dtype=np.float32))


if __name__ == "__main__":
    unittest.main()
