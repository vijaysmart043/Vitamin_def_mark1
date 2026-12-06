import ast
import importlib.util
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from app.services.image_preprocessing import preprocess_image_path


HAS_TENSORFLOW = importlib.util.find_spec("tensorflow") is not None
REPOSITORY_ROOT = Path(__file__).resolve().parent


def _function_node(module, function_name):
    return next(
        node
        for node in ast.walk(module)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == function_name
    )


def _call_name(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = _call_name(node.value)
        return "{}.{}".format(base, node.attr) if base else node.attr
    return ""


def _calls(function_node):
    return [
        _call_name(node.func)
        for node in ast.walk(function_node)
        if isinstance(node, ast.Call)
    ]


class StaticPreprocessingContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.architectures = ast.parse(
            (
                REPOSITORY_ROOT
                / "training"
                / "src"
                / "model_architectures.py"
            ).read_text(encoding="utf-8-sig")
        )
        cls.training_pipeline = ast.parse(
            (
                REPOSITORY_ROOT
                / "training"
                / "src"
                / "data_pipeline.py"
            ).read_text(encoding="utf-8-sig")
        )
        cls.inference_service = ast.parse(
            (
                REPOSITORY_ROOT
                / "app"
                / "model_service.py"
            ).read_text(encoding="utf-8-sig")
        )

    def test_training_and_inference_use_shared_raw_preprocessor(self):
        training_calls = [
            _call_name(node.func)
            for node in ast.walk(self.training_pipeline)
            if isinstance(node, ast.Call)
        ]
        inference_calls = [
            _call_name(node.func)
            for node in ast.walk(self.inference_service)
            if isinstance(node, ast.Call)
        ]

        self.assertIn("preprocess_image_bytes", training_calls)
        self.assertIn("preprocess_image_path", inference_calls)
        self.assertNotIn(
            "tf.keras.applications.mobilenet_v2.preprocess_input",
            inference_calls,
        )

    def test_custom_cnn_has_no_input_rescaling_layer(self):
        calls = _calls(
            _function_node(self.architectures, "build_custom_cnn")
        )

        self.assertIn("layers.Input", calls)
        self.assertFalse(any(name.endswith(".Rescaling") for name in calls))
        self.assertFalse(any(name.endswith(".preprocess_input") for name in calls))

    def test_mobilenet_normalizes_once_inside_the_model_graph(self):
        calls = _calls(
            _function_node(self.architectures, "build_mobilenet_v2")
        )

        self.assertEqual(
            calls.count(
                "tf.keras.applications.mobilenet_v2.preprocess_input"
            ),
            1,
        )
        self.assertFalse(any(name.endswith(".Rescaling") for name in calls))

    def test_efficientnet_receives_raw_pixels_without_external_rescaling(self):
        calls = _calls(
            _function_node(self.architectures, "build_efficientnet_b0")
        )

        self.assertEqual(
            calls.count("tf.keras.applications.EfficientNetB0"),
            1,
        )
        self.assertFalse(any(name.endswith(".Rescaling") for name in calls))
        self.assertFalse(
            any(name.endswith(".preprocess_input") for name in calls)
        )


@unittest.skipUnless(
    HAS_TENSORFLOW,
    "TensorFlow is not installed in the current environment.",
)
class TrainingPreprocessingParityTests(unittest.TestCase):
    def test_training_validation_pixels_match_inference_preprocessing(self):
        import pandas as pd
        import tensorflow as tf

        from training.src.data_pipeline import build_datasets

        with tempfile.TemporaryDirectory() as directory:
            rgba_path = Path(directory) / "rgba-checkerboard.png"
            rgba = Image.new("RGBA", (2, 2))
            rgba.putdata([
                (255, 0, 0, 0),
                (0, 255, 0, 64),
                (0, 0, 255, 128),
                (255, 255, 255, 255),
            ])
            rgba.save(rgba_path, format="PNG")

            oriented_path = Path(directory) / "exif-oriented.png"
            oriented = Image.new("RGB", (2, 3))
            oriented.putdata([
                (10, 1, 1),
                (20, 2, 2),
                (30, 3, 3),
                (40, 4, 4),
                (50, 5, 5),
                (60, 6, 6),
            ])
            exif = oriented.getexif()
            exif[274] = 6
            oriented.save(oriented_path, format="PNG", exif=exif)

            image_paths = [rgba_path, oriented_path]
            manifest = pd.DataFrame([
                {
                    "image_path": str(image_path),
                    "target_class": "Fixture class",
                    "partition": partition,
                }
                for image_path in image_paths
                for partition in ("train", "validation", "test")
            ])
            config = {
                "image": {"height": 5, "width": 6, "channels": 3},
                "training": {"batch_size": 1},
                "reproducibility": {"random_seed": 42},
            }

            datasets = build_datasets(
                manifest,
                ["Fixture class"],
                config,
            )
            for (actual, _), image_path in zip(
                datasets["validation"],
                image_paths,
            ):
                expected = preprocess_image_path(image_path, (5, 6))
                self.assertEqual(actual.dtype, tf.float32)
                self.assertEqual(tuple(actual.shape), (1, 5, 6, 3))
                np.testing.assert_array_equal(actual.numpy()[0], expected)


if __name__ == "__main__":
    unittest.main()
