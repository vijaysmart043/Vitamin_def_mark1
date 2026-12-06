import csv
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from training.src import training_guard
from training.src.dataset_identity import compute_split_identity


class TrainingGuardTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        root = Path(self.temporary_directory.name)
        self.source_path = root / "source.csv"
        self.audit_path = root / "audit.csv"
        self.config_path = root / "model_config.json"
        self.split_path = root / "approved_split_manifest.csv"
        self.binding_path = root / "approval_binding.json"
        self.signature_path = root / "approval_binding.sig"
        self.public_key_path = root / "test-only-placeholder-not-a-key.pem"
        self.public_key_path.write_bytes(b"test fixture placeholder; not a key")

        for attribute, path in (
            ("SOURCE", self.source_path),
            ("AUDIT", self.audit_path),
            ("CONFIG", self.config_path),
            ("SPLIT_MANIFEST", self.split_path),
            ("APPROVAL_BINDING", self.binding_path),
            ("APPROVAL_SIGNATURE", self.signature_path),
        ):
            patcher = patch.object(training_guard, attribute, path)
            patcher.start()
            self.addCleanup(patcher.stop)

        environment_patcher = patch.dict(
            os.environ,
            {
                training_guard.APPROVAL_PUBLIC_KEY_ENV:
                    str(self.public_key_path)
            },
        )
        environment_patcher.start()
        self.addCleanup(environment_patcher.stop)

        self.records = [
            {
                "source_family": "fixture",
                "source_record_id": "record-1",
                "image_path": "not-opened/train-1.png",
                "target_class": "Fixture class",
                "patient_group_id": "patient-1",
                "partition": "train",
                "modality": "fixture",
                "sha256": "1" * 64,
                "licence_clearance": "true",
                "training_approval": "true",
                "final_target_approved": "true",
                "synthetic_only": "false",
            },
            {
                "source_family": "fixture",
                "source_record_id": "record-2",
                "image_path": "not-opened/validation-1.png",
                "target_class": "Fixture class",
                "patient_group_id": "patient-2",
                "partition": "validation",
                "modality": "fixture",
                "sha256": "2" * 64,
                "licence_clearance": "true",
                "training_approval": "true",
                "final_target_approved": "true",
                "synthetic_only": "false",
            },
            {
                "source_family": "fixture",
                "source_record_id": "record-3",
                "image_path": "not-opened/test-1.png",
                "target_class": "Fixture class",
                "patient_group_id": "patient-3",
                "partition": "test",
                "modality": "fixture",
                "sha256": "3" * 64,
                "licence_clearance": "true",
                "training_approval": "true",
                "final_target_approved": "true",
                "synthetic_only": "false",
            },
        ]
        self.source_records = [
            {
                "source_family": row["source_family"],
                "source_record_id": row["source_record_id"],
                "training_approval_final": "Yes",
                "admin_training_approved": "true",
                "dataset_partition": row["partition"],
            }
            for row in self.records
        ]
        self.audit_records = [
            {
                "source_family": row["source_family"],
                "source_record_id": row["source_record_id"],
                "eligibility_status": (
                    "ELIGIBLE_FOR_SPLIT_REVIEW_NOT_TRAINING"
                ),
                "blocker_count": "0",
                "exclusion_reasons": "",
            }
            for row in self.records
        ]
        self._write_config()
        self._write_approval_files()

    def _write_config(self, **updates):
        config = {
            "training_status": "APPROVED",
            "data_governance": {"allow_unapproved_records": False},
        }
        config.update(updates)
        self.config_path.write_text(
            json.dumps(config),
            encoding="utf-8",
        )

    def _write_csv(self, path, rows, columns):
        with path.open("w", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=columns)
            writer.writeheader()
            writer.writerows(rows)

    def _write_approval_files(self):
        source_columns = list(training_guard.SOURCE_COLUMNS)
        audit_columns = list(training_guard.AUDIT_COLUMNS)
        manifest_columns = list(training_guard.MANIFEST_COLUMNS)
        self._write_csv(
            self.source_path,
            self.source_records,
            source_columns,
        )
        self._write_csv(
            self.audit_path,
            self.audit_records,
            audit_columns,
        )
        self._write_csv(
            self.split_path,
            self.records,
            manifest_columns,
        )

        source_bytes = self.source_path.read_bytes()
        audit_bytes = self.audit_path.read_bytes()
        manifest_bytes = self.split_path.read_bytes()
        dataset_version = self.split_path.name
        split_identity = compute_split_identity(
            self.records,
            dataset_version,
        )
        binding = {
            "binding_version": 1,
            "dataset_version": dataset_version,
            "dataset_manifest_sha256": hashlib.sha256(
                manifest_bytes
            ).hexdigest(),
            "split_identity": split_identity,
            "source_register_sha256": hashlib.sha256(
                source_bytes
            ).hexdigest(),
            "audit_register_sha256": hashlib.sha256(
                audit_bytes
            ).hexdigest(),
        }
        self.binding_path.write_text(
            json.dumps(binding),
            encoding="utf-8",
        )
        self.signature_path.write_bytes(b"\x00" * 64)

    def _assert_blocked(self):
        authorized, failures = training_guard.check_training_authorization()
        self.assertFalse(authorized)
        self.assertTrue(failures)

    def test_approval_is_blocked_without_ed25519_verifier(self):
        authorized, failures = training_guard.check_training_authorization()

        self.assertFalse(authorized)
        self.assertIn(
            failures[0],
            {
                "ED25519_VERIFIER_UNAVAILABLE",
                "ED25519_VERIFIER_NOT_IMPLEMENTED",
            },
        )

    def _split_identity(self):
        return compute_split_identity(self.records, self.split_path.name)

    def test_missing_detached_signature_is_rejected(self):
        self.signature_path.unlink()
        self._assert_blocked()

    def test_malformed_detached_signature_is_rejected(self):
        self.signature_path.write_bytes(b"short")
        authorized, failures = training_guard.check_training_authorization()

        self.assertFalse(authorized)
        self.assertIn("APPROVAL_SIGNATURE_INVALID", failures)

    def test_missing_external_public_key_configuration_is_rejected(self):
        with patch.dict(
            os.environ,
            {training_guard.APPROVAL_PUBLIC_KEY_ENV: ""},
        ):
            authorized, failures = training_guard.check_training_authorization()

        self.assertFalse(authorized)
        self.assertIn("APPROVAL_PUBLIC_KEY_NOT_CONFIGURED", failures)

    def test_public_key_inside_trusted_project_is_rejected(self):
        with patch.object(training_guard, "ROOT", Path(self.temporary_directory.name)):
            authorized, failures = training_guard.check_training_authorization()

        self.assertFalse(authorized)
        self.assertIn("APPROVAL_PUBLIC_KEY_NOT_EXTERNAL", failures)

    def test_empty_source_csv_is_rejected(self):
        self.source_path.write_bytes(b"")
        self._assert_blocked()

    def test_empty_audit_csv_is_rejected(self):
        self.audit_path.write_bytes(b"")
        self._assert_blocked()

    def test_header_only_registers_are_rejected(self):
        self._write_csv(
            self.source_path,
            [],
            list(training_guard.SOURCE_COLUMNS),
        )
        self._assert_blocked()

        self._write_approval_files()
        self._write_csv(
            self.audit_path,
            [],
            list(training_guard.AUDIT_COLUMNS),
        )
        self._assert_blocked()

    def test_missing_approval_fields_are_rejected(self):
        source_rows = [
            {
                key: value
                for key, value in row.items()
                if key != "training_approval_final"
            }
            for row in self.source_records
        ]
        self._write_csv(
            self.source_path,
            source_rows,
            [
                column for column in training_guard.SOURCE_COLUMNS
                if column != "training_approval_final"
            ],
        )
        self._assert_blocked()

    def test_invalid_approval_values_are_rejected(self):
        self.source_records[0]["training_approval_final"] = "Pending"
        self._write_approval_files()
        self._assert_blocked()

    def test_duplicate_approval_records_are_rejected(self):
        self.source_records.append(dict(self.source_records[0]))
        self._write_approval_files()
        self._assert_blocked()

        self.source_records.pop()
        self._write_approval_files()
        self.audit_records.append(dict(self.audit_records[0]))
        self._write_approval_files()
        self._assert_blocked()

    def test_mismatched_register_and_manifest_identifiers_are_rejected(self):
        self.audit_records[0]["source_record_id"] = "different-record"
        self._write_approval_files()
        self._assert_blocked()

    def test_mismatched_dataset_version_or_split_identity_is_rejected(self):
        binding = json.loads(
            self.binding_path.read_text(encoding="utf-8")
        )
        for field in ("dataset_version", "split_identity"):
            with self.subTest(field=field):
                original = binding[field]
                binding[field] = "stale-" + original
                self.binding_path.write_text(
                    json.dumps(binding),
                    encoding="utf-8",
                )
                self._assert_blocked()
                binding[field] = original
                self._write_approval_files()

    def test_stale_approval_register_evidence_is_rejected(self):
        self.source_records[0]["admin_training_approved"] = "false"
        self._write_csv(
            self.source_path,
            self.source_records,
            list(training_guard.SOURCE_COLUMNS),
        )
        self._assert_blocked()

    def test_stale_manifest_identity_is_rejected(self):
        with self.split_path.open("a", encoding="utf-8") as file:
            file.write("\n")
        self._assert_blocked()

    def test_manifest_validator_rejects_mismatched_approval_identity(self):
        from training.src.manifest_validator import validate_manifest

        approved_identity = {
            "dataset_version": self.split_path.name,
            "dataset_manifest_sha256": hashlib.sha256(
                self.split_path.read_bytes()
            ).hexdigest(),
            "split_identity": "f" * 64,
        }
        with self.assertRaisesRegex(ValueError, "approved identity"):
            validate_manifest(
                self.split_path,
                ["Fixture class"],
                approved_identity=approved_identity,
            )


if __name__ == "__main__":
    unittest.main()
