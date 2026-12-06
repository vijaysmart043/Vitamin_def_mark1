import csv
import json
import math
from types import SimpleNamespace
from pathlib import Path

from flask import Blueprint, render_template, current_app

from app.auth_helpers import login_required
from app.models import EvaluationRun
from app.services.image_preprocessing import PREPROCESSING_VERSION
from app.services.model_contract import (
    ARCHITECTURE_PREPROCESSING,
    FRAMEWORK_NAME,
    INPUT_DTYPE,
    INPUT_PIXEL_RANGE,
    RESEARCH_STATUS,
    has_exact_class_indices,
    has_supported_input_range,
)
from app.services.evaluation_report import (
    EvaluationReportError,
    validate_research_evaluation_report,
)

evaluation_bp = Blueprint("evaluation", __name__)

PROJECT_ROOT = Path(__file__).resolve().parents[2]

EXPERIMENT_PATH = (
    PROJECT_ROOT
    / "research"
    / "sample_phase"
    / "test_results"
    / "synthetic_model_smoke_test.json"
)

MANIFEST_PATH = (
    PROJECT_ROOT
    / "research"
    / "sample_phase"
    / "sample_dataset"
    / "synthetic_sample_manifest.csv"
)

EXPECTED_ARCHITECTURES = {
    "custom_cnn",
    "mobilenet_v2",
    "efficientnet_b0",
}
MODEL_RUNS_DIR = PROJECT_ROOT / "models" / "training_runs"
CLASS_LABELS_PATH = (
    PROJECT_ROOT / "training" / "config" / "class_labels.json"
)
MODEL_CONFIG_PATH = (
    PROJECT_ROOT / "training" / "config" / "model_config.json"
)


def _is_sha256(value):
    if not isinstance(value, str):
        return False
    value = value.lower()
    return len(value) == 64 and all(
        character in "0123456789abcdef"
        for character in value
    )


def _finite_metric(value):
    try:
        numeric_value = float(value)
    except (OverflowError, TypeError, ValueError):
        return None
    if not math.isfinite(numeric_value) or not 0 <= numeric_value <= 1:
        return None
    return numeric_value


