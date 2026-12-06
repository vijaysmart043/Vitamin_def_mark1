"""Shared, versioned image preprocessing for training and inference."""

from io import BytesIO
from pathlib import Path
import warnings

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError


PREPROCESSING_VERSION = "rgb-exif-bilinear-f32-0-255-v1"
MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_IMAGE_PIXELS = 20_000_000
SUPPORTED_FORMATS = {"JPEG", "PNG"}


def _coerce_image_bytes(image_bytes):
    if isinstance(image_bytes, np.ndarray):
        if image_bytes.ndim != 0:
            raise ValueError("Invalid image data.")
        image_bytes = image_bytes.item()

    if isinstance(image_bytes, np.bytes_):
        image_bytes = bytes(image_bytes)
    elif isinstance(image_bytes, memoryview):
        image_bytes = image_bytes.tobytes()
    elif isinstance(image_bytes, bytearray):
        image_bytes = bytes(image_bytes)

    if not isinstance(image_bytes, bytes) or not image_bytes:
        raise ValueError("Invalid image data.")

    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise ValueError("Image must be 10 MB or smaller.")

    return image_bytes


def decode_validated_image(image_bytes):
    """Decode a bounded JPEG/PNG and return its EXIF-corrected RGB pixels."""
    image_bytes = _coerce_image_bytes(image_bytes)

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)

            stream = BytesIO(image_bytes)
            with Image.open(stream) as image:
                if image.format not in SUPPORTED_FORMATS:
                    raise ValueError("Only JPEG and PNG images are supported.")

                width, height = image.size
                if (
                    width <= 0
                    or height <= 0
                    or width * height > MAX_IMAGE_PIXELS
                ):
                    raise ValueError("Image dimensions are too large.")

                image.verify()

            stream.seek(0)
            with Image.open(stream) as image:
                corrected = ImageOps.exif_transpose(image)
                corrected.load()
                return corrected.convert("RGB").copy()

    except (
        UnidentifiedImageError,
        OSError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ) as exc:
        raise ValueError("The file is not a valid or supported image.") from exc


def preprocess_image_bytes(image_bytes, height, width):
    """Return one RGB image as float32 pixels in the raw [0, 255] range."""
    if (
        not isinstance(height, int)
        or isinstance(height, bool)
        or not isinstance(width, int)
        or isinstance(width, bool)
        or height <= 0
        or width <= 0
    ):
        raise ValueError("Invalid model input dimensions.")

    image = decode_validated_image(image_bytes)
    resampling = getattr(Image, "Resampling", Image)
    resized = image.resize(
        (width, height),
        resample=resampling.BILINEAR,
    )
    pixels = np.asarray(resized, dtype=np.float32)

    if (
        pixels.shape != (height, width, 3)
        or not np.all(np.isfinite(pixels))
        or np.any(pixels < 0)
        or np.any(pixels > 255)
    ):
        raise ValueError("Image preprocessing produced invalid pixels.")

    return pixels


def preprocess_image_path(image_path, input_size):
    """Read and preprocess a stored image using the shared contract."""
    path = Path(image_path)

    try:
        with path.open("rb") as image_file:
            image_bytes = image_file.read(MAX_IMAGE_BYTES + 1)
        if len(image_bytes) > MAX_IMAGE_BYTES:
            raise ValueError("Image must be 10 MB or smaller.")
    except OSError as exc:
        raise ValueError("The uploaded image could not be read.") from exc

    if not isinstance(input_size, (tuple, list)) or len(input_size) != 2:
        raise ValueError("Invalid model input dimensions.")

    height, width = input_size
    return preprocess_image_bytes(image_bytes, height, width)
