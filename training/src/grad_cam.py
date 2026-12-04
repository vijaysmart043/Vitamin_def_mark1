"""Grad-CAM utilities for experimental image-classification models."""

import tensorflow as tf
import numpy as np


def find_last_conv_layer(model):
    """Find the last convolutional layer in a model."""
    for layer in reversed(model.layers):
        if isinstance(layer, tf.keras.layers.Conv2D):
            return layer.name

        if isinstance(layer, tf.keras.Model):
            try:
                return find_last_conv_layer(layer)
            except ValueError:
                continue

    raise ValueError("No convolutional layer found.")


def generate_gradcam(model, image, class_index=None, layer_name=None):
    """
    Generate a normalized Grad-CAM heatmap.

    image: RGB tensor/array shaped (1, height, width, 3).
    class_index: output class index; defaults to the highest score.
    """
    image = tf.convert_to_tensor(image, dtype=tf.float32)

    if len(image.shape) != 4 or image.shape[0] != 1:
        raise ValueError("Expected one image with batch shape (1,H,W,3).")

    if layer_name is None:
        layer_name = find_last_conv_layer(model)

    target_layer = model.get_layer(layer_name)

    grad_model = tf.keras.Model(
        inputs=model.inputs,
        outputs=[target_layer.output, model.output]
    )

    with tf.GradientTape() as tape:
        feature_maps, predictions = grad_model(image, training=False)

        if class_index is None:
            class_index = tf.argmax(predictions[0])

        class_score = predictions[:, class_index]

    gradients = tape.gradient(class_score, feature_maps)

    if gradients is None:
        raise ValueError("Gradients could not be calculated.")

    weights = tf.reduce_mean(gradients, axis=(1, 2))

    heatmap = tf.reduce_sum(
        feature_maps * weights[:, tf.newaxis, tf.newaxis, :],
        axis=-1
    )

    heatmap = tf.nn.relu(heatmap)[0]
    maximum = tf.reduce_max(heatmap)

    heatmap = tf.where(
        maximum > 0,
        heatmap / maximum,
        tf.zeros_like(heatmap)
    )

    return heatmap.numpy()


def resize_heatmap(heatmap, target_height, target_width):
    """Resize a Grad-CAM heatmap to image dimensions."""
    resized = tf.image.resize(
        heatmap[..., np.newaxis],
        (target_height, target_width),
        method="bilinear"
    )

    return tf.squeeze(resized, axis=-1).numpy()
