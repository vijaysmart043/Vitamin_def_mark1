import hashlib
import sqlite3
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import inspect, text

from app import create_app
from app.extensions import db
from app.models import (
    REFERENCE_BODY_AREAS,
    REFERENCE_EVIDENCE_TYPES,
    REFERENCE_SEARCH_STATUSES,
    DatasetRecord,
    DatasetReferenceAsset,
    DatasetReferenceEvidenceDocument,
    DatasetReferenceEvidenceReview,
    User,
)
from reference_evidence_validation import (
    canonical_evidence_snapshot,
    evidence_snapshot_sha256,
)


class DatasetReferenceAssetModelTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.app = create_app({
            "TESTING": True,
            "SECRET_KEY": "reference-asset-test-secret",
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            "WTF_CSRF_ENABLED": False,
            "UPLOAD_FOLDER": str(Path(self.temp_dir.name) / "uploads"),
        })
        self.app_context = self.app.app_context()
        self.app_context.push()
        reviewer = User(
            username="reference-reviewer",
            email="reference-reviewer@example.test",
            password_hash="test-hash",
            role="admin",
        )
        db.session.add(reviewer)
        db.session.commit()
        self.reviewer_id = reviewer.id

    def tearDown(self):
        db.session.remove()
        db.engine.dispose()
        self.app_context.pop()
        self.temp_dir.cleanup()

    def test_reference_asset_defaults_pending_and_has_no_training_fields(self):
        asset = DatasetReferenceAsset(
            stored_image_path="dataset/references/example.jpg",
            sha256="a" * 64,
        )
        db.session.add(asset)
        db.session.flush()

        self.assertEqual(
            asset.reference_search_status,
            "PENDING_REFERENCE_REVIEW",
        )
        columns = set(DatasetReferenceAsset.__table__.columns.keys())
        self.assertNotIn("target_class", columns)
        self.assertNotIn("training_approved", columns)
        self.assertTrue({
            "source_name",
            "source_url",
            "source_identifier",
            "original_source_path",
            "source_label_unverified",
            "stored_image_path",
            "filename_extension",
            "detected_format",
            "provenance_json",
            "sha256",
            "body_area",
            "reference_search_status",
            "exclusion_reason",
            "licence",
            "rights_evidence_reference",
            "reviewed_by_user_id",
            "reviewed_at",
            "created_at",
        }.issubset(columns))

    def test_database_default_is_pending_reference_review(self):
        db.session.execute(
            text(
                "INSERT INTO dataset_reference_asset "
                "(stored_image_path, sha256) "
                "VALUES (:path, :sha256)"
            ),
            {
                "path": "dataset/references/database-default.jpg",
                "sha256": "b" * 64,
            },
        )
        status = db.session.execute(
            text(
                "SELECT reference_search_status "
                "FROM dataset_reference_asset "
                "WHERE stored_image_path = :path"
            ),
            {"path": "dataset/references/database-default.jpg"},
        ).scalar_one()

        self.assertEqual(status, "PENDING_REFERENCE_REVIEW")

    def test_only_supported_body_areas_are_accepted(self):
        for area in REFERENCE_BODY_AREAS:
            with self.subTest(area=area):
                asset = DatasetReferenceAsset(body_area=area.title())
                self.assertEqual(asset.body_area, area)

        for area in ("hair", "skin lesion", "", None):
            if area is None:
                continue
            with self.subTest(area=area):
                with self.assertRaises(ValueError):
                    DatasetReferenceAsset(body_area=area)

    def test_only_defined_reference_statuses_are_accepted(self):
        for status in REFERENCE_SEARCH_STATUSES:
            with self.subTest(status=status):
                asset = DatasetReferenceAsset(
                    reference_search_status=status
                )
                self.assertEqual(asset.reference_search_status, status)

        for status in ("APPROVED", "PENDING", "UNKNOWN", ""):
            with self.subTest(status=status):
                with self.assertRaises(ValueError):
                    DatasetReferenceAsset(
                        reference_search_status=status
                    )

    def test_sha256_requires_exactly_64_hexadecimal_characters(self):
        valid = DatasetReferenceAsset(sha256="A" * 64)
        self.assertEqual(valid.sha256, "a" * 64)

        for digest in (
            None,
            "a" * 63,
            "a" * 65,
            "g" * 64,
            "a" * 63 + " ",
        ):
            with self.subTest(digest=digest):
                with self.assertRaises(ValueError):
                    DatasetReferenceAsset(sha256=digest)

    def _eligible_asset(self, **overrides):
        values = {
            "source_name": "Reviewed source",
            "source_url": (
                "https://www.kaggle.com/datasets/"
                "vitamin-observations/reference-records"
            ),
            "source_identifier": "source-dataset-001",
            "original_source_path": "dataset/Label/image.jpg",
            "source_label_unverified": "Label",
            "stored_image_path": "dataset/references/eligible.jpg",
            "filename_extension": ".jpg",
            "detected_format": "JPEG",
            "provenance_json": (
                '{"source_record_identifier":"record-001",'
                '"source_record_url":"https://www.kaggle.com/datasets/'
                'vitamin-observations/reference-records",'
                '"source_type":"KAGGLE_EXTRACTED"}'
            ),
            "sha256": "c" * 64,
            "body_area": "skin",
            "reference_search_status": "REFERENCE_ELIGIBLE",
            "licence": "CC BY 4.0",
            "rights_evidence_reference": "review/evidence-001",
            "reviewed_by_user_id": self.reviewer_id,
            "reviewed_at": datetime.now(timezone.utc),
        }
        values.update(overrides)
        return DatasetReferenceAsset(**values)

    def _add_verified_evidence_reviews(self, asset):
        area = asset.body_area
        document_hashes = {}
        for evidence_type in REFERENCE_EVIDENCE_TYPES:
            digest = hashlib.sha256(
                (asset.source_identifier + evidence_type).encode("utf-8")
            ).hexdigest()
            stored_filename = digest[:48] + ".pdf"
            db.session.add(DatasetReferenceEvidenceDocument(
                asset_id=asset.id,
                evidence_type=evidence_type,
                original_filename=evidence_type.lower() + "-evidence.pdf",
                stored_filename=stored_filename,
                storage_key=(
                    "{}/{}/{}".format(
                        asset.id,
                        evidence_type.lower(),
                        stored_filename,
                    )
                ),
                detected_content_type="application/pdf",
                file_size=100,
                sha256=digest,
                uploaded_by_user_id=self.reviewer_id,
                uploaded_at=datetime.now(timezone.utc),
                is_active=True,
            ))
            document_hashes[evidence_type] = digest
        db.session.flush()
        rationales = {
            "LICENCE": (
                "Compared the licence text with the published source licence "
                "record."
            ),
            "RIGHTS": (
                "Reviewed rights evidence and confirmed permission for "
                "reference-only use."
            ),
            "PROVENANCE": (
                "Compared source URL, identifier, and path with the original "
                "source provenance."
            ),
            "BODY_AREA": (
                "Visually inspected the image and observed the {} area "
                "directly, not the folder label.".format(area)
            ),
        }
        for evidence_type in REFERENCE_EVIDENCE_TYPES:
            snapshot = canonical_evidence_snapshot(
                asset,
                evidence_type,
                [document_hashes[evidence_type]],
            )
            db.session.add(DatasetReferenceEvidenceReview(
                asset_id=asset.id,
                evidence_type=evidence_type,
                decision="VERIFIED",
                evidence_snapshot_json=snapshot,
                evidence_snapshot_sha256=evidence_snapshot_sha256(snapshot),
                rationale=rationales[evidence_type],
                reviewer_user_id=self.reviewer_id,
                reviewed_at=datetime.now(timezone.utc),
            ))

    def test_reference_eligible_requires_review_evidence(self):
        missing_requirements = {
            "licence": " ",
            "rights_evidence_reference": None,
            "body_area": None,
            "reviewed_by_user_id": None,
            "reviewed_at": None,
        }
        for field, value in missing_requirements.items():
            with self.subTest(missing=field):
                db.session.add(self._eligible_asset(**{field: value}))
                with self.assertRaises(ValueError):
                    db.session.flush()
                db.session.rollback()

    def test_nonempty_evidence_text_without_verified_reviews_is_rejected(self):
        asset = self._eligible_asset()
        db.session.add(asset)

        with self.assertRaisesRegex(ValueError, "verified licence evidence"):
            db.session.flush()
        db.session.rollback()

    def test_reference_eligible_accepts_complete_reviewer_approval(self):
        asset = self._eligible_asset(
            body_area="Tongue",
            reference_search_status="PENDING_REFERENCE_REVIEW",
        )
        db.session.add(asset)
        db.session.flush()
        self._add_verified_evidence_reviews(asset)
        db.session.flush()
        asset.reference_search_status = "REFERENCE_ELIGIBLE"
        db.session.flush()

        self.assertEqual(asset.body_area, "tongue")
        self.assertEqual(asset.reference_search_status, "REFERENCE_ELIGIBLE")

    def test_reference_eligibility_rejects_placeholder_review_evidence(self):
        asset = self._eligible_asset(
            reference_search_status="PENDING_REFERENCE_REVIEW",
        )
        db.session.add(asset)
        db.session.flush()
        self._add_verified_evidence_reviews(asset)
        db.session.flush()
        asset.licence = "placeholder licence"
        asset.reference_search_status = "REFERENCE_ELIGIBLE"

        with self.assertRaisesRegex(ValueError, "current, reviewable"):
            db.session.flush()
        db.session.rollback()

    def test_placeholder_provenance_cannot_be_verified(self):
        asset = self._eligible_asset(
            provenance_json='{"source_type":"fixture-only"}',
            reference_search_status="PENDING_REFERENCE_REVIEW",
        )
        db.session.add(asset)
        db.session.flush()
        self._add_verified_evidence_reviews(asset)

        with self.assertRaisesRegex(
            ValueError,
            "Placeholder or incomplete evidence",
        ):
            db.session.flush()
        db.session.rollback()

    def test_reference_eligible_requires_admin_reviewer(self):
        reviewer = User(
            username="reference-customer",
            email="reference-customer@example.test",
            password_hash="test-hash",
            role="customer",
        )
        db.session.add(reviewer)
        db.session.commit()
        asset = self._eligible_asset(reviewed_by_user_id=reviewer.id)
        db.session.add(asset)

        with self.assertRaisesRegex(ValueError, "admin reviewer"):
            db.session.flush()
        db.session.rollback()


