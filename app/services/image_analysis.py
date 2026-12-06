"""Fail-closed orchestration for experimental, area-specific image analysis."""

from pathlib import Path

from flask import current_app

from app.model_service import get_model_status
from app.services.body_areas import BODY_AREA_LABELS
from app.services.dataset_image_search import search_dataset_images
from app.services.image_preprocessing import (
    MAX_IMAGE_BYTES,
    decode_validated_image,
)


INSUFFICIENT_VALIDATED_MODEL = "INSUFFICIENT_VALIDATED_MODEL"
IMAGE_NOT_SUITABLE = "IMAGE_NOT_SUITABLE"
MODEL_UNAVAILABLE = "MODEL_UNAVAILABLE"
RESEARCH_DISCLAIMER = (
    "VitaScan AI is an academic research and educational prototype. "
    "Its image analysis is experimental and is not a medical diagnosis. "
    "Visual similarity does not establish vitamin deficiency. Clinical "
    "confirmation requires appropriate professional evaluation and "
    "investigations."
)

# Each modality has an explicit slot. No slot is populated until an approved
# model contract and a compatible analysis pipeline are available.
BODY_AREA_PIPELINES = {
    area: None for area in BODY_AREA_LABELS
}


def _read_upload(upload):
    upload_root = Path(current_app.config["UPLOAD_FOLDER"]).resolve(strict=True)
    stored_name = str(upload.stored_filename or "")
    filename = Path(stored_name)
    if (
        not stored_name
        or filename.name != stored_name
        or filename.is_absolute()
        or filename.drive
        or filename.root
        or "/" in stored_name
        or "\\" in stored_name
    ):
        raise ValueError("The uploaded image path is invalid.")

    image_path = (upload_root / filename).resolve(strict=True)
    try:
        image_path.relative_to(upload_root)
    except ValueError as exc:
        raise ValueError("The uploaded image path is invalid.") from exc
    if not image_path.is_file():
        raise ValueError("The uploaded image is not a regular file.")

    with image_path.open("rb") as image_file:
        image_bytes = image_file.read(MAX_IMAGE_BYTES + 1)
    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise ValueError("The uploaded image exceeds the size limit.")

    decode_validated_image(image_bytes)
    return image_bytes


def body_area_model_status(body_area, model_status):
    """Resolve model availability without falling back to another modality."""
    if body_area not in BODY_AREA_LABELS:
        raise ValueError("Unsupported body area.")

    declared = model_status.get("supported_modalities")
    if not isinstance(declared, list) or body_area not in declared:
        return (
            INSUFFICIENT_VALIDATED_MODEL,
            "No approved model contract validates this body area.",
        )

    if not model_status.get("available", False):
        return (
            MODEL_UNAVAILABLE,
            "The validated model for this body area is unavailable.",
        )

    if not callable(BODY_AREA_PIPELINES.get(body_area)):
        return (
            INSUFFICIENT_VALIDATED_MODEL,
            "No compatible analysis pipeline is configured for this body area.",
        )

    return None, "A compatible, validated model pipeline is available."


def analyze_upload(upload, body_area):
    """Validate an owned upload, search references, and fail closed on models."""
    if body_area not in BODY_AREA_LABELS:
        raise ValueError("Unsupported body area.")

    result = {
        "upload_id": upload.id,
        "body_area": body_area,
        "body_area_label": BODY_AREA_LABELS[body_area],
        "image_validation_status": IMAGE_NOT_SUITABLE,
        "image_validation_message": "The stored image could not be validated.",
        "dataset_matches": {
            "exact_matches": [],
            "similar_matches": [],
            "similarity_threshold": None,
            "references_scanned": 0,
        },
        "model_availability_status": INSUFFICIENT_VALIDATED_MODEL,
        "model_availability_message": (
            "No approved model contract validates this body area."
        ),
        "prediction": None,
        "explainability_status": "UNAVAILABLE",
        "gradcam": None,
        "disclaimer": RESEARCH_DISCLAIMER,
    }

    try:
        image_bytes = _read_upload(upload)
    except (OSError, RuntimeError) as exc:
        current_app.logger.warning(
            "Stored image validation failed for upload %s (%s).",
            upload.id,
            type(exc).__name__,
        )
        result["image_validation_message"] = (
            "The stored image file is unavailable or invalid."
        )
        return result
    except ValueError as exc:
        result["image_validation_message"] = str(exc)
        return result

    result["image_validation_status"] = "VALID"
    result["image_validation_message"] = (
        "The stored file is a valid, bounded JPEG or PNG image."
    )
    result["dataset_matches"] = search_dataset_images(
        image_bytes,
        body_area,
    )

    model_status = get_model_status()
    model_code, model_message = body_area_model_status(
        body_area,
        model_status,
    )
    result["model_availability_status"] = (
        model_code or INSUFFICIENT_VALIDATED_MODEL
    )
    result["model_availability_message"] = model_message
    if model_code is None and model_status.get("available", False):
        result["model_identity"] = {
            "model_name": model_status.get("model_name"),
            "model_version": model_status.get("model_version"),
            "architecture": model_status.get("architecture"),
            "preprocessing_version": model_status.get(
                "preprocessing_version"
            ),
            "model_sha256": model_status.get("model_sha256"),
        }
    else:
        result["model_identity"] = None

    return result
