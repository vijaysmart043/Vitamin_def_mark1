import hashlib
import json
import math
from importlib.metadata import PackageNotFoundError, version as package_version
from pathlib import Path

import numpy as np
from flask import current_app, has_app_context

from app.services.evaluation_report import (
    EvaluationReportError,
    validate_research_evaluation_report,
)
from app.services.image_preprocessing import (
    PREPROCESSING_VERSION,
    preprocess_image_path,
)
from app.services.model_contract import (
    ARCHITECTURE_PREPROCESSING,
    FRAMEWORK_NAME,
    INPUT_DTYPE,
    INPUT_PIXEL_RANGE,
    RESEARCH_STATUS,
    has_exact_class_indices,
    has_supported_input_range,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]
MODEL_DIR = PROJECT_ROOT / "models"
MANIFEST_PATH = MODEL_DIR / "model_manifest.json"
CLASS_LABELS_PATH = (
    PROJECT_ROOT / "training" / "config" / "class_labels.json"
)
MODEL_CONFIG_PATH = (
    PROJECT_ROOT / "training" / "config" / "model_config.json"
)
SUPPORTED_ARCHITECTURES = set(ARCHITECTURE_PREPROCESSING)

_cached_model = None
_cached_manifest = None
_cached_model_mtime = None


class ModelUnavailableError(RuntimeError):
    """Raised when a verified research model is not available."""


def _read_json(path):
    try:
        if path.stat().st_size > 5 * 1024 * 1024:
            raise ModelUnavailableError(
                f"Required configuration is too large: {path.name}"
            )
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


def _is_sha256(value):
    if not isinstance(value, str):
        return False
    value = value.lower()
    return len(value) == 64 and all(
        character in "0123456789abcdef"
        for character in value
    )


def _is_nonempty_string(value):
    return isinstance(value, str) and bool(value.strip())


def _resolve_model_artifact(relative_path, label):
    if not isinstance(relative_path, str) or not relative_path.strip():
        raise ModelUnavailableError(f"Invalid {label} path.")

    candidate = Path(relative_path)
    if (
        candidate.is_absolute()
        or candidate.drive
        or candidate.root
        or ".." in candidate.parts
    ):
        raise ModelUnavailableError(
            f"The {label} path must be relative to the project."
        )

    try:
        trusted_root = PROJECT_ROOT.resolve(strict=True)
        models_root = MODEL_DIR.resolve(strict=True)
        models_root.relative_to(trusted_root)
        resolved = (trusted_root / candidate).resolve(strict=True)
        resolved.relative_to(models_root)
    except (OSError, ValueError) as exc:
        raise ModelUnavailableError(
            f"The {label} path must remain inside the project models directory."
        ) from exc

    return resolved


