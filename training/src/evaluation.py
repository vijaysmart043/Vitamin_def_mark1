"""Evaluation utilities for the vitamin-deficiency research project."""

import json
import time
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from sklearn.metrics import (
    accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    confusion_matrix,
    classification_report
)


def evaluate_predictions(y_true, y_pred, class_names):
    """Calculate classification metrics from genuine held-out predictions."""

    y_true = np.asarray(y_true, dtype=int)
    y_pred = np.asarray(y_pred, dtype=int)

    if y_true.ndim != 1 or y_pred.ndim != 1:
        raise ValueError("Labels and predictions must be one-dimensional.")

    if len(y_true) == 0 or len(y_true) != len(y_pred):
        raise ValueError("Invalid or mismatched evaluation arrays.")

    if len(class_names) == 0:
        raise ValueError("Class names cannot be empty.")

    labels = list(range(len(class_names)))

    if np.any(y_true < 0) or np.any(y_true >= len(class_names)):
        raise ValueError("True labels contain an unknown class index.")

    if np.any(y_pred < 0) or np.any(y_pred >= len(class_names)):
        raise ValueError("Predictions contain an unknown class index.")

    report = classification_report(
        y_true,
        y_pred,
        labels=labels,
        target_names=class_names,
        output_dict=True,
        zero_division=0
    )

    matrix = confusion_matrix(
        y_true,
        y_pred,
        labels=labels
    )

    return {
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "precision_macro": float(
            precision_score(y_true, y_pred, average="macro", zero_division=0)
        ),
        "recall_macro": float(
            recall_score(y_true, y_pred, average="macro", zero_division=0)
        ),
        "f1_macro": float(
            f1_score(y_true, y_pred, average="macro", zero_division=0)
        ),
        "confusion_matrix": matrix.tolist(),
        "per_class_metrics": {
            name: report[name] for name in class_names
        },
        "test_samples": int(len(y_true)),
        "class_names": list(class_names)
    }


def measure_inference_time(model, sample_batch, warmup_runs=3, runs=10):
    """Measure average batch inference latency."""

    if runs < 1 or warmup_runs < 0:
        raise ValueError("Invalid timing configuration.")

    def synchronize(output):
        if isinstance(output, dict):
            for value in output.values():
                synchronize(value)
        elif isinstance(output, (tuple, list)):
            for value in output:
                synchronize(value)
        elif hasattr(output, "numpy"):
            output.numpy()

    for _ in range(warmup_runs):
        synchronize(model(sample_batch, training=False))

    timings = []

    for _ in range(runs):
        start = time.perf_counter()
        output = model(sample_batch, training=False)
        synchronize(output)
        timings.append(time.perf_counter() - start)

    average = float(np.mean(timings))

    return {
        "average_batch_seconds": average,
        "average_batch_milliseconds": average * 1000,
        "batch_size": int(sample_batch.shape[0]),
        "runs": runs
    }


def get_model_size_mb(model_path):
    """Return model file size in megabytes."""

    path = Path(model_path)

    if not path.is_file():
        raise FileNotFoundError(f"Model file not found: {path}")

    return round(path.stat().st_size / (1024 * 1024), 4)


def save_evaluation_report(metrics, output_path):
    """Save evaluation metrics as JSON."""

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with output_path.open("w", encoding="utf-8") as file:
        json.dump(metrics, file, indent=2, allow_nan=False)


def save_confusion_matrix(metrics, output_path):
    """Save a labelled confusion-matrix image."""

    matrix = np.asarray(metrics["confusion_matrix"])
    names = metrics["class_names"]

    if matrix.shape != (len(names), len(names)):
        raise ValueError("Confusion matrix dimensions do not match classes.")

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    figure, axis = plt.subplots(figsize=(12, 10))
    display = axis.imshow(matrix, interpolation="nearest")
    figure.colorbar(display, ax=axis)

    axis.set(
        xticks=np.arange(len(names)),
        yticks=np.arange(len(names)),
        xticklabels=names,
        yticklabels=names,
        xlabel="Predicted label",
        ylabel="True label",
        title="Confusion Matrix"
    )

    plt.setp(axis.get_xticklabels(), rotation=45, ha="right")
    figure.tight_layout()
    figure.savefig(output_path, dpi=200)
    plt.close(figure)


def save_training_curves(history, output_directory):
    """Save loss and accuracy curves from a Keras History object."""

    output_directory = Path(output_directory)
    output_directory.mkdir(parents=True, exist_ok=True)

    history_data = history.history

    for metric in ("loss", "accuracy"):
        if metric not in history_data:
            continue

        figure, axis = plt.subplots(figsize=(8, 5))
        axis.plot(history_data[metric], label=f"Training {metric}")

        validation_key = f"val_{metric}"
        if validation_key in history_data:
            axis.plot(
                history_data[validation_key],
                label=f"Validation {metric}"
            )

        axis.set_xlabel("Epoch")
        axis.set_ylabel(metric.capitalize())
        axis.set_title(f"Training and Validation {metric.capitalize()}")
        axis.legend()
        axis.grid(True)
        figure.tight_layout()
        figure.savefig(
            output_directory / f"{metric}_curve.png",
            dpi=200
        )
        plt.close(figure)