class DatasetReferenceAssetMigrationTests(unittest.TestCase):
    def test_initialization_adds_table_and_preserves_legacy_row(self):
        with tempfile.TemporaryDirectory() as directory:
            database_path = Path(directory) / "legacy.db"
            connection = sqlite3.connect(database_path)
            try:
                connection.execute(
                    """
                    CREATE TABLE dataset_record (
                        id INTEGER PRIMARY KEY,
                        image_id VARCHAR(100) NOT NULL UNIQUE,
                        image_path VARCHAR(500) NOT NULL,
                        target_class VARCHAR(100) NOT NULL,
                        source_name VARCHAR(200),
                        source_url VARCHAR(500),
                        patient_group VARCHAR(150),
                        modality VARCHAR(100),
                        licence VARCHAR(150),
                        review_status VARCHAR(50),
                        training_approved BOOLEAN,
                        research_metadata_json TEXT,
                        created_at DATETIME
                    )
                    """
                )
                connection.execute(
                    """
                    CREATE TABLE dataset_reference_asset (
                        id INTEGER PRIMARY KEY,
                        source_name VARCHAR(200),
                        source_url VARCHAR(500),
                        source_identifier VARCHAR(200),
                        original_source_path VARCHAR(1000),
                        source_label_unverified VARCHAR(200),
                        stored_image_path VARCHAR(500),
                        sha256 VARCHAR(64) NOT NULL,
                        body_area VARCHAR(20),
                        reference_search_status VARCHAR(40) NOT NULL
                            DEFAULT 'PENDING_REFERENCE_REVIEW',
                        exclusion_reason TEXT,
                        licence VARCHAR(150),
                        rights_evidence_reference VARCHAR(500),
                        reviewed_by_user_id INTEGER,
                        reviewed_at DATETIME,
                        created_at DATETIME
                    )
                    """
                )
                connection.execute(
                    """
                    INSERT INTO dataset_reference_asset (
                        id, stored_image_path, sha256,
                        reference_search_status
                    ) VALUES (
                        3, 'instance/reference_assets/legacy.jpg',
                        :sha256, 'PENDING_REFERENCE_REVIEW'
                    )
                    """,
                    {"sha256": "d" * 64},
                )
                connection.execute(
                    """
                    INSERT INTO dataset_record (
                        id, image_id, image_path, target_class,
                        review_status, training_approved
                    ) VALUES (
                        17, 'legacy-reference-test', 'dataset/legacy.jpg',
                        'Vitamin C deficiency', 'PENDING', 0
                    )
                    """
                )
                connection.commit()
            finally:
                connection.close()

            app = create_app({
                "TESTING": True,
                "SECRET_KEY": "reference-migration-test-secret",
                "SQLALCHEMY_DATABASE_URI": (
                    "sqlite:///" + database_path.as_posix()
                ),
                "WTF_CSRF_ENABLED": False,
                "UPLOAD_FOLDER": str(Path(directory) / "uploads"),
            })
            with app.app_context():
                self.assertTrue(
                    inspect(db.engine).has_table("dataset_reference_asset")
                )
                legacy = db.session.get(DatasetRecord, 17)
                self.assertIsNotNone(legacy)
                self.assertEqual(legacy.review_status, "PENDING")
                self.assertFalse(legacy.training_approved)
                asset = db.session.get(DatasetReferenceAsset, 3)
                self.assertEqual(
                    asset.reference_search_status,
                    "PENDING_REFERENCE_REVIEW",
                )
                self.assertIsNone(asset.detected_format)
                self.assertTrue(
                    inspect(db.engine).has_table("dataset_reference_review")
                )
                self.assertTrue(
                    inspect(db.engine).has_table(
                        "dataset_reference_evidence_review"
                    )
                )
                unique_indexes = {
                    index["name"]
                    for index in inspect(db.engine).get_indexes(
                        "dataset_reference_asset"
                    )
                    if index.get("unique")
                }
                unique_constraints = {
                    constraint.get("name")
                    for constraint in inspect(
                        db.engine
                    ).get_unique_constraints("dataset_reference_asset")
                }
                self.assertTrue(
                    "uq_dataset_reference_asset_sha256" in unique_indexes
                    or "uq_dataset_reference_asset_sha256"
                    in unique_constraints
                )
                db.session.remove()
                db.engine.dispose()


if __name__ == "__main__":
    unittest.main()
