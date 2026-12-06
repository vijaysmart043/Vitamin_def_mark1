"""Content-based validation for private reference-library images."""

from io import BytesIO
import warnings

from PIL import Image, ImageOps, UnidentifiedImageError


MAX_REFERENCE_IMAGE_BYTES = 10 * 1024 * 1024
MAX_REFERENCE_IMAGE_PIXELS = 20_000_000
SUPPORTED_REFERENCE_FORMATS = frozenset({"JPEG", "PNG", "WEBP"})


def _is_truncated_error(error):
    message = str(error).casefold()
    return any(token in message for token in (
        "truncated",
        "unexpected end",
        "end of file",
        "not enough data",
        "premature end",
    ))


def validate_reference_image(image_bytes):
    """Return detected format, dimensions, integrity status, and detail."""
    image_format = ""
    width = 0
    height = 0

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            stream = BytesIO(image_bytes)
            with Image.open(stream) as image:
                image_format = image.format or ""
                width, height = image.size
                if width <= 0 or height <= 0:
                    return (
                        image_format,
                        width,
                        height,
                        "CORRUPT_IMAGE",
                        "Invalid image dimensions.",
                    )
                if width * height > MAX_REFERENCE_IMAGE_PIXELS:
                    return (
                        image_format,
                        width,
                        height,
                        "PIXEL_LIMIT_EXCEEDED",
                        "Exceeds the 20-million-pixel reference limit.",
                    )
                if len(image_bytes) > MAX_REFERENCE_IMAGE_BYTES:
                    return (
                        image_format,
                        width,
                        height,
                        "OVERSIZE",
                        "Exceeds the 10 MB reference limit.",
                    )
                image.verify()

            stream.seek(0)
            with Image.open(stream) as image:
                image.load()

        if image_format not in SUPPORTED_REFERENCE_FORMATS:
            return (
                image_format,
                width,
                height,
                "UNSUPPORTED_FORMAT",
                "Supported formats are JPEG, PNG, and WEBP.",
            )
        return image_format, width, height, "VALID", ""
    except UnidentifiedImageError as error:
        return (
            image_format,
            width,
            height,
            "NON_IMAGE",
            "Pillow could not identify image content.",
        )
    except (Image.DecompressionBombError, Image.DecompressionBombWarning):
        return (
            image_format,
            width,
            height,
            "PIXEL_LIMIT_EXCEEDED",
            "Image exceeds Pillow's decompression safety limit.",
        )
    except (OSError, SyntaxError, ValueError) as error:
        if _is_truncated_error(error):
            status = "TRUNCATED_IMAGE"
            detail = "Image data ended before decoding completed."
        elif image_format:
            status = "CORRUPT_IMAGE"
            detail = "Image content failed integrity validation."
        else:
            status = "NON_IMAGE"
            detail = "Pillow could not identify image content."
        return image_format, width, height, status, detail


def decode_reference_image(image_bytes):
    """Decode bounded JPEG, PNG, or WEBP bytes for reference comparison."""
    image_format, _, _, status, detail = validate_reference_image(image_bytes)
    if status != "VALID":
        raise ValueError(
            "Reference image is not valid ({}): {}".format(status, detail)
        )

    stream = BytesIO(image_bytes)
    with Image.open(stream) as image:
        corrected = ImageOps.exif_transpose(image)
        corrected.load()
        return image_format, corrected.convert("RGB").copy()