def _validate_evaluation_report(report_path, manifest, expected_labels):
    report = _read_json(report_path)

    if not isinstance(report, dict):
        raise ModelUnavailableError(
            "The model evaluation report is invalid."
        )

    expected_class_indices = {
        label: index for index, label in enumerate(expected_labels)
    }
    expected_report_values = {
        "architecture": manifest["architecture"],
        "model_name": manifest["model_name"],
        "model_version": manifest["model_version"],
        "model_sha256": manifest["model_sha256"].lower(),
        "framework": manifest["framework"],
        "framework_version": manifest["framework_version"],
        "keras_version": manifest["keras_version"],
        "preprocessing_version": PREPROCESSING_VERSION,
        "architecture_preprocessing": manifest[
            "architecture_preprocessing"
        ],
        "input_dtype": INPUT_DTYPE,
        "input_range": list(INPUT_PIXEL_RANGE),
        "class_names": expected_labels,
        "class_indices": expected_class_indices,
        "training_authorization": "APPROVED",
        "evaluation_status": "COMPLETED",
        "research_status": RESEARCH_STATUS,
        "clinical_use": False,
        "class_indices_are_provisional": False,
        "synthetic_only": False,
        "input_size": manifest["input_size"],
        "input_channels": manifest["input_channels"],
        "dataset_version": manifest["dataset_version"],
        "dataset_manifest_sha256": manifest[
            "dataset_manifest_sha256"
        ].lower(),
        "split_identity": manifest["split_identity"],
        "approval_binding_sha256": manifest[
            "approval_binding_sha256"
        ].lower(),
        "training_seed": manifest["training_seed"],
    }

    if any(
        report.get(key) != value
        for key, value in expected_report_values.items()
    ):
        raise ModelUnavailableError(
            "The evaluation report does not match the approved model."
        )
    if not has_exact_class_indices(
        report.get("class_indices"),
        expected_labels,
    ) or not has_supported_input_range(report.get("input_range")):
        raise ModelUnavailableError(
            "The evaluation report has an invalid input or class mapping."
        )

    if (
        not _is_sha256(report.get("dataset_manifest_sha256", ""))
        or not isinstance(report.get("training_seed"), int)
        or isinstance(report.get("training_seed"), bool)
        or not isinstance(report.get("test_samples"), int)
        or isinstance(report.get("test_samples"), bool)
        or report["test_samples"] <= 0
    ):
        raise ModelUnavailableError(
            "The evaluation report has incomplete provenance."
        )
    training_config = report.get("training_config")
    if (
        not isinstance(training_config, dict)
        or not isinstance(training_config.get("batch_size"), int)
        or isinstance(training_config.get("batch_size"), bool)
        or training_config["batch_size"] <= 0
        or not isinstance(training_config.get("epochs_requested"), int)
        or isinstance(training_config.get("epochs_requested"), bool)
        or training_config["epochs_requested"] <= 0
    ):
        raise ModelUnavailableError(
            "The evaluation report has incomplete training configuration."
        )

    try:
        validate_research_evaluation_report(
            report,
            expected_labels,
            expected_metadata=expected_report_values,
        )
    except EvaluationReportError as exc:
        raise ModelUnavailableError(str(exc)) from exc

    return report


def _verified_manifest():
    try:
        return _verified_manifest_unchecked()
    except ModelUnavailableError:
        raise
    except (
        OSError,
        UnicodeError,
        json.JSONDecodeError,
        TypeError,
        ValueError,
        KeyError,
        OverflowError,
        RecursionError,
        RuntimeError,
    ) as exc:
        raise ModelUnavailableError(
            "Model readiness could not be verified."
        ) from exc


