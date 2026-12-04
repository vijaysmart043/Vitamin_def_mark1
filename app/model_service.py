import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image


PROJECT_ROOT = Path(__file__).resolve().parents[1]
MODEL_DIR = PROJECT_ROOT / "models"
MANIFEST_PATH = MODEL_DIR / "model_manifest.json"
CLASS_LABELS_PATH = (
    PROJECT_ROOT / "training" / "config" / "class_labels.json"
)

_cached_model = None
_cached_manifest = None
_cached_model_mtime = None


class ModelUnavailableError(RuntimeError):
    """Raised when a verified research model is not available."""


def _read_json(path):
    try:
        with path.open("r", encoding="utf-8-sig") as file:
            return json.load(file)
    except (OSError, json.JSONDecodeError) as exc:
        raise ModelUnavailableError(
            f"Required configuration is unavailable: {path.name}"
        ) from exc


def _sha256(path):
    digest = hashlib.sha256()

    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)

    return digest.hexdigest()


def _verified_manifest():
    if not MANIFEST_PATH.is_file():
        raise ModelUnavailableError(
            "No trained model manifest has been installed."
        )

    manifest = _read_json(MANIFEST_PATH)

    required = (
        "status",
        "model_path",
        "model_sha256",
        "model_name",
        "model_version",
        "class_labels",
        "class_indices_are_provisional",
        "input_size",
        "preprocessing",
        "output_type",
        "training_authorization",
        "evaluation_status",
        "clinical_use",
    )

    if not isinstance(manifest, dict) or any(
        key not in manifest for key in required
    ):
        raise ModelUnavailableError(
            "The model manifest is incomplete."
        )

    if manifest["status"] != "READY_FOR_RESEARCH_INFERENCE":
        raise ModelUnavailableError("The model is not marked ready.")

    if manifest["training_authorization"] != "APPROVED":
        raise ModelUnavailableError(
            "Training authorization is not confirmed."
        )

    if manifest["evaluation_status"] != "COMPLETED":
        raise ModelUnavailableError(
            "A completed model evaluation is required."
        )

    if manifest["clinical_use"] is not False:
        raise ModelUnavailableError(
            "Clinical-use models are not supported."
        )

    if manifest["class_indices_are_provisional"] is not False:
        raise ModelUnavailableError(
            "Final class-index approval is required."
        )

    labels_config = _read_json(CLASS_LABELS_PATH)

    if labels_config.get("class_indices_are_provisional") is not False:
        raise ModelUnavailableError(
            "Configured class indices are still provisional."
        )

    expected_labels = labels_config.get("classes", [])

    if (
        len(expected_labels) != 14
        or manifest["class_labels"] != expected_labels
    ):
        raise ModelUnavailableError(
            "Model class labels do not match the approved 14 classes."
        )

    if manifest["output_type"] != "probabilities":
        raise ModelUnavailableError(
            "The model must explicitly declare probability outputs."
        )

    model_path = (PROJECT_ROOT / manifest["model_path"]).resolve()

    try:
        model_path.relative_to(MODEL_DIR.resolve())
    except ValueError as exc:
        raise ModelUnavailableError(
            "The model path must remain inside the models directory."
        ) from exc

    if not model_path.is_file():
        raise ModelUnavailableError("The model file does not exist.")

    if model_path.suffix.lower() not in (".keras", ".h5"):
        raise ModelUnavailableError(
            "Unsupported model file format."
        )

    expected_hash = str(manifest["model_sha256"]).lower()

    if len(expected_hash) != 64 or any(
        character not in "0123456789abcdef"
        for character in expected_hash
    ):
        raise ModelUnavailableError("Invalid model SHA-256 value.")

    if _sha256(model_path) != expected_hash:
        raise ModelUnavailableError(
            "Model integrity verification failed."
        )

    input_size = manifest["input_size"]

    if (
        not isinstance(input_size, list)
        or len(input_size) != 2
        or any(
            not isinstance(value, int) or value <= 0
            for value in input_size
        )
    ):
        raise ModelUnavailableError("Invalid model input dimensions.")

    if manifest["preprocessing"] not in (
        "mobilenet_v2",
        "efficientnet_b0",
        "rescale_0_1",
    ):
        raise ModelUnavailableError(
            "Unsupported image preprocessing configuration."
        )

    return manifest, model_path


