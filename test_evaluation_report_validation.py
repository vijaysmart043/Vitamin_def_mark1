import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from flask import Flask

from app.routes import evaluation
from app.services.evaluation_report import (
    EvaluationReportError,
    validate_research_evaluation_report,
)
from app.services.image_preprocessing import PREPROCESSING_VERSION
from app.services.model_contract import (
    ARCHITECTURE_PREPROCESSING,
    FRAMEWORK_NAME,
    INPUT_DTYPE,
    INPUT_PIXEL_RANGE,
    RESEARCH_STATUS,
)


class EvaluationReportValidationTests(unittest.TestCase):
    def setUp(self):
        with evaluation.CLASS_LABELS_PATH.open(
            "r",
            encoding="utf-8-sig",
        ) as file:
            self.labels = json.load(file)["classes"]
        self.identity = {
            "dataset_version": "approved_split_manifest.csv",
            "dataset_manifest_sha256": "a" * 64,
            "split_identity": "b" * 64,
            "approval_binding_sha256": "c" * 64,
        }
        self.report = self._valid_report()

    def _valid_report(self):
        count = len(self.labels)
        matrix = [[0] * count for _ in range(count)]
        for index in range(count):
            matrix[index][index] = 1
        per_class = {
            label: {
                "precision": 1.0,
                "recall": 1.0,
                "f1-score": 1.0,
                "support": 1,
            }
            for label in self.labels
        }
        return {
            "training_authorization": "APPROVED",
            "evaluation_status": "COMPLETED",
            "research_status": RESEARCH_STATUS,
            "clinical_use": False,
            "synthetic_only": False,
            "class_indices_are_provisional": False,
            "class_names": list(self.labels),
            "class_indices": {
                label: index for index, label in enumerate(self.labels)
            },
            "accuracy": 1.0,
            "precision_macro": 1.0,
            "recall_macro": 1.0,
            "f1_macro": 1.0,
            "confusion_matrix": matrix,
            "per_class_metrics": per_class,
            "test_samples": count,
            "architecture": "custom_cnn",
            "model_name": "custom_cnn",
            "model_version": "fixture",
            "model_sha256": "d" * 64,
            "architecture_preprocessing": (
                ARCHITECTURE_PREPROCESSING["custom_cnn"]
            ),
            "preprocessing_version": PREPROCESSING_VERSION,
            "input_channels": 3,
            "input_dtype": INPUT_DTYPE,
            "input_range": list(INPUT_PIXEL_RANGE),
            "input_size": [224, 224],
            "framework": FRAMEWORK_NAME,
            "framework_version": "2.16.0",
            "keras_version": "3.3.0",
            **self.identity,
            "training_seed": 13,
            "training_config": {
                "batch_size": 1,
                "epochs_requested": 1,
            },
        }

    def _expected_metadata(self):
        return {
            "preprocessing_version": PREPROCESSING_VERSION,
            "input_channels": 3,
            "input_dtype": INPUT_DTYPE,
            "input_range": list(INPUT_PIXEL_RANGE),
            "framework": FRAMEWORK_NAME,
            **self.identity,
        }

    def test_valid_report_metrics_match_confusion_matrix(self):
        validated = validate_research_evaluation_report(
            self.report,
            self.labels,
            expected_metadata=self._expected_metadata(),
        )
        self.assertEqual(validated["metrics"]["accuracy"], 1.0)
        self.assertEqual(validated["test_samples"], len(self.labels))

    def test_inconsistent_aggregate_metrics_are_rejected(self):
        self.report["accuracy"] = 0.9
        with self.assertRaisesRegex(
            EvaluationReportError,
            "Aggregate metrics",
        ):
            validate_research_evaluation_report(
                self.report,
                self.labels,
                expected_metadata=self._expected_metadata(),
            )

    def test_synthetic_and_malformed_matrices_are_rejected(self):
        synthetic = dict(self.report)
        synthetic["synthetic_only"] = True
        with self.assertRaises(EvaluationReportError):
            validate_research_evaluation_report(synthetic, self.labels)

        malformed = dict(self.report)
        malformed["confusion_matrix"] = [[-1]]
        with self.assertRaises(EvaluationReportError):
            validate_research_evaluation_report(malformed, self.labels)

    def test_evaluation_page_uses_shared_report_validation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            model_root = root / "models"
            run_directory = (
                model_root / "training_runs" / "custom_cnn"
            )
            run_directory.mkdir(parents=True)
            labels_path = root / "class_labels.json"
            config_path = root / "model_config.json"
            report_path = run_directory / "evaluation_report.json"
            labels_path.write_text(
                json.dumps({
                    "classes": self.labels,
                    "num_classes": len(self.labels),
                    "class_indices_are_provisional": False,
                    "clinical_use": False,
                }),
                encoding="utf-8",
            )
            config_path.write_text(
                json.dumps({
                    "framework": FRAMEWORK_NAME,
                    "training_status": "APPROVED",
                    "class_indices_are_provisional": False,
                    "clinical_use": False,
                    "image": {"height": 224, "width": 224},
                }),
                encoding="utf-8",
            )

            app = Flask(__name__)
            with (
                patch.object(evaluation, "PROJECT_ROOT", root),
                patch.object(
                    evaluation,
                    "MODEL_RUNS_DIR",
                    model_root / "training_runs",
                ),
                patch.object(evaluation, "CLASS_LABELS_PATH", labels_path),
                patch.object(evaluation, "MODEL_CONFIG_PATH", config_path),
                patch(
                    "training.src.training_guard.get_approved_dataset_identity",
                    return_value=self.identity,
                ),
            ):
                with app.app_context():
                    report_path.write_text(
                        json.dumps(self.report),
                        encoding="utf-8",
                    )
                    self.assertEqual(
                        len(evaluation.load_research_evaluations()),
                        1,
                    )

                    self.report["accuracy"] = 0.9
                    report_path.write_text(
                        json.dumps(self.report),
                        encoding="utf-8",
                    )
                    self.assertEqual(
                        evaluation.load_research_evaluations(),
                        [],
                    )

                    self.report["accuracy"] = 10**400
                    report_path.write_text(
                        json.dumps(self.report),
                        encoding="utf-8",
                    )
                    self.assertEqual(
                        evaluation.load_research_evaluations(),
                        [],
                    )


if __name__ == "__main__":
    unittest.main()
