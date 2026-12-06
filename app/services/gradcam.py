"""Safe image-overlay generation for the existing Grad-CAM utility."""

import numpy as np
from PIL import Image


SUPPORTED_ARCHITECTURES = {
    "custom_cnn",
    "mobilenet_v2",
    "efficientnet_b0",
}


def colorize_heatmap(heatmap):
    """Map a finite normalized heatmap to an RGB heatmap image."""
    values = np.asarray(heatmap, dtype=np.float32)
    if (
        values.ndim != 2
        or not np.all(np.isfinite(values))
        or np.any(values < 0)
        or np.any(values > 1)
    ):
        raise ValueError("Grad-CAM heatmap values are invalid.")

    red = np.clip(1.5 * values, 0, 1)
    green = np.clip(1.5 - np.abs(2 * values - 1) * 1.5, 0, 1)
    blue = np.clip(1.5 * (1 - values), 0, 1)
    rgb = np.stack((red, green, blue), axis=-1)
    return Image.fromarray(np.round(rgb * 255).astype(np.uint8))


def create_gradcam_overlay(model, image_array, class_index, architecture):
    """Return a resized RGB overlay for a verified model prediction."""
    if architecture not in SUPPORTED_ARCHITECTURES:
        raise ValueError("Grad-CAM is unsupported for this architecture.")

    image_array = np.asarray(image_array, dtype=np.float32)
    if (
        image_array.ndim != 3
        or image_array.shape[-1] != 3
        or not np.all(np.isfinite(image_array))
        or np.any(image_array < 0)
        or np.any(image_array > 255)
    ):
        raise ValueError("Grad-CAM requires valid preprocessed RGB pixels.")

    from training.src.grad_cam import generate_gradcam, resize_heatmap

    heatmap = generate_gradcam(
        model,
        np.expand_dims(image_array, axis=0),
        class_index=class_index,
    )
    heatmap = resize_heatmap(
        heatmap,
        target_height=image_array.shape[0],
        target_width=image_array.shape[1],
    )

    base = Image.fromarray(np.round(image_array).astype(np.uint8))
    overlay = Image.blend(base, colorize_heatmap(heatmap), alpha=0.4)
    return overlay