def _verified_manifest_unchecked():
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
        "architecture",
        "input_size",
        "preprocessing_version",
        "output_type",
        "training_authorization",
        "evaluation_status",
        "evaluation_report_path",
        "evaluation_report_sha256",
        "input_channels",
        "training_seed",
        "clinical_use",
        "research_status",
        "synthetic_only",
        "framework",
        "framework_version",
        "keras_version",
        "architecture_preprocessing",
        "input_dtype",
        "input_range",
        "class_indices",
        "dataset_version",
        "dataset_manifest_sha256",
        "split_identity",
        "approval_binding_sha256",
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

    if (
        manifest["research_status"] != RESEARCH_STATUS
        or manifest["synthetic_only"] is not False
    ):
        raise ModelUnavailableError(
            "The model is not authorized for non-synthetic research use."
        )

    if manifest["class_indices_are_provisional"] is not False:
        raise ModelUnavailableError(
            "Final class-index approval is required."
        )

    labels_config = _read_json(CLASS_LABELS_PATH)
    if not isinstance(labels_config, dict):
        raise ModelUnavailableError(
            "The configured class-label file is invalid."
        )

    if labels_config.get("class_indices_are_provisional") is not False:
        raise ModelUnavailableError(
            "Configured class indices are still provisional."
        )
    if labels_config.get("clinical_use") is not False:
        raise ModelUnavailableError(
            "Clinical-use class mappings are not supported."
        )

    expected_labels = labels_config.get("classes", [])

    if (
        not isinstance(expected_labels, list)
        or labels_config.get("num_classes") != 14
        or len(expected_labels) != 14
        or any(not isinstance(label, str) for label in expected_labels)
        or len(set(expected_labels)) != 14
        or manifest["class_labels"] != expected_labels
    ):
        raise ModelUnavailableError(
            "Model class labels do not match the approved 14 classes."
        )

    if not has_exact_class_indices(
        manifest["class_indices"],
        expected_labels,
    ):
        raise ModelUnavailableError(
            "Model class indices do not match the approved class order."
        )

    if manifest["output_type"] != "probabilities":
        raise ModelUnavailableError(
            "The model must explicitly declare probability outputs."
        )

    if (
        not isinstance(manifest["architecture"], str)
        or manifest["architecture"] not in SUPPORTED_ARCHITECTURES
    ):
        raise ModelUnavailableError(
            "The model architecture is unsupported."
        )

    if manifest["model_name"] != manifest["architecture"]:
        raise ModelUnavailableError(
            "Model name does not match its architecture."
        )

    if (
        not isinstance(manifest["model_name"], str)
        or not manifest["model_name"].strip()
        or not isinstance(manifest["model_version"], str)
        or not manifest["model_version"].strip()
    ):
        raise ModelUnavailableError(
            "The model identity is incomplete."
        )

    if manifest["preprocessing_version"] != PREPROCESSING_VERSION:
        raise ModelUnavailableError(
            "The model preprocessing contract is unsupported."
        )
    if (
        manifest["architecture_preprocessing"]
        != ARCHITECTURE_PREPROCESSING[manifest["architecture"]]
    ):
        raise ModelUnavailableError(
            "Architecture-specific preprocessing is unsupported."
        )
    if (
        manifest["framework"] != FRAMEWORK_NAME
        or not _is_nonempty_string(manifest["framework_version"])
        or not _is_nonempty_string(manifest["keras_version"])
    ):
        raise ModelUnavailableError(
            "The model framework identity is incomplete."
        )
    if (
        manifest["input_dtype"] != INPUT_DTYPE
        or not has_supported_input_range(manifest["input_range"])
    ):
        raise ModelUnavailableError(
            "The model input pixel contract is unsupported."
        )

    if (
        not _is_nonempty_string(manifest["dataset_version"])
        or not isinstance(manifest["dataset_manifest_sha256"], str)
        or not _is_sha256(manifest["dataset_manifest_sha256"])
        or not isinstance(manifest["split_identity"], str)
        or not _is_sha256(manifest["split_identity"])
        or not isinstance(manifest["approval_binding_sha256"], str)
        or not _is_sha256(manifest["approval_binding_sha256"])
    ):
        raise ModelUnavailableError(
            "Dataset provenance is incomplete."
        )

    model_config = _read_json(MODEL_CONFIG_PATH)
    if not isinstance(model_config, dict):
        raise ModelUnavailableError(
            "The model training configuration is invalid."
        )
    if model_config.get("framework") != FRAMEWORK_NAME:
        raise ModelUnavailableError(
            "The configured model framework is unsupported."
        )
    if model_config.get("class_indices_are_provisional") is not False:
        raise ModelUnavailableError(
            "The model configuration still uses provisional class indices."
        )
    if model_config.get("clinical_use") is not False:
        raise ModelUnavailableError(
            "The model configuration is not research-only."
        )
    if model_config.get("training_status") != "APPROVED":
        raise ModelUnavailableError(
            "The model training configuration remains blocked."
        )

    governance = model_config.get("data_governance")
    if (
        not isinstance(governance, dict)
        or any(
            governance.get(key) is not True
            for key in (
                "require_training_approval",
                "require_verified_image",
                "require_verified_sha256",
                "require_final_target_class",
                "require_patient_group",
                "require_modality_review",
                "require_licence_clearance",
                "prevent_patient_leakage",
            )
        )
        or any(
            governance.get(key) is not False
            for key in (
                "allow_unapproved_records",
                "allow_unknown_patient_independence",
            )
        )
        or governance.get("split_strategy") != "PATIENT_GROUP_AWARE"
    ):
        raise ModelUnavailableError(
            "The model data-governance configuration is invalid."
        )

    try:
        from training.src.training_guard import (
            get_approved_dataset_identity,
        )

        approved_identity = get_approved_dataset_identity()
    except (
        ImportError,
        OSError,
        RuntimeError,
        TypeError,
        ValueError,
        KeyError,
        OverflowError,
    ) as exc:
        raise ModelUnavailableError(
            "Training authorization could not be verified."
        ) from exc

    if any(
        manifest.get(key) != approved_identity.get(key)
        for key in (
            "dataset_version",
            "dataset_manifest_sha256",
            "split_identity",
            "approval_binding_sha256",
        )
    ):
        raise ModelUnavailableError(
            "The model dataset identity does not match current approval evidence."
        )

    image_config = model_config.get("image")
    if not isinstance(image_config, dict):
        raise ModelUnavailableError(
            "The model image configuration is invalid."
        )
    configured_size = [
        image_config.get("height"),
        image_config.get("width"),
    ]
    if any(
        not isinstance(value, int)
        or isinstance(value, bool)
        or value <= 0
        for value in configured_size
    ):
        raise ModelUnavailableError(
            "The configured image dimensions are invalid."
        )

    model_path = _resolve_model_artifact(
        manifest["model_path"],
        "model",
    )

    if not model_path.is_file():
        raise ModelUnavailableError("The model file does not exist.")

    if model_path.suffix.lower() not in (".keras", ".h5"):
        raise ModelUnavailableError(
            "Unsupported model file format."
        )

    input_size = manifest["input_size"]

    if (
        not isinstance(input_size, list)
        or len(input_size) != 2
        or any(
            not isinstance(value, int)
            or isinstance(value, bool)
            or value <= 0
            for value in input_size
        )
    ):
        raise ModelUnavailableError("Invalid model input dimensions.")

    if input_size != configured_size:
        raise ModelUnavailableError(
            "Model input dimensions do not match the training configuration."
        )
    if (
        manifest["input_channels"] != 3
        or image_config.get("channels") != 3
        or image_config.get("color_mode") != "RGB"
    ):
        raise ModelUnavailableError(
            "The model must use three-channel RGB input."
        )
    if (
        not isinstance(manifest["training_seed"], int)
        or isinstance(manifest["training_seed"], bool)
        or manifest["training_seed"] < 0
    ):
        raise ModelUnavailableError("Invalid training seed.")

    expected_hash = str(manifest["model_sha256"]).lower()
    if not isinstance(manifest["model_sha256"], str) or not _is_sha256(
        expected_hash
    ):
        raise ModelUnavailableError("Invalid model SHA-256 value.")

    if _sha256(model_path) != expected_hash:
        raise ModelUnavailableError(
            "Model integrity verification failed."
        )

    evaluation_path = _resolve_model_artifact(
        manifest["evaluation_report_path"],
        "evaluation report",
    )

    if not evaluation_path.is_file():
        raise ModelUnavailableError(
            "The completed model evaluation report is missing."
        )

    if not isinstance(manifest["evaluation_report_sha256"], str):
        raise ModelUnavailableError(
            "Evaluation report integrity verification failed."
        )
    expected_evaluation_hash = manifest["evaluation_report_sha256"].lower()
    if (
        not _is_sha256(expected_evaluation_hash)
        or _sha256(evaluation_path) != expected_evaluation_hash
    ):
        raise ModelUnavailableError(
            "Evaluation report integrity verification failed."
        )

    _validate_evaluation_report(
        evaluation_path,
        manifest,
        expected_labels,
    )

    return manifest, model_path


