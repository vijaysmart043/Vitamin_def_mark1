import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import model_service
from app.model_service import (
    ModelUnavailableError,
    get_model_status,
    predict_image,
)
from app.services.image_preprocessing import PREPROCESSING_VERSION
from app.services.model_contract import (
    ARCHITECTURE_PREPROCESSING,
    FRAMEWORK_NAME,
    INPUT_DTYPE,
    INPUT_PIXEL_RANGE,
    RESEARCH_STATUS,
)


class ModelReadinessTests(unittest.TestCase):
    def setUp(self):
        with model_service.CLASS_LABELS_PATH.open(
            "r",
            encoding="utf-8-sig",
        ) as file:
            self.class_names = json.load(file)["classes"]

        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.project_root = Path(self.temporary_directory.name)
        self.models_directory = self.project_root / "models"
        self.models_directory.mkdir()
        self.manifest_path = (
            self.models_directory / "model_manifest.json"
        )
        self.model_path = self.models_directory / "fixture.keras"
        self.report_path = (
            self.models_directory / "evaluation_report.json"
        )
        self.labels_path = (
            self.project_root / "class_labels.json"
        )
        self.config_path = self.project_root / "model_config.json"

        for attribute, value in (
            ("PROJECT_ROOT", self.project_root),
            ("MODEL_DIR", self.models_directory),
            ("MANIFEST_PATH", self.manifest_path),
            ("CLASS_LABELS_PATH", self.labels_path),
            ("MODEL_CONFIG_PATH", self.config_path),
        ):
            patcher = patch.object(model_service, attribute, value)
            patcher.start()
            self.addCleanup(patcher.stop)

        from training.src import training_guard

        self.approved_identity = {
            "dataset_version": "fixture-manifest.csv",
            "dataset_manifest_sha256": "a" * 64,
            "split_identity": "b" * 64,
            "approval_binding_sha256": "c" * 64,
            "source_register_sha256": "d" * 64,
            "audit_register_sha256": "e" * 64,
        }
        self.authorization_patcher = patch.object(
            training_guard,
            "get_approved_dataset_identity",
            return_value=self.approved_identity.copy(),
        )
        self.authorization_patcher.start()
        self.addCleanup(self.authorization_patcher.stop)

        self._write_json(
            self.labels_path,
            {
                "classes": self.class_names,
                "num_classes": len(self.class_names),
                "class_indices_are_provisional": False,
                "clinical_use": False,
            },
        )
        self._write_json(
            self.config_path,
            {
                "framework": FRAMEWORK_NAME,
                "training_status": "APPROVED",
                "class_indices_are_provisional": False,
                "clinical_use": False,
                "image": {
                    "height": 224,
                    "width": 224,
                    "channels": 3,
                    "color_mode": "RGB",
                },
                "data_governance": {
                    "require_training_approval": True,
                    "require_verified_image": True,
                    "require_verified_sha256": True,
                    "require_final_target_class": True,
                    "require_patient_group": True,
                    "require_modality_review": True,
                    "require_licence_clearance": True,
                    "split_strategy": "PATIENT_GROUP_AWARE",
                    "allow_unapproved_records": False,
                    "prevent_patient_leakage": True,
                    "allow_unknown_patient_independence": False,
                },
            },
        )
        self._write_valid_artifacts()

    def _write_json(self, path, value):
        path.write_text(
            json.dumps(value, allow_nan=False),
            encoding="utf-8",
        )

    def _digest(self, path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def _write_valid_artifacts(self):
        self._write_json(
            self.labels_path,
            {
                "classes": self.class_names,
                "num_classes": len(self.class_names),
                "class_indices_are_provisional": False,
                "clinical_use": False,
            },
        )
        self._write_json(
            self.config_path,
            {
                "framework": FRAMEWORK_NAME,
                "training_status": "APPROVED",
                "class_indices_are_provisional": False,
                "clinical_use": False,
                "image": {
                    "height": 224,
                    "width": 224,
                    "channels": 3,
                    "color_mode": "RGB",
                },
                "data_governance": {
                    "require_training_approval": True,
                    "require_verified_image": True,
                    "require_verified_sha256": True,
                    "require_final_target_class": True,
                    "require_patient_group": True,
                    "require_modality_review": True,
                    "require_licence_clearance": True,
                    "split_strategy": "PATIENT_GROUP_AWARE",
                    "allow_unapproved_records": False,
                    "prevent_patient_leakage": True,
                    "allow_unknown_patient_independence": False,
                },
            },
        )
        self.model_path.write_bytes(b"dummy model artifact for tests")
        model_sha256 = self._digest(self.model_path)
        class_indices = {
            label: index for index, label in enumerate(self.class_names)
        }
        confusion_matrix = [
            [0] * len(self.class_names) for _ in self.class_names
        ]
        for index in range(len(self.class_names)):
            confusion_matrix[index][(index + 1) % len(self.class_names)] = 1
        per_class_metrics = {
            label: {
                "precision": 0.0,
                "recall": 0.0,
                "f1-score": 0.0,
                "support": 1,
            }
            for label in self.class_names
        }
        self.report = {
            "architecture": "custom_cnn",
            "architecture_preprocessing": (
                ARCHITECTURE_PREPROCESSING["custom_cnn"]
            ),
            "model_name": "custom_cnn",
            "model_version": "custom_cnn-fixture",
            "model_sha256": model_sha256,
            "framework": FRAMEWORK_NAME,
            "framework_version": "2.16.0",
            "keras_version": "3.3.0",
            "preprocessing_version": PREPROCESSING_VERSION,
            "input_size": [224, 224],
            "input_channels": 3,
            "input_dtype": INPUT_DTYPE,
            "input_range": list(INPUT_PIXEL_RANGE),
            "class_names": list(self.class_names),
            "class_indices": dict(class_indices),
            "training_authorization": "APPROVED",
            "evaluation_status": "COMPLETED",
            "research_status": RESEARCH_STATUS,
            "clinical_use": False,
            "class_indices_are_provisional": False,
            "synthetic_only": False,
            "dataset_version": "fixture-manifest.csv",
            "dataset_manifest_sha256": "a" * 64,
            "split_identity": "b" * 64,
            "approval_binding_sha256": "c" * 64,
            "training_seed": 42,
            "training_config": {
                "batch_size": 1,
                "epochs_requested": 1,
            },
            "test_samples": len(self.class_names),
            "accuracy": 0.0,
            "precision_macro": 0.0,
            "recall_macro": 0.0,
            "f1_macro": 0.0,
            "confusion_matrix": confusion_matrix,
            "per_class_metrics": per_class_metrics,
        }
        self._write_json(self.report_path, self.report)
        report_sha256 = self._digest(self.report_path)
        self.manifest = {
            "status": "READY_FOR_RESEARCH_INFERENCE",
            "model_path": "models/fixture.keras",
            "model_sha256": model_sha256,
            "model_name": "custom_cnn",
            "model_version": "custom_cnn-fixture",
            "class_labels": list(self.class_names),
            "class_indices": dict(class_indices),
            "class_indices_are_provisional": False,
            "architecture": "custom_cnn",
            "architecture_preprocessing": (
                ARCHITECTURE_PREPROCESSING["custom_cnn"]
            ),
            "framework": FRAMEWORK_NAME,
            "framework_version": "2.16.0",
            "keras_version": "3.3.0",
            "input_size": [224, 224],
            "input_channels": 3,
            "input_dtype": INPUT_DTYPE,
            "input_range": list(INPUT_PIXEL_RANGE),
            "preprocessing_version": PREPROCESSING_VERSION,
            "output_type": "probabilities",
            "training_authorization": "APPROVED",
            "evaluation_status": "COMPLETED",
            "research_status": RESEARCH_STATUS,
            "synthetic_only": False,
            "clinical_use": False,
            "dataset_version": "fixture-manifest.csv",
            "dataset_manifest_sha256": "a" * 64,
            "split_identity": "b" * 64,
            "approval_binding_sha256": "c" * 64,
            "training_seed": 42,
            "evaluation_report_path": "models/evaluation_report.json",
            "evaluation_report_sha256": report_sha256,
        }
        self._write_json(self.manifest_path, self.manifest)

    def _rewrite_report(self, update_hash=True):
        self._write_json(self.report_path, self.report)
        if update_hash:
            self.manifest["evaluation_report_sha256"] = self._digest(
                self.report_path
            )
            self._write_json(self.manifest_path, self.manifest)

    def _rewrite_manifest(self):
        self._write_json(self.manifest_path, self.manifest)

    def test_missing_manifest_keeps_inference_unavailable(self):
        self.manifest_path.unlink()
        status = get_model_status()

        self.assertFalse(status["available"])
        self.assertIn("unavailable", status["message"].lower())
        self.assertNotIn(str(self.manifest_path), status["message"])
        with self.assertRaises(ModelUnavailableError):
            predict_image(self.project_root / "not-read.png")

    def test_expected_readiness_errors_return_safe_unavailable_status(self):
        private_path = str(self.project_root / "private" / "artifact.keras")
        with patch.object(
            model_service,
            "_verified_manifest_unchecked",
            side_effect=OSError(private_path),
        ):
            status = get_model_status()

        self.assertFalse(status["available"])
        self.assertNotIn(private_path, status["message"])

    def test_complete_consistent_temporary_metadata_is_accepted(self):
        manifest, model_path = model_service._verified_manifest()

        self.assertEqual(manifest, self.manifest)
        self.assertEqual(model_path, self.model_path.resolve())

    def test_malformed_or_incomplete_manifest_is_rejected(self):
        self.manifest_path.write_text("{", encoding="utf-8")
        with self.assertRaises(ModelUnavailableError):
            model_service._verified_manifest()

        self._write_valid_artifacts()
        del self.manifest["keras_version"]
        self._rewrite_manifest()
        with self.assertRaisesRegex(ModelUnavailableError, "incomplete"):
            model_service._verified_manifest()

        self._write_valid_artifacts()
        self.report_path.write_text("{", encoding="utf-8")
        self.manifest["evaluation_report_sha256"] = self._digest(
            self.report_path
        )
        self._rewrite_manifest()
        with self.assertRaises(ModelUnavailableError):
            model_service._verified_manifest()

    def test_manifest_training_authorization_and_live_guard_are_required(self):
        self.manifest["training_authorization"] = "PENDING"
        self._rewrite_manifest()
        with self.assertRaisesRegex(ModelUnavailableError, "authorization"):
            model_service._verified_manifest()

        self._write_valid_artifacts()
        config = json.loads(self.config_path.read_text(encoding="utf-8"))
        config["training_status"] = "BLOCKED_PENDING_DATASET_APPROVAL"
        self._write_json(self.config_path, config)
        with self.assertRaisesRegex(ModelUnavailableError, "remains blocked"):
            model_service._verified_manifest()

        self._write_valid_artifacts()
        config = json.loads(self.config_path.read_text(encoding="utf-8"))
        config["class_indices_are_provisional"] = True
        self._write_json(self.config_path, config)
        with self.assertRaisesRegex(ModelUnavailableError, "provisional"):
            model_service._verified_manifest()

        self._write_valid_artifacts()
        from training.src import training_guard

        with patch.object(
            training_guard,
            "get_approved_dataset_identity",
            side_effect=RuntimeError("approval not granted"),
        ):
            with self.assertRaisesRegex(ModelUnavailableError, "authorization"):
                model_service._verified_manifest()

        with patch.object(
            training_guard,
            "get_approved_dataset_identity",
            side_effect=RuntimeError("malformed approval evidence"),
        ):
            with self.assertRaisesRegex(ModelUnavailableError, "authorization"):
                model_service._verified_manifest()

    def test_dataset_approval_identity_must_match_manifest(self):
        from training.src import training_guard

        with patch.object(
            training_guard,
            "get_approved_dataset_identity",
            return_value={
                **self.approved_identity,
                "split_identity": "f" * 64,
            },
        ):
            with self.assertRaisesRegex(ModelUnavailableError, "dataset identity"):
                model_service._verified_manifest()

        with patch.object(
            training_guard,
            "get_approved_dataset_identity",
            return_value={
                **self.approved_identity,
                "approval_binding_sha256": "f" * 64,
            },
        ):
            with self.assertRaisesRegex(ModelUnavailableError, "dataset identity"):
                model_service._verified_manifest()

    def test_synthetic_evaluation_cannot_satisfy_readiness(self):
        self.report["synthetic_only"] = True
        self._rewrite_report()

        with self.assertRaisesRegex(ModelUnavailableError, "evaluation"):
            model_service._verified_manifest()

        self._write_valid_artifacts()
        self.manifest["synthetic_only"] = True
        self._rewrite_manifest()
        with self.assertRaisesRegex(ModelUnavailableError, "non-synthetic"):
            model_service._verified_manifest()

    def test_clinical_use_flags_must_remain_disabled(self):
        self.manifest["clinical_use"] = True
        self._rewrite_manifest()
        with self.assertRaisesRegex(ModelUnavailableError, "Clinical-use"):
            model_service._verified_manifest()

        self._write_valid_artifacts()
        labels = {
            "classes": self.class_names,
            "num_classes": len(self.class_names),
            "class_indices_are_provisional": False,
            "clinical_use": True,
        }
        self._write_json(self.labels_path, labels)
        with self.assertRaisesRegex(ModelUnavailableError, "Clinical-use"):
            model_service._verified_manifest()

    def test_changed_model_or_evaluation_file_invalidates_its_hash(self):
        self.model_path.write_bytes(b"changed dummy artifact")
        with self.assertRaisesRegex(ModelUnavailableError, "integrity"):
            model_service._verified_manifest()

        self._write_valid_artifacts()
        with self.report_path.open("ab") as report_file:
            report_file.write(b" ")
        with self.assertRaisesRegex(ModelUnavailableError, "integrity"):
            model_service._verified_manifest()

    def test_changed_class_order_or_mapping_is_rejected(self):
        first, second = self.class_names[:2]
        self.manifest["class_indices"][first] = 1
        self.manifest["class_indices"][second] = 0
        self._rewrite_manifest()
        with self.assertRaisesRegex(ModelUnavailableError, "class indices"):
            model_service._verified_manifest()

        self._write_valid_artifacts()
        labels = {
            "classes": [second, first, *self.class_names[2:]],
            "num_classes": len(self.class_names),
            "class_indices_are_provisional": False,
            "clinical_use": False,
        }
        self._write_json(self.labels_path, labels)
        with self.assertRaisesRegex(ModelUnavailableError, "class labels"):
            model_service._verified_manifest()

        self._write_valid_artifacts()
        labels = json.loads(self.labels_path.read_text(encoding="utf-8"))
        labels["num_classes"] = 13
        self._write_json(self.labels_path, labels)
        with self.assertRaisesRegex(ModelUnavailableError, "14 classes"):
            model_service._verified_manifest()

        self._write_json(
            self.labels_path,
            {
                "classes": self.class_names,
                "num_classes": len(self.class_names),
                "class_indices_are_provisional": False,
                "clinical_use": False,
            },
        )
        self._write_valid_artifacts()
        self.report["class_indices"][first] = 1
        self.report["class_indices"][second] = 0
        self._rewrite_report()
        with self.assertRaisesRegex(ModelUnavailableError, "evaluation"):
            model_service._verified_manifest()

    def test_preprocessing_input_and_model_configuration_mismatches_fail(self):
        mutations = (
            ("preprocessing_version", "unknown-version"),
            ("architecture_preprocessing", "unverified-method"),
            ("input_dtype", "uint8"),
            ("input_range", [0, 1]),
            ("framework", "Different framework"),
        )
        for key, value in mutations:
            with self.subTest(key=key):
                self._write_valid_artifacts()
                self.manifest[key] = value
                self._rewrite_manifest()
                with self.assertRaises(ModelUnavailableError):
                    model_service._verified_manifest()

        self._write_valid_artifacts()
        config = json.loads(self.config_path.read_text(encoding="utf-8"))
        config["image"]["width"] = 128
        self._write_json(self.config_path, config)
        with self.assertRaisesRegex(ModelUnavailableError, "dimensions"):
            model_service._verified_manifest()

        self._write_valid_artifacts()
        config = json.loads(self.config_path.read_text(encoding="utf-8"))
        config["image"]["color_mode"] = "BGR"
        self._write_json(self.config_path, config)
        with self.assertRaisesRegex(ModelUnavailableError, "RGB"):
            model_service._verified_manifest()

    def test_malformed_image_dimensions_and_seed_are_rejected(self):
        config = json.loads(self.config_path.read_text(encoding="utf-8"))
        config["image"]["width"] = True
        self._write_json(self.config_path, config)
        with self.assertRaisesRegex(ModelUnavailableError, "dimensions"):
            model_service._verified_manifest()

        self._write_valid_artifacts()
        self.manifest["training_seed"] = -1
        self._rewrite_manifest()
        with self.assertRaisesRegex(ModelUnavailableError, "training seed"):
            model_service._verified_manifest()

        self._write_valid_artifacts()
        config = json.loads(self.config_path.read_text(encoding="utf-8"))
        config["data_governance"]["allow_unknown_patient_independence"] = True
        self._write_json(self.config_path, config)
        with self.assertRaisesRegex(ModelUnavailableError, "governance"):
            model_service._verified_manifest()

    def test_dataset_provenance_and_report_consistency_are_required(self):
        self.manifest["dataset_manifest_sha256"] = "b" * 64
        self._rewrite_manifest()
        with self.assertRaisesRegex(ModelUnavailableError, "approval evidence"):
            model_service._verified_manifest()

        self._write_valid_artifacts()
        self.report["framework_version"] = "2.17.0"
        self._rewrite_report()
        with self.assertRaisesRegex(ModelUnavailableError, "report"):
            model_service._verified_manifest()

        self._write_valid_artifacts()
        self.report["dataset_version"] = "different-manifest.csv"
        self._rewrite_report()
        with self.assertRaisesRegex(ModelUnavailableError, "report"):
            model_service._verified_manifest()

    def test_supported_architectures_have_explicit_preprocessing_contracts(self):
        for architecture, preprocessing in ARCHITECTURE_PREPROCESSING.items():
            with self.subTest(architecture=architecture):
                self._write_valid_artifacts()
                self.manifest["architecture"] = architecture
                self.manifest["model_name"] = architecture
                self.manifest["architecture_preprocessing"] = preprocessing
                self.report["architecture"] = architecture
                self.report["model_name"] = architecture
                self.report["architecture_preprocessing"] = preprocessing
                self._rewrite_report()
                self._rewrite_manifest()

                verified, _ = model_service._verified_manifest()
                self.assertEqual(verified["architecture"], architecture)

    def test_metrics_must_match_the_confusion_matrix(self):
        self.report["accuracy"] = 0.5
        self._rewrite_report()

        with self.assertRaisesRegex(ModelUnavailableError, "Aggregate metrics"):
            model_service._verified_manifest()

    def test_changed_runtime_versions_invalidate_readiness(self):
        with self.assertRaisesRegex(ModelUnavailableError, "versions"):
            model_service._validate_runtime_versions(
                self.manifest,
                tensorflow_version="2.17.0",
                keras_version="3.3.0",
            )

        with self.assertRaisesRegex(ModelUnavailableError, "versions"):
            model_service._validate_runtime_versions(
                self.manifest,
                tensorflow_version="2.16.0",
                keras_version="3.4.0",
            )


class DatasetManifestGateTests(unittest.TestCase):
    def test_synthetic_only_record_is_rejected_before_image_access(self):
        import pandas as pd

        from training.src.manifest_validator import validate_manifest

        record = {
            "source_family": "fixture",
            "source_record_id": "record-1",
            "image_path": "nonexistent-synthetic-fixture.png",
            "target_class": "Fixture class",
            "patient_group_id": "fixture-group",
            "partition": "train",
            "modality": "fixture",
            "sha256": "0" * 64,
            "licence_clearance": "true",
            "training_approval": "true",
            "final_target_approved": "true",
            "synthetic_only": "true",
        }
        with tempfile.TemporaryDirectory() as directory:
            manifest_path = Path(directory) / "fixture.csv"
            pd.DataFrame([record]).to_csv(manifest_path, index=False)

            with self.assertRaisesRegex(ValueError, "exclude synthetic"):
                validate_manifest(manifest_path, ["Fixture class"])


if __name__ == "__main__":
    unittest.main()
