"""Grad-CAM utilities for experimental image-classification models."""

import tensorflow as tf
import numpy as np


def find_last_conv_layer(model):
    """Find a final spatial feature layer usable by Grad-CAM."""
    for layer in reversed(model.layers):
        if isinstance(layer, tf.keras.layers.Conv2D):
            return layer.name

        if isinstance(layer, tf.keras.Model):
            output_shape = getattr(layer, "output_shape", None)
            if (
                isinstance(output_shape, tuple)
                and len(output_shape) == 4
            ):
                return layer.name

            try:
                return find_last_conv_layer(layer)
            except ValueError:
                continue

    raise ValueError("No spatial feature layer found.")


def generate_gradcam(model, image, class_index=None, layer_name=None):
    """
    Generate a normalized Grad-CAM heatmap.

    image: RGB tensor/array shaped (1, height, width, 3).
    class_index: output class index; defaults to the highest score.
    """
    image = tf.convert_to_tensor(image, dtype=tf.float32)

    if image.shape.rank != 4 or image.shape[0] != 1:
        raise ValueError("Expected one image with batch shape (1,H,W,3).")

    if image.shape[-1] != 3:
        raise ValueError("Grad-CAM requires an RGB input image.")

    if not bool(tf.reduce_all(tf.math.is_finite(image)).numpy()):
        raise ValueError("Grad-CAM input contains non-finite values.")

    if layer_name is None:
        layer_name = find_last_conv_layer(model)

    target_layer = model.get_layer(layer_name)
    if len(target_layer.output.shape) != 4:
        raise ValueError("Grad-CAM target must be a spatial feature layer.")

    grad_model = tf.keras.Model(
        inputs=model.inputs,
        outputs=[target_layer.output, model.output]
    )

    with tf.GradientTape() as tape:
        feature_maps, predictions = grad_model(image, training=False)

        if predictions.shape.rank != 2 or predictions.shape[0] != 1:
            raise ValueError("Model output must contain one class-score row.")
        if not bool(
            tf.reduce_all(tf.math.is_finite(predictions)).numpy()
        ):
            raise ValueError("Model output contains non-finite values.")

        if class_index is None:
            class_index = tf.argmax(predictions[0])
        elif (
            not isinstance(class_index, (int, np.integer))
            or isinstance(class_index, bool)
            or class_index < 0
            or class_index >= int(predictions.shape[-1])
        ):
            raise ValueError("Grad-CAM class index is out of range.")

        class_score = predictions[:, class_index]

    gradients = tape.gradient(class_score, feature_maps)

    if gradients is None:
        raise ValueError("Gradients could not be calculated.")

    if (
        feature_maps.shape.rank != 4
        or gradients.shape != feature_maps.shape
        or not bool(
            tf.reduce_all(tf.math.is_finite(feature_maps)).numpy()
        )
        or not bool(
            tf.reduce_all(tf.math.is_finite(gradients)).numpy()
        )
    ):
        raise ValueError("Grad-CAM feature maps or gradients are invalid.")

    weights = tf.reduce_mean(gradients, axis=(1, 2))

    heatmap = tf.reduce_sum(
        feature_maps * weights[:, tf.newaxis, tf.newaxis, :],
        axis=-1
    )

    heatmap = tf.nn.relu(heatmap)[0]
    maximum = tf.reduce_max(heatmap)

    if not bool(tf.math.is_finite(maximum).numpy()) or float(maximum.numpy()) <= 0:
        raise ValueError("Grad-CAM produced no positive activation.")

    normalized = (heatmap / maximum).numpy()
    if not np.all(np.isfinite(normalized)):
        raise ValueError("Grad-CAM produced non-finite heatmap values.")

    return normalized


def resize_heatmap(heatmap, target_height, target_width):
    """Resize a Grad-CAM heatmap to image dimensions."""
    heatmap = np.asarray(heatmap, dtype=np.float32)
    if (
        heatmap.ndim != 2
        or target_height <= 0
        or target_width <= 0
        or not np.all(np.isfinite(heatmap))
    ):
        raise ValueError("Invalid Grad-CAM heatmap or output dimensions.")

    resized = tf.image.resize(
        heatmap[..., np.newaxis],
        (target_height, target_width),
        method="bilinear"
    )

    output = tf.squeeze(resized, axis=-1).numpy()
    if not np.all(np.isfinite(output)):
        raise ValueError("Resized Grad-CAM heatmap is non-finite.")
    return output