def get_model_status():
    try:
        manifest, _ = _verified_manifest()
        _verify_runtime_framework(manifest)
    except ModelUnavailableError as exc:
        if has_app_context():
            current_app.logger.warning(
                "Model readiness unavailable: %s", exc
            )
        message = (
            "Research inference is unavailable because readiness "
            "checks did not pass."
        )
    except (
        OSError,
        UnicodeError,
        TypeError,
        ValueError,
        KeyError,
        OverflowError,
        RecursionError,
        RuntimeError,
    ) as exc:
        if has_app_context():
            current_app.logger.warning(
                "Model readiness failed (%s)", type(exc).__name__
            )
        message = (
            "Research inference is unavailable because readiness "
            "checks did not pass."
        )
    else:
        return {
            "available": True,
            "model_name": manifest["model_name"],
            "model_version": manifest["model_version"],
            "architecture": manifest["architecture"],
            "preprocessing_version": manifest["preprocessing_version"],
            "message": "Verified research model is available.",
        }

    return {
        "available": False,
        "model_name": None,
        "model_version": None,
        "architecture": None,
        "preprocessing_version": None,
        "message": message,
    }


def _verify_runtime_framework(manifest):
    try:
        import tensorflow as tf
    except (ImportError, OSError) as exc:
        raise ModelUnavailableError(
            "The TensorFlow inference runtime is not installed."
        ) from exc

    tensorflow_version = getattr(tf, "__version__", None)
    keras_version = getattr(getattr(tf, "keras", None), "__version__", None)
    if not _is_nonempty_string(keras_version):
        try:
            keras_version = package_version("keras")
        except (PackageNotFoundError, ValueError) as exc:
            raise ModelUnavailableError(
                "The Keras runtime version could not be verified."
            ) from exc

    if (
        not _is_nonempty_string(tensorflow_version)
        or not _is_nonempty_string(keras_version)
    ):
        raise ModelUnavailableError(
            "The installed TensorFlow/Keras versions could not be verified."
        )
    _validate_runtime_versions(
        manifest,
        tensorflow_version,
        keras_version,
    )


