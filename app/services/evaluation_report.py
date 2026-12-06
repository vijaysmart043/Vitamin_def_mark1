import math

from app.services.model_contract import (
    RESEARCH_STATUS,
    has_exact_class_indices,
    has_supported_input_range,
)


REPORT_METRIC_TOLERANCE = 1e-6


class EvaluationReportError(ValueError):
    """Raised when a research evaluation report fails validation."""


def _finite_metric(value, field):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise EvaluationReportError(f"{field} must be a numeric value.")
    try:
        numeric_value = float(value)
    except (OverflowError, TypeError, ValueError) as exc:
        raise EvaluationReportError(
            f"{field} must be a finite value."
        ) from exc
    if not math.isfinite(numeric_value) or not 0 <= numeric_value <= 1:
        raise EvaluationReportError(f"{field} is outside the valid range.")
    return numeric_value


def validate_research_evaluation_report(
    report,
    expected_labels,
    expected_metadata=None,
):
    if not isinstance(report, dict):
        raise EvaluationReportError("The evaluation report is invalid.")
    if (
        not isinstance(expected_labels, list)
        or not expected_labels
        or any(not isinstance(label, str) for label in expected_labels)
        or len(set(expected_labels)) != len(expected_labels)
    ):
        raise EvaluationReportError("The configured class list is invalid.")

    required_values = {
        "training_authorization": "APPROVED",
        "evaluation_status": "COMPLETED",
        "research_status": RESEARCH_STATUS,
        "clinical_use": False,
        "synthetic_only": False,
        "class_indices_are_provisional": False,
    }
    if expected_metadata:
        required_values.update(expected_metadata)

    if any(report.get(key) != value for key, value in required_values.items()):
        raise EvaluationReportError(
            "The evaluation report metadata is inconsistent."
        )
    if "input_range" in required_values and not has_supported_input_range(
        report.get("input_range")
    ):
        raise EvaluationReportError(
            "The evaluation report input range is invalid."
        )
    if report.get("class_names") != expected_labels:
        raise EvaluationReportError(
            "The evaluation report class order is inconsistent."
        )
    if not has_exact_class_indices(
        report.get("class_indices"),
        expected_labels,
    ):
        raise EvaluationReportError(
            "The evaluation report class indices are inconsistent."
        )

    test_samples = report.get("test_samples")
    if (
        not isinstance(test_samples, int)
        or isinstance(test_samples, bool)
        or test_samples <= 0
    ):
        raise EvaluationReportError(
            "The evaluation report sample count is invalid."
        )

    matrix = report.get("confusion_matrix")
    class_count = len(expected_labels)
    if (
        not isinstance(matrix, list)
        or len(matrix) != class_count
        or any(
            not isinstance(row, list)
            or len(row) != class_count
            or any(
                not isinstance(value, int)
                or isinstance(value, bool)
                or value < 0
                for value in row
            )
            for row in matrix
        )
    ):
        raise EvaluationReportError(
            "The evaluation report confusion matrix is invalid."
        )
    if sum(sum(row) for row in matrix) != test_samples:
        raise EvaluationReportError(
            "The evaluation report sample count does not match its matrix."
        )

    raw_per_class = report.get("per_class_metrics")
    if (
        not isinstance(raw_per_class, dict)
        or set(raw_per_class) != set(expected_labels)
    ):
        raise EvaluationReportError(
            "The evaluation report per-class metrics are incomplete."
        )

    per_class = {}
    precisions = []
    recalls = []
    f1_scores = []
    for index, label in enumerate(expected_labels):
        item = raw_per_class[label]
        if not isinstance(item, dict):
            raise EvaluationReportError(
                "The evaluation report per-class metrics are invalid."
            )

        support = item.get("support")
        if (
            isinstance(support, bool)
            or not isinstance(support, (int, float))
        ):
            raise EvaluationReportError(
                "The evaluation report class support is invalid."
            )
        try:
            support_value = float(support)
        except (OverflowError, TypeError, ValueError) as exc:
            raise EvaluationReportError(
                "The evaluation report class support is invalid."
            ) from exc
        if (
            not math.isfinite(support_value)
            or support_value < 0
            or not support_value.is_integer()
            or int(support_value) != sum(matrix[index])
        ):
            raise EvaluationReportError(
                "The evaluation report class support does not match its matrix."
            )

        true_positives = matrix[index][index]
        predicted_count = sum(row[index] for row in matrix)
        actual_count = sum(matrix[index])
        precision = (
            true_positives / predicted_count if predicted_count else 0.0
        )
        recall = true_positives / actual_count if actual_count else 0.0
        f1_score = (
            2 * precision * recall / (precision + recall)
            if precision + recall
            else 0.0
        )
        expected = {
            "precision": precision,
            "recall": recall,
            "f1-score": f1_score,
        }
        for metric, value in expected.items():
            reported = _finite_metric(
                item.get(metric),
                f"{label} {metric}",
            )
            if not math.isclose(
                reported,
                value,
                rel_tol=0.0,
                abs_tol=REPORT_METRIC_TOLERANCE,
            ):
                raise EvaluationReportError(
                    "Per-class metrics do not match the confusion matrix."
                )
        per_class[label] = {
            **expected,
            "support": int(support_value),
        }
        precisions.append(precision)
        recalls.append(recall)
        f1_scores.append(f1_score)

    expected_metrics = {
        "accuracy": sum(
            matrix[index][index] for index in range(class_count)
        ) / test_samples,
        "precision_macro": sum(precisions) / class_count,
        "recall_macro": sum(recalls) / class_count,
        "f1_macro": sum(f1_scores) / class_count,
    }
    metrics = {}
    for metric, expected in expected_metrics.items():
        reported = _finite_metric(report.get(metric), metric)
        if not math.isclose(
            reported,
            expected,
            rel_tol=0.0,
            abs_tol=REPORT_METRIC_TOLERANCE,
        ):
            raise EvaluationReportError(
                "Aggregate metrics do not match the confusion matrix."
            )
        metrics[metric] = reported

    return {
        "metrics": metrics,
        "per_class_metrics": per_class,
        "confusion_matrix": matrix,
        "test_samples": test_samples,
    }