def load_research_evaluations():
    """Load verified, non-synthetic reports from authorized training runs."""
    try:
        with CLASS_LABELS_PATH.open("r", encoding="utf-8-sig") as file:
            label_config = json.load(file)
    except (
        OSError,
        UnicodeError,
        json.JSONDecodeError,
        RecursionError,
    ) as exc:
        current_app.logger.warning(
            "Research evaluation labels unavailable (%s)",
            type(exc).__name__,
        )
        return []

    if not isinstance(label_config, dict):
        return []

    class_labels = label_config.get("classes")
    if (
        label_config.get("class_indices_are_provisional") is not False
        or label_config.get("clinical_use") is not False
        or label_config.get("num_classes") != 14
        or not isinstance(class_labels, list)
        or len(class_labels) != 14
        or any(not isinstance(label, str) for label in class_labels)
        or len(set(class_labels)) != 14
    ):
        return []

    try:
        with MODEL_CONFIG_PATH.open("r", encoding="utf-8-sig") as file:
            model_config = json.load(file)
        if (
            not isinstance(model_config, dict)
            or model_config.get("training_status") != "APPROVED"
            or model_config.get("class_indices_are_provisional") is not False
            or model_config.get("clinical_use") is not False
        ):
            return []

        from training.src.training_guard import (
            get_approved_dataset_identity,
        )

        approved_identity = get_approved_dataset_identity()
    except (
        ImportError,
        OSError,
        RuntimeError,
        UnicodeError,
        TypeError,
        ValueError,
        KeyError,
        OverflowError,
        RecursionError,
    ) as exc:
        current_app.logger.warning(
            "Research evaluation authorization unavailable (%s)",
            type(exc).__name__,
        )
        return []

    try:
        project_root = PROJECT_ROOT.resolve(strict=True)
        model_root = (project_root / "models").resolve(strict=True)
        model_root.relative_to(project_root)
        runs_root = MODEL_RUNS_DIR.resolve(strict=True)
        runs_root.relative_to(model_root)
        report_paths = sorted(
            runs_root.glob("*/evaluation_report.json"),
            key=lambda path: path.stat().st_mtime,
            reverse=True,
        )
    except (OSError, RuntimeError, ValueError) as exc:
        current_app.logger.warning(
            "Research evaluation reports unavailable (%s)",
            type(exc).__name__,
        )
        return []

    validated_reports = []
    for report_path in report_paths:
        try:
            resolved_path = report_path.resolve()
            resolved_path.relative_to(MODEL_RUNS_DIR.resolve())
            if resolved_path.stat().st_size > 5 * 1024 * 1024:
                continue

            with resolved_path.open("r", encoding="utf-8") as file:
                report = json.load(file)

            if not isinstance(report, dict):
                continue
            validated_report = validate_research_evaluation_report(
                report,
                class_labels,
                expected_metadata={
                    "preprocessing_version": PREPROCESSING_VERSION,
                    "input_channels": 3,
                    "input_dtype": INPUT_DTYPE,
                    "input_range": list(INPUT_PIXEL_RANGE),
                    "framework": FRAMEWORK_NAME,
                    "dataset_version": approved_identity[
                        "dataset_version"
                    ],
                    "dataset_manifest_sha256": approved_identity[
                        "dataset_manifest_sha256"
                    ],
                    "split_identity": approved_identity["split_identity"],
                    "approval_binding_sha256": approved_identity[
                        "approval_binding_sha256"
                    ],
                },
            )
            if (
                report.get("training_authorization") != "APPROVED"
                or report.get("evaluation_status") != "COMPLETED"
                or report.get("research_status")
                != RESEARCH_STATUS
                or report.get("clinical_use") is not False
                or report.get("synthetic_only") is not False
                or report.get("class_indices_are_provisional") is not False
                or report.get("class_names") != class_labels
                or not has_exact_class_indices(
                    report.get("class_indices"),
                    class_labels,
                )
                or report.get("preprocessing_version")
                != PREPROCESSING_VERSION
                or report.get("input_channels") != 3
                or report.get("input_dtype") != INPUT_DTYPE
                or not has_supported_input_range(
                    report.get("input_range")
                )
                or report.get("framework") != FRAMEWORK_NAME
                or report.get("framework") != model_config.get("framework")
                or report.get("dataset_version")
                != approved_identity["dataset_version"]
                or report.get("dataset_manifest_sha256")
                != approved_identity["dataset_manifest_sha256"]
                or report.get("split_identity")
                != approved_identity["split_identity"]
                or report.get("approval_binding_sha256")
                != approved_identity["approval_binding_sha256"]
                or not isinstance(report.get("framework_version"), str)
                or not report["framework_version"].strip()
                or not isinstance(report.get("keras_version"), str)
                or not report["keras_version"].strip()
                or not isinstance(report.get("dataset_version"), str)
                or not report["dataset_version"].strip()
            ):
                continue

            architecture = report.get("architecture")
            model_name = report.get("model_name")
            model_version = report.get("model_version")
            if (
                architecture not in EXPECTED_ARCHITECTURES
                or model_name != architecture
                or report.get("architecture_preprocessing")
                != ARCHITECTURE_PREPROCESSING.get(architecture)
                or not isinstance(model_version, str)
                or not model_version.strip()
                or not _is_sha256(report.get("model_sha256", ""))
                or not _is_sha256(
                    report.get("dataset_manifest_sha256", "")
                )
            ):
                continue

            test_samples = report.get("test_samples")
            training_seed = report.get("training_seed")
            if (
                not isinstance(test_samples, int)
                or isinstance(test_samples, bool)
                or test_samples <= 0
                or not isinstance(training_seed, int)
                or isinstance(training_seed, bool)
            ):
                continue

            metrics = validated_report["metrics"]
            per_class = validated_report["per_class_metrics"]
            confusion_matrix = validated_report["confusion_matrix"]

            training_config = report.get("training_config")
            input_size = report.get("input_size")
            if (
                not isinstance(training_config, dict)
                or not isinstance(training_config.get("batch_size"), int)
                or not isinstance(
                    training_config.get("epochs_requested"),
                    int,
                )
                or isinstance(training_config.get("batch_size"), bool)
                or isinstance(
                    training_config.get("epochs_requested"),
                    bool,
                )
                or training_config["batch_size"] <= 0
                or training_config["epochs_requested"] <= 0
                or not isinstance(input_size, list)
                or len(input_size) != 2
                or any(
                    not isinstance(value, int)
                    or isinstance(value, bool)
                    or value <= 0
                    for value in input_size
                )
            ):
                continue
            image_config = model_config.get("image", {})
            if (
                not isinstance(image_config, dict)
                or any(
                    not isinstance(image_config.get(dimension), int)
                    or isinstance(image_config.get(dimension), bool)
                    or image_config[dimension] <= 0
                    for dimension in ("height", "width")
                )
                or input_size
                != [image_config["height"], image_config["width"]]
            ):
                continue

            validated_reports.append({
                "architecture": architecture,
                "model_name": model_name,
                "model_version": model_version,
                "model_sha256": report["model_sha256"].lower(),
                "preprocessing_version": PREPROCESSING_VERSION,
                "dataset_manifest_sha256": report[
                    "dataset_manifest_sha256"
                ].lower(),
                "dataset_version": str(report.get("dataset_version", "")),
                "split_identity": report["split_identity"],
                "approval_binding_sha256": report[
                    "approval_binding_sha256"
                ],
                "training_seed": training_seed,
                "training_config": training_config,
                "input_size": input_size,
                "test_samples": test_samples,
                "metrics": metrics,
                "class_labels": class_labels,
                "per_class_metrics": per_class,
                "confusion_matrix": confusion_matrix,
            })
        except (
            OSError,
            RuntimeError,
            UnicodeError,
            ValueError,
            TypeError,
            KeyError,
            OverflowError,
            RecursionError,
        ) as exc:
            current_app.logger.warning(
                "Skipping invalid research evaluation report %s (%s)",
                report_path.name,
                type(exc).__name__,
            )

    return validated_reports[:9]