def _validate_runtime_versions(manifest, tensorflow_version, keras_version):
    if (
        tensorflow_version != manifest["framework_version"]
        or keras_version != manifest["keras_version"]
    ):
        raise ModelUnavailableError(
            "The installed TensorFlow/Keras versions do not match the model."
        )


def _load_model():
    global _cached_model
    global _cached_manifest
    global _cached_model_mtime

    manifest, model_path = _verified_manifest()
    _verify_runtime_framework(manifest)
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
    manifest, _ = _verified_manifest()
    image_array = preprocess_image_path(
        image_path,
        manifest["input_size"],
    )
    model, loaded_manifest = _load_model()
    if loaded_manifest != manifest:
        raise ModelUnavailableError(
            "The verified model changed during inference setup."
        )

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
        "model_output_score": float(probabilities[predicted_index]),
        "class_index": predicted_index,
        "model_name": manifest["model_name"],
        "model_version": manifest["model_version"],
        "architecture": manifest["architecture"],
        "model_sha256": manifest["model_sha256"].lower(),
        "preprocessing_version": manifest["preprocessing_version"],
        "training_seed": manifest["training_seed"],
        "class_labels": list(manifest["class_labels"]),
        "probabilities": probabilities.tolist(),
        "result_status": "EXPERIMENTAL",
    }


def generate_gradcam_overlay(image_path, class_index):
    """Generate an optional, model-specific research visualization."""
    manifest, _ = _verified_manifest()
    if (
        not isinstance(class_index, int)
        or isinstance(class_index, bool)
        or class_index < 0
        or class_index >= len(manifest["class_labels"])
    ):
        raise ValueError("Invalid Grad-CAM class index.")

    image_array = preprocess_image_path(
        image_path,
        manifest["input_size"],
    )
    model, loaded_manifest = _load_model()
    if loaded_manifest != manifest:
        raise ModelUnavailableError(
            "The verified model changed during explanation setup."
        )

    from app.services.gradcam import create_gradcam_overlay

    return create_gradcam_overlay(
        model=model,
        image_array=image_array,
        class_index=class_index,
        architecture=manifest["architecture"],
    )

def get_configured_class_labels():
    """Return configured class labels for display, without approving them."""
    labels_config = _read_json(CLASS_LABELS_PATH)
    if not isinstance(labels_config, dict):
        raise ModelUnavailableError(
            "The configured class-label file is invalid."
        )
    labels = labels_config.get("classes", [])

    if (
        not isinstance(labels, list)
        or len(labels) != 14
        or not all(isinstance(label, str) for label in labels)
        or len(set(labels)) != 14
    ):
        raise ModelUnavailableError(
            "The configured class-label list is invalid."
        )

    if not all(isinstance(label, str) and label.strip() for label in labels):
        raise ModelUnavailableError(
            "One or more configured class labels are invalid."
        )

    return labels