def get_model_status():
    try:
        manifest, _ = _verified_manifest()

        return {
            "available": True,
            "model_name": manifest["model_name"],
            "model_version": manifest["model_version"],
            "message": "Verified research model is available.",
        }

    except ModelUnavailableError as exc:
        return {
            "available": False,
            "model_name": None,
            "model_version": None,
            "message": str(exc),
        }


def _load_model():
    global _cached_model
    global _cached_manifest
    global _cached_model_mtime

    manifest, model_path = _verified_manifest()
    model_mtime = model_path.stat().st_mtime_ns

    if (
        _cached_model is not None
        and _cached_model_mtime == model_mtime
        and _cached_manifest == manifest
    ):
        return _cached_model, manifest

    try:
        from tensorflow.keras.models import load_model

        model = load_model(str(model_path), compile=False)

    except Exception as exc:
        raise ModelUnavailableError(
            "The installed model could not be loaded."
        ) from exc

    _cached_model = model
    _cached_manifest = manifest
    _cached_model_mtime = model_mtime

    return model, manifest


def predict_image(image_path):
    model, manifest = _load_model()

    try:
        with Image.open(image_path) as image:
            image = image.convert("RGB")
            image = image.resize(
                (
                    manifest["input_size"][1],
                    manifest["input_size"][0],
                )
            )
            image_array = np.asarray(image, dtype=np.float32)

    except Exception as exc:
        raise ValueError(
            "The uploaded image could not be processed."
        ) from exc

    preprocessing = manifest["preprocessing"]

    if preprocessing == "mobilenet_v2":
        image_array = (image_array / 127.5) - 1.0
    elif preprocessing == "rescale_0_1":
        image_array = image_array / 255.0
    # EfficientNetB0 Keras models use their configured internal preprocessing.

    batch = np.expand_dims(image_array, axis=0)

    try:
        output = np.asarray(model.predict(batch, verbose=0))
    except Exception as exc:
        raise ModelUnavailableError(
            "Model inference failed."
        ) from exc

    if output.shape != (1, 14):
        raise ModelUnavailableError(
            "Model output does not match the 14 configured classes."
        )

    probabilities = output[0].astype(np.float64)

    if not np.all(np.isfinite(probabilities)):
        raise ModelUnavailableError(
            "Model returned non-finite prediction values."
        )

    if np.any(probabilities < 0) or np.any(probabilities > 1):
        raise ModelUnavailableError(
            "Model output is outside the probability range."
        )

    if not np.isclose(
        float(probabilities.sum()),
        1.0,
        rtol=0.0,
        atol=0.02,
    ):
        raise ModelUnavailableError(
            "Model output is not a valid probability distribution."
        )

    predicted_index = int(np.argmax(probabilities))

    return {
        "predicted_class": manifest["class_labels"][predicted_index],
        "confidence": float(probabilities[predicted_index]),
        "model_name": manifest["model_name"],
        "model_version": manifest["model_version"],
        "probabilities": probabilities.tolist(),
        "result_status": "EXPERIMENTAL",
    }

def get_configured_class_labels():
    """Return configured class labels for display, without approving them."""
    labels_config = _read_json(CLASS_LABELS_PATH)
    labels = labels_config.get("classes", [])

    if not isinstance(labels, list) or len(labels) != 14:
        raise ModelUnavailableError(
            "The configured class-label list is invalid."
        )

    if not all(isinstance(label, str) and label.strip() for label in labels):
        raise ModelUnavailableError(
            "One or more configured class labels are invalid."
        )

    return labels

