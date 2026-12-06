import io
import struct
import unittest
import zlib

import numpy as np
from PIL import Image

from app.services.image_preprocessing import (
    PREPROCESSING_VERSION,
    MAX_IMAGE_BYTES,
    decode_validated_image,
    preprocess_image_bytes,
)


class ImagePreprocessingTests(unittest.TestCase):
    def make_png(self, size=(3, 2), color=(10, 20, 30)):
        output = io.BytesIO()
        Image.new("RGB", size, color).save(output, format="PNG")
        return output.getvalue()

    def make_rgba_checkerboard_png(self):
        image = Image.new("RGBA", (2, 2))
        image.putdata([
            (255, 0, 0, 0),
            (0, 255, 0, 64),
            (0, 0, 255, 128),
            (255, 255, 255, 255),
        ])
        output = io.BytesIO()
        image.save(output, format="PNG")
        return output.getvalue()

    def test_preprocessing_returns_expected_float32_raw_pixels(self):
        pixels = preprocess_image_bytes(self.make_png(), height=4, width=5)

        self.assertEqual(pixels.shape, (4, 5, 3))
        self.assertEqual(pixels.dtype, np.float32)
        self.assertTrue(np.all(np.isfinite(pixels)))
        self.assertGreaterEqual(float(pixels.min()), 0.0)
        self.assertLessEqual(float(pixels.max()), 255.0)
        np.testing.assert_allclose(pixels[0, 0], [10, 20, 30])
        self.assertEqual(
            PREPROCESSING_VERSION,
            "rgb-exif-bilinear-f32-0-255-v1",
        )

    def test_rgba_input_is_rgb_and_bilinear_pixels_are_exact(self):
        pixels = preprocess_image_bytes(
            self.make_rgba_checkerboard_png(),
            height=3,
            width=3,
        )

        self.assertEqual(pixels.shape, (3, 3, 3))
        self.assertEqual(pixels.dtype, np.float32)
        self.assertTrue(np.all(np.isfinite(pixels)))
        self.assertGreaterEqual(float(pixels.min()), 0.0)
        self.assertLessEqual(float(pixels.max()), 255.0)
        np.testing.assert_array_equal(pixels[0, 0], [255, 0, 0])
        np.testing.assert_array_equal(pixels[0, 2], [0, 255, 0])
        np.testing.assert_array_equal(pixels[2, 0], [0, 0, 255])
        np.testing.assert_array_equal(pixels[2, 2], [255, 255, 255])
        np.testing.assert_array_equal(pixels[1, 1], [128, 128, 128])

    def test_preprocessing_applies_exif_orientation_before_resize(self):
        image = Image.new("RGB", (2, 3))
        image.putdata([
            (10, 1, 1),
            (20, 2, 2),
            (30, 3, 3),
            (40, 4, 4),
            (50, 5, 5),
            (60, 6, 6),
        ])
        exif = image.getexif()
        exif[274] = 6
        output = io.BytesIO()
        image.save(output, format="PNG", exif=exif)

        image_bytes = output.getvalue()
        oriented = decode_validated_image(image_bytes)
        self.assertEqual(oriented.size, (3, 2))

        pixels = preprocess_image_bytes(
            image_bytes,
            height=2,
            width=3,
        )

        expected = np.array([
            [(50, 5, 5), (30, 3, 3), (10, 1, 1)],
            [(60, 6, 6), (40, 4, 4), (20, 2, 2)],
        ], dtype=np.float32)
        self.assertEqual(pixels.shape, (2, 3, 3))
        self.assertEqual(pixels.dtype, np.float32)
        self.assertTrue(np.all(np.isfinite(pixels)))
        self.assertGreaterEqual(float(pixels.min()), 0.0)
        self.assertLessEqual(float(pixels.max()), 255.0)
        np.testing.assert_array_equal(pixels, expected)

    def test_preprocessing_rejects_unsupported_or_corrupt_content(self):
        with self.assertRaises(ValueError):
            preprocess_image_bytes(b"not an image", height=4, width=4)

        bmp = io.BytesIO()
        Image.new("RGB", (2, 2)).save(bmp, format="BMP")
        with self.assertRaises(ValueError):
            preprocess_image_bytes(bmp.getvalue(), height=4, width=4)

        with self.assertRaises(ValueError):
            preprocess_image_bytes(
                b"x" * (MAX_IMAGE_BYTES + 1),
                height=4,
                width=4,
            )

    def test_preprocessing_rejects_images_over_the_pixel_limit(self):
        def chunk(chunk_type, data):
            return (
                struct.pack(">I", len(data))
                + chunk_type
                + data
                + struct.pack(">I", zlib.crc32(chunk_type + data) & 0xFFFFFFFF)
            )

        header = struct.pack(">IIBBBBB", 5000, 5000, 8, 2, 0, 0, 0)
        oversized_png = (
            b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", header)
            + chunk(b"IEND", b"")
        )

        with self.assertRaisesRegex(ValueError, "dimensions are too large"):
            preprocess_image_bytes(oversized_png, height=4, width=4)

    def test_preprocessing_rejects_invalid_dimensions(self):
        with self.assertRaises(ValueError):
            preprocess_image_bytes(self.make_png(), height=0, width=4)


if __name__ == "__main__":
    unittest.main()