def load_synthetic_experiment():
    """Load only the verified synthetic technical experiment report."""

    try:
        with EXPERIMENT_PATH.open("r", encoding="utf-8") as file:
            report = json.load(file)

        if not isinstance(report, dict):
            return None

        if (
            report.get("experiment") != "SYNTHETIC_TECHNICAL_SMOKE_TEST"
            or report.get("synthetic_images_only") is not True
            or report.get("medical_data_used") is not False
            or report.get("clinical_validation") is not False
        ):
            return None

        with MANIFEST_PATH.open(
            "r", encoding="utf-8-sig", newline=""
        ) as file:
            records = list(csv.DictReader(file))

        if len(records) != 280:
            return None

        if not all(
            record.get("synthetic_only") == "TRUE"
            for record in records
        ):
            return None

        split_counts = {
            partition: sum(
                record.get("partition") == partition
                for record in records
            )
            for partition in ("train", "validation", "test")
        }

        if split_counts != {
            "train": 196,
            "validation": 42,
            "test": 42,
        }:
            return None

        results = report.get("results")

        if not isinstance(results, list) or len(results) != 3:
            return None

        validated_results = []

        for result in results:
            if not isinstance(result, dict):
                return None

            architecture = result.get("architecture")

            if architecture not in EXPECTED_ARCHITECTURES:
                return None

            accuracy = float(result["test_accuracy"])
            loss = float(result["test_loss"])
            epochs = int(result["epochs_completed"])

            if (
                not math.isfinite(accuracy)
                or not 0 <= accuracy <= 1
                or not math.isfinite(loss)
                or loss < 0
                or epochs < 1
                or result.get("interpretation")
                != "SYNTHETIC_PIPELINE_TEST_ONLY"
            ):
                return None

            validated_results.append({
                "architecture": architecture,
                "test_accuracy": accuracy,
                "test_loss": loss,
                "epochs_completed": epochs,
            })

        if {
            result["architecture"] for result in validated_results
        } != EXPECTED_ARCHITECTURES:
            return None

        return {
            "experiment": "SYNTHETIC TECHNICAL SMOKE TEST",
            "total_images": len(records),
            "split_counts": split_counts,
            "epochs": int(report["epochs"]),
            "results": validated_results,
        }

    except (
        OSError,
        UnicodeError,
        csv.Error,
        ValueError,
        TypeError,
        KeyError,
        OverflowError,
        RecursionError,
    ) as exc:
        current_app.logger.warning(
            "Synthetic experiment report unavailable (%s)",
            type(exc).__name__,
        )
        return None



