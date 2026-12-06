import importlib.util
import unittest

import numpy as np


HAS_TENSORFLOW = importlib.util.find_spec("tensorflow") is not None


@unittest.skipUnless(
    HAS_TENSORFLOW,
    "TensorFlow is not installed in the current environment.",
)
class GradCamModelContractTests(unittest.TestCase):
    def test_nested_spatial_feature_model_produces_finite_heatmap(self):
        import tensorflow as tf

        from training.src.grad_cam import generate_gradcam

        feature_input = tf.keras.Input(shape=(16, 16, 3))
        features = tf.keras.layers.Conv2D(
            4,
            3,
            padding="same",
            activation="relu",
        )(feature_input)
        feature_model = tf.keras.Model(
            feature_input,
            features,
            name="nested_feature_model",
        )

        image_input = tf.keras.Input(shape=(16, 16, 3))
        x = feature_model(image_input)
        x = tf.keras.layers.GlobalAveragePooling2D()(x)
        output = tf.keras.layers.Dense(2, activation="softmax")(x)
        model = tf.keras.Model(image_input, output)

        heatmap = generate_gradcam(
            model,
            np.ones((1, 16, 16, 3), dtype=np.float32),
            class_index=0,
        )

        self.assertEqual(heatmap.shape, (16, 16))
        self.assertTrue(np.all(np.isfinite(heatmap)))
        self.assertGreater(float(heatmap.max()), 0)


if __name__ == "__main__":
    unittest.main()
