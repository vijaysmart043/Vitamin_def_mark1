import hashlib
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from app import create_app
from app.extensions import db
from app.models import DatasetReferenceAsset
from app.services import reference_library_import


class ReferenceLibraryImportTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.root = Path(self.temporary_directory.name)
        self.zip_path = self.root / "kaggle.zip"
        self.extracted_root = self.root / "extracted"
        self.extracted_root.mkdir()
        self.storage_root = self.root / "instance" / "reference_assets"
        self.app = create_app({
            "TESTING": True,
            "SECRET_KEY": "reference-import-test-secret",
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            "WTF_CSRF_ENABLED": False,
            "UPLOAD_FOLDER": str(self.root / "uploads"),
            "REFERENCE_ASSET_FOLDER": str(self.storage_root),
        })
        self.app_context = self.app.app_context()
        self.app_context.push()
        self.addCleanup(self.app_context.pop)
        db.session.remove()
        self.addCleanup(db.drop_all)
        self.project_root_patcher = patch.object(
            reference_library_import,
            "PROJECT_ROOT",
            self.root,
        )
        self.project_root_patcher.start()
        self.addCleanup(self.project_root_patcher.stop)

    def tearDown(self):
        db.session.remove()
        db.engine.dispose()

    def _image_bytes(self, format_name="JPEG", color="red"):
        output = io.BytesIO()
        Image.new("RGB", (20, 16), color).save(output, format=format_name)
        return output.getvalue()

    def _manifest_entry(
        self,
        image_bytes,
        source_path="dataset/Unverified label/image.jpg",
        source_label="Unverified label",
        body_area="skin",
    ):
        return {
            "source_type": "KAGGLE_ZIP",
            "source_path": source_path,
            "original_source_path": source_path,
            "source_name": "Test source",
            "source_url": "https://source.example.test/dataset",
            "source_identifier": "test-dataset-001",
            "source_label_unverified": source_label,
            "body_area": body_area,
            "sha256": hashlib.sha256(image_bytes).hexdigest(),
            "licence": "CC BY 4.0",
            "rights_evidence_reference": "test-evidence-reference",
            "provenance": {
                "source_record_identifier": "record-001",
                "source_record_url": (
                    "https://www.kaggle.com/datasets/"
                    "vitamin-observations/reference-records"
                ),
            },
        }

    def _write_sources_and_manifest(self, entries, images):
        with zipfile.ZipFile(self.zip_path, "w") as archive:
            for entry, image_bytes in zip(entries, images):
                archive.writestr(entry["source_path"], image_bytes)
        manifest_path = self.root / "manifest.json"
        manifest_path.write_text(
            json.dumps({"assets": entries}),
            encoding="utf-8",
        )
        return manifest_path

    def _import(self, manifest_path, execute=False):
        return reference_library_import.import_reference_manifest(
            manifest_path,
            self.zip_path,
            self.extracted_root,
            execute=execute,
        )

    def test_default_dry_run_writes_neither_database_nor_storage(self):
        image_bytes = self._image_bytes("WEBP")
        entry = self._manifest_entry(
            image_bytes,
            source_path="dataset/Unverified label/image.jpeg",
        )
        manifest_path = self._write_sources_and_manifest([entry], [image_bytes])

        report = self._import(manifest_path)

        self.assertTrue(report["dry_run"])
        self.assertEqual(report["execution_status"], "DRY_RUN")
        self.assertEqual(report["database_writes"], 0)
        self.assertEqual(report["reference_approvals"], 0)
        self.assertEqual(report["training_approvals"], 0)
        self.assertEqual(DatasetReferenceAsset.query.count(), 0)
        self.assertFalse(self.storage_root.exists())
        self.assertEqual(
            report["records"][0]["status"],
            "READY_TO_IMPORT_PENDING_REVIEW",
        )
        self.assertEqual(report["records"][0]["detected_format"], "WEBP")
        self.assertEqual(report["records"][0]["filename_extension"], ".jpeg")

    def test_explicit_import_stores_asset_pending_review(self):
        image_bytes = self._image_bytes("WEBP")
        entry = self._manifest_entry(
            image_bytes,
            source_path="dataset/Unverified label/image.png",
        )
        manifest_path = self._write_sources_and_manifest([entry], [image_bytes])

        report = self._import(manifest_path, execute=True)

        asset = DatasetReferenceAsset.query.one()
        stored_path = self.root / asset.stored_image_path
        self.assertFalse(report["dry_run"])
        self.assertEqual(
            report["execution_status"],
            "IMPORTED_PENDING_REFERENCE_REVIEW",
        )
        self.assertEqual(report["database_writes"], 1)
        self.assertEqual(
            asset.reference_search_status,
            "PENDING_REFERENCE_REVIEW",
        )
        self.assertEqual(asset.detected_format, "WEBP")
        self.assertEqual(asset.filename_extension, ".png")
        self.assertEqual(asset.source_label_unverified, "Unverified label")
        self.assertEqual(asset.original_source_path, entry["source_path"])
        self.assertEqual(
            hashlib.sha256(stored_path.read_bytes()).hexdigest(),
            asset.sha256,
        )
        self.assertNotIn(
            "training_approved",
            set(DatasetReferenceAsset.__table__.columns.keys()),
        )

        second_report = self._import(manifest_path, execute=True)
        self.assertEqual(second_report["database_writes"], 0)
        self.assertEqual(
            second_report["records"][0]["status"],
            "DUPLICATE_ALREADY_REGISTERED",
        )
        self.assertEqual(DatasetReferenceAsset.query.count(), 1)

    def test_duplicate_manifest_hashes_and_cross_label_conflicts_are_blocked(self):
        image_bytes = self._image_bytes()
        first = self._manifest_entry(image_bytes)
        second = self._manifest_entry(
            image_bytes,
            source_path="dataset/Other unverified label/copy.jpg",
            source_label="Other unverified label",
        )
        manifest_path = self._write_sources_and_manifest(
            [first, second],
            [image_bytes, image_bytes],
        )

        report = self._import(manifest_path, execute=True)

        self.assertEqual(report["database_writes"], 0)
        self.assertEqual(report["execution_status"], "BLOCKED_NO_WRITES")
        self.assertTrue(all(
            record["status"] == "DUPLICATE_IN_MANIFEST"
            for record in report["records"]
        ))
        self.assertEqual(DatasetReferenceAsset.query.count(), 0)
        self.assertFalse(self.storage_root.exists())

    def test_invalid_area_and_corrupt_content_are_blocked(self):
        invalid_area_entry = self._manifest_entry(
            b"not an image",
            source_path="dataset/Unverified label/bad.jpg",
            body_area="Unverified label",
        )
        corrupt_entry = self._manifest_entry(
            b"also not an image",
            source_path="dataset/Unverified label/corrupt.jpg",
        )
        manifest_path = self._write_sources_and_manifest(
            [invalid_area_entry, corrupt_entry],
            [b"not an image", b"also not an image"],
        )

        report = self._import(manifest_path)

        self.assertEqual(report["database_writes"], 0)
        self.assertEqual(
            report["records"][0]["status"],
            "BLOCKED",
        )
        self.assertIn(
            "explicit supported body area",
            report["records"][0]["reason"],
        )
        self.assertEqual(report["records"][1]["status"], "BLOCKED")
        self.assertIn("NON_IMAGE", report["records"][1]["reason"])
        self.assertEqual(DatasetReferenceAsset.query.count(), 0)

    def test_missing_empty_and_placeholder_provenance_are_blocked(self):
        image_bytes = self._image_bytes()
        entry = self._manifest_entry(image_bytes)
        provenance_values = (None, {}, {"source_record": "fixture-only"})

        for provenance in provenance_values:
            with self.subTest(provenance=provenance):
                variant = dict(entry)
                if provenance is None:
                    variant.pop("provenance")
                else:
                    variant["provenance"] = provenance
                manifest_path = self._write_sources_and_manifest(
                    [variant],
                    [image_bytes],
                )

                report = self._import(manifest_path)

                self.assertEqual(report["database_writes"], 0)
                self.assertEqual(
                    report["records"][0]["status"],
                    "BLOCKED",
                )
                self.assertIn(
                    "provenance",
                    report["records"][0]["reason"].lower(),
                )
                self.assertEqual(DatasetReferenceAsset.query.count(), 0)


if __name__ == "__main__":
    unittest.main()