PHASE4_SUMMARY_PATH = (
    PROJECT_ROOT
    / "app"
    / "static"
    / "results"
    / "phase4"
    / "reports"
    / "phase4_comparison_summary.json"
)


def load_phase4_experiment():
    """Load and validate the synthetic Phase 4 comparison report."""
    try:
        with PHASE4_SUMMARY_PATH.open("r", encoding="utf-8") as file:
            report = json.load(file)

        if (
            not isinstance(report, dict)
            or report.get("synthetic_only") is not True
            or report.get("clinical_validation") is not False
            or report.get("clinical_use") is not False
            or report.get("clinical_meaning") != "NONE"
        ):
            return None

        models = report.get("models")
        if not isinstance(models, list) or len(models) != 4:
            return None

        validated = []

        for item in models:
            accuracy = float(item["accuracy"])
            macro_f1 = float(item["macro_f1"])
            samples = int(item["test_samples"])

            if (
                not math.isfinite(accuracy)
                or not 0 <= accuracy <= 1
                or not math.isfinite(macro_f1)
                or not 0 <= macro_f1 <= 1
                or samples != 210
            ):
                return None

            validated.append({
                "model": str(item["model"]),
                "seed": str(item["seed"]),
                "accuracy": accuracy,
                "macro_f1": macro_f1,
                "test_samples": samples,
                "result_source": str(item["result_source"]),
            })

        return {
            "experiment": report["experiment"],
            "test_partition": report["test_partition"],
            "test_samples": report["test_samples_per_run"],
            "models": validated,
            "cnn_mean_accuracy": float(report["cnn_mean_accuracy"]),
            "cnn_accuracy_sample_std": float(
                report["cnn_accuracy_sample_std"]
            ),
            "cnn_mean_macro_f1": float(report["cnn_mean_macro_f1"]),
            "cnn_macro_f1_sample_std": float(
                report["cnn_macro_f1_sample_std"]
            ),
            "limitations": report["limitations"],
            "synthetic_only": True,
        }

    except (
        OSError,
        UnicodeError,
        ValueError,
        TypeError,
        KeyError,
        OverflowError,
        RecursionError,
    ) as exc:
        current_app.logger.warning(
            "Phase 4 report unavailable (%s)", type(exc).__name__
        )
        return None

def _prepare_evaluation_for_display(record):
    """Return a safe display copy without modifying the database record."""
    if record is None or record.created_at is None:
        return None

    display_record = SimpleNamespace(
        model_name=record.model_name,
        model_version=record.model_version,
        test_samples=record.test_samples,
        dataset_version=record.dataset_version,
        evaluation_status=record.evaluation_status,
        created_at=record.created_at,
        evaluation_notes=record.evaluation_notes,
    )

    for field in (
        "accuracy",
        "precision_macro",
        "recall_macro",
        "f1_macro",
    ):
        value = getattr(record, field)

        try:
            numeric_value = float(value)
            if not math.isfinite(numeric_value) or not 0 <= numeric_value <= 1:
                numeric_value = None
        except (TypeError, ValueError):
            numeric_value = None

        setattr(display_record, field, numeric_value)

    return display_record


@evaluation_bp.get("/model-evaluation")
@login_required
def model_evaluation():

    latest_evaluation_record = (
        EvaluationRun.query
        .filter_by(evaluation_status="COMPLETED")
        .order_by(EvaluationRun.created_at.desc())
        .first()
    )
    latest_evaluation = _prepare_evaluation_for_display(
        latest_evaluation_record
    )

    synthetic_experiment = load_synthetic_experiment()

    return render_template(
        "model_evaluation.html",
        evaluation=latest_evaluation,
        research_evaluations=load_research_evaluations(),
        synthetic_experiment=synthetic_experiment,
        phase4_experiment=load_phase4_experiment(),
    )

