import csv
import json
import math
from types import SimpleNamespace
from pathlib import Path

from flask import Blueprint, render_template, current_app

from app.auth_helpers import login_required
from app.models import EvaluationRun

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
        ValueError,
        TypeError,
        KeyError,
        json.JSONDecodeError,
    ) as exc:
        current_app.logger.warning(
            "Synthetic experiment report unavailable: %s", exc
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

    except (OSError, ValueError, TypeError, KeyError) as exc:
        current_app.logger.warning(
            "Phase 4 report unavailable: %s", exc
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
        synthetic_experiment=synthetic_experiment,
        phase4_experiment=load_phase4_experiment(),
    )

