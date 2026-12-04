"""
Synthetic pipeline smoke test.

Uses random, non-medical image arrays only.
Does not access the project dataset.
Does not save a production model or approve training.
Run in Google Colab with TensorFlow installed.
"""

import numpy as np
import tensorflow as tf

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "training" / "src"))

from model_architectures import build_model, load_configuration


def main():
    print("===== SYNTHETIC PIPELINE SMOKE TEST =====")
    print("Data source: Generated random arrays")
    print("Medical dataset accessed: NO")
    print("Production model generated: NO")

    config, labels = load_configuration()

    height = config["image"]["height"]
    width = config["image"]["width"]
    channels = config["image"]["channels"]
    num_classes = labels["num_classes"]

    tf.keras.utils.set_random_seed(
        config["reproducibility"]["random_seed"]
    )

    synthetic_images = tf.random.uniform(
        shape=(2, height, width, channels),
        minval=0,
        maxval=255,
        dtype=tf.float32
    )

    architectures = [
        "custom_cnn",
        "mobilenet_v2",
        "efficientnet_b0"
    ]

    for architecture in architectures:
        print(f"\nTesting: {architecture}")

        model = build_model(
            architecture,
            pretrained=False
        )

        predictions = model(
            synthetic_images,
            training=False
        ).numpy()

        assert predictions.shape == (2, num_classes)
        assert np.isfinite(predictions).all()
        assert np.allclose(
            predictions.sum(axis=1),
            1.0,
            atol=1e-4
        )

        print("Input shape:", synthetic_images.shape)
        print("Output shape:", predictions.shape)
        print("Probability validation: PASS")
        print("Architecture test: PASS")

        del model
        tf.keras.backend.clear_session()

    print("\nSYNTHETIC SMOKE TEST: PASSED")
    print("Real-data training authorization: NOT CHANGED")
    print("Clinical validation: NOT PERFORMED")


if __name__ == "__main__":
    main()
