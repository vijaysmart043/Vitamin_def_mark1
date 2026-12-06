import hashlib
import io
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageEnhance
from sqlalchemy import text

from app import create_app
from app.extensions import db
from app.models import (
    DatasetRecord,
    DatasetReferenceAsset,
    DatasetReferenceEvidenceDocument,
    DatasetReferenceEvidenceReview,
    User,
)
from app.services import dataset_image_search
from app.services.dataset_image_search import search_dataset_images
from reference_evidence_validation import (
    REFERENCE_EVIDENCE_TYPES,
    canonical_evidence_snapshot,
    evidence_snapshot_sha256,
)


class DatasetImageSearchTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.root = Path(self.temporary_directory.name)
        self.dataset_directory = self.root / "dataset"
        self.dataset_directory.mkdir()
        self.app = create_app({
            "TESTING": True,
            "SECRET_KEY": "dataset-image-search-test-secret",
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            "WTF_CSRF_ENABLED": False,
            "UPLOAD_FOLDER": str(self.root / "uploads"),
            "REFERENCE_ASSET_FOLDER": str(
                self.root / "reference-assets"
            ),
            "REFERENCE_EVIDENCE_FOLDER": str(
                self.root / "reference-evidence"
            ),
        })
        self.app_context = self.app.app_context()
        self.app_context.push()
        self.addCleanup(self.app_context.pop)
        db.create_all()
        self.addCleanup(db.drop_all)
        reviewer = User(
            username="reference-admin",
            email="reference-admin@example.test",
            password_hash="test-hash",
            role="admin",
        )
        db.session.add(reviewer)
        db.session.commit()
        self.reviewer_id = reviewer.id
        self.project_root_patcher = patch.object(
            dataset_image_search,
            "PROJECT_ROOT",
            self.root,
        )
        self.project_root_patcher.start()
        self.addCleanup(self.project_root_patcher.stop)
        dataset_image_search.clear_dataset_image_search_cache()
        self.addCleanup(dataset_image_search.clear_dataset_image_search_cache)

    def _image_bytes(self, brightness=1.0, format_name="PNG"):
        image = Image.new("RGB", (72, 72))
        pixels = image.load()
        for y in range(72):
            for x in range(72):
                level = min(220, 30 + x * 2 + (y // 12) * 3)
                pixels[x, y] = (level, level, level)
        if brightness != 1.0:
            image = ImageEnhance.Brightness(image).enhance(brightness)
        output = io.BytesIO()
        image.save(output, format=format_name)
        return output.getvalue()

    def _add_record(
        self,
        image_bytes,
        image_id,
        body_area="skin",
        review_status="REVIEW_CHECKS_PASSED",
        training_approved=False,
        image_path=None,
    ):
        if image_path is None:
            relative_path = Path("dataset") / (image_id + ".png")
            full_path = self.root / relative_path
            full_path.write_bytes(image_bytes)
            image_path = str(relative_path)
        metadata = {
            "sha256": hashlib.sha256(image_bytes).hexdigest(),
            "expected_sha256": hashlib.sha256(image_bytes).hexdigest(),
            "body_area": body_area,
            "admin_review": {
                "clinical_decision": "ACCEPTED",
                "rights_decision": "ACCEPTED",
                "verified_licence": "CC BY 4.0",
                "rights_evidence_reference": "review-record-123",
            },
        }
        record = DatasetRecord(
            image_id=image_id,
            image_path=image_path,
            target_class="Vitamin C deficiency",
            source_name="Research source",
            source_url="https://research.example.test/image",
            modality=body_area,
            licence="CC BY 4.0",
            review_status=review_status,
            training_approved=training_approved,
            research_metadata_json=json.dumps(metadata),
        )
        db.session.add(record)
        db.session.commit()
        return record

    def _add_reference_asset(
        self,
        image_bytes,
        source_identifier,
        body_area="skin",
        status="REFERENCE_ELIGIBLE",
        image_path=None,
    ):
        if image_path is None:
            relative_path = Path("reference-assets") / (
                source_identifier + ".png"
            )
            full_path = self.root / relative_path
            full_path.parent.mkdir(parents=True, exist_ok=True)
            full_path.write_bytes(image_bytes)
            image_path = relative_path.as_posix()

        reviewer_id = None
        reviewed_at = None
        if status == "REFERENCE_ELIGIBLE":
            reviewer_id = self.reviewer_id
            reviewed_at = datetime.now(timezone.utc)

        asset = DatasetReferenceAsset(
            source_name="Reference source",
            source_url=(
                "https://www.kaggle.com/datasets/"
                "vitamin-observations/reference-records"
            ),
            source_identifier=source_identifier,
            original_source_path="source/skin/image.png",
            source_label_unverified="Unverified folder",
            stored_image_path=image_path,
            filename_extension=".png",
            detected_format="PNG",
            provenance_json=(
                '{"source_record_identifier":"record-001",'
                '"source_record_url":"https://www.kaggle.com/datasets/'
                'vitamin-observations/reference-records"}'
            ),
            sha256=hashlib.sha256(image_bytes).hexdigest(),
            body_area=body_area,
            reference_search_status="PENDING_REFERENCE_REVIEW",
            licence="CC BY 4.0" if status == "REFERENCE_ELIGIBLE" else None,
            rights_evidence_reference=(
                "rights-record-001"
                if status == "REFERENCE_ELIGIBLE"
                else None
            ),
            reviewed_by_user_id=reviewer_id,
            reviewed_at=reviewed_at,
        )
        db.session.add(asset)
        db.session.flush()
        if status == "REFERENCE_ELIGIBLE":
            document_hashes = {}
            for evidence_type in REFERENCE_EVIDENCE_TYPES:
                document_bytes = self._image_bytes()
                document_hash = hashlib.sha256(
                    document_bytes
                ).hexdigest()
                stored_filename = hashlib.sha256(
                    (source_identifier + evidence_type).encode("utf-8")
                ).hexdigest()[:48] + ".png"
                storage_key = "{}/{}/{}".format(
                    asset.id,
                    evidence_type.lower(),
                    stored_filename,
                )
                document_path = (
                    self.root
                    / "reference-evidence"
                    / storage_key
                )
                document_path.parent.mkdir(parents=True, exist_ok=True)
                document_path.write_bytes(document_bytes)
                db.session.add(DatasetReferenceEvidenceDocument(
                    asset_id=asset.id,
                    evidence_type=evidence_type,
                    original_filename=(
                        evidence_type.lower() + "-evidence.png"
                    ),
                    stored_filename=stored_filename,
                    storage_key=storage_key,
                    detected_content_type="image/png",
                    file_size=len(document_bytes),
                    sha256=document_hash,
                    uploaded_by_user_id=self.reviewer_id,
                    uploaded_at=datetime.now(timezone.utc),
                    is_active=True,
                ))
                document_hashes[evidence_type] = document_hash
            db.session.flush()
            rationales = {
                "LICENCE": (
                    "Compared the licence text with the published source "
                    "licence record."
                ),
                "RIGHTS": (
                    "Reviewed rights evidence and confirmed permission for "
                    "reference-only use."
                ),
                "PROVENANCE": (
                    "Compared source URL, identifier, and path with the "
                    "original source provenance."
                ),
                "BODY_AREA": (
                    "Visually inspected the image and observed the skin area "
                    "directly, not the folder label."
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
                    evidence_snapshot_sha256=(
                        evidence_snapshot_sha256(snapshot)
                    ),
                    rationale=rationales[evidence_type],
                    reviewer_user_id=self.reviewer_id,
                    reviewed_at=reviewed_at,
                ))
            db.session.flush()
            asset.reference_search_status = "REFERENCE_ELIGIBLE"
        db.session.commit()
        return asset

    def test_exact_and_perceptual_matches_are_distinguished(self):
        query = self._image_bytes()
        exact = self._add_record(query, "exact")
        similar = self._add_record(
            self._image_bytes(brightness=0.85),
            "similar",
        )

        results = search_dataset_images(query, "skin")

        self.assertEqual(
            [item["record_id"] for item in results["exact_matches"]],
            [exact.id],
        )
        self.assertEqual(
            [item["record_id"] for item in results["similar_matches"]],
            [similar.id],
        )
        self.assertEqual(
            results["exact_matches"][0]["match_type"],
            "EXACT_MATCH",
        )
        self.assertEqual(
            results["similar_matches"][0]["match_type"],
            "VISUALLY_SIMILAR",
        )
        self.assertGreaterEqual(
            results["similar_matches"][0]["perceptual_similarity"],
            results["similarity_threshold"],
        )
        self.assertNotIn("target_class", results["exact_matches"][0])

    def test_pending_rejected_and_test_only_records_are_excluded(self):
        image_bytes = self._image_bytes()
        eligible = self._add_record(image_bytes, "eligible")
        self._add_record(
            image_bytes,
            "pending",
            review_status="PENDING",
        )
        self._add_record(
            image_bytes,
            "rejected",
            review_status="REJECTED",
        )
        self._add_record(
            image_bytes,
            "test-only",
            review_status="TEST_ONLY",
        )

        results = search_dataset_images(image_bytes, "skin")

        self.assertEqual(
            [item["record_id"] for item in results["exact_matches"]],
            [eligible.id],
        )
        self.assertEqual(
            results["exact_matches"][0]["training_approval_status"],
            "NOT APPROVED",
        )

    def test_references_are_filtered_by_selected_body_area(self):
        image_bytes = self._image_bytes()
        eye_record = self._add_record(
            image_bytes,
            "eyes",
            body_area="eyes",
        )

        results = search_dataset_images(image_bytes, "skin")

        self.assertEqual(results["exact_matches"], [])
        self.assertIsNotNone(db.session.get(DatasetRecord, eye_record.id))

    def test_reference_assets_are_searchable_only_when_eligible(self):
        image_bytes = self._image_bytes()
        eligible = self._add_reference_asset(image_bytes, "eligible-asset")
        self._add_reference_asset(
            self._image_bytes(brightness=0.8),
            "pending-asset",
            status="PENDING_REFERENCE_REVIEW",
        )
        self._add_reference_asset(
            self._image_bytes(brightness=0.7),
            "eyes-asset",
            body_area="eyes",
        )

        results = search_dataset_images(image_bytes, "skin")

        self.assertEqual(
            [item["asset_id"] for item in results["exact_matches"]],
            [eligible.id],
        )
        match = results["exact_matches"][0]
        self.assertEqual(match["reference_kind"], "REFERENCE_ASSET")
        self.assertEqual(match["source_identifier"], "eligible-asset")
        self.assertEqual(match["image_format"], "PNG")
        self.assertEqual(match["verification_status"], "REFERENCE_ELIGIBLE")
        self.assertEqual(
            match["source_label_unverified"],
            "Unverified folder",
        )
        self.assertIsNone(match["training_approval_status"])

    def test_search_rejects_reference_when_reviewed_evidence_changes(self):
        image_bytes = self._image_bytes()
        asset = self._add_reference_asset(image_bytes, "stale-evidence")
        db.session.execute(
            text(
                "UPDATE dataset_reference_asset "
                "SET licence = :licence WHERE id = :asset_id"
            ),
            {
                "licence": "CC BY 4.0, updated after review",
                "asset_id": asset.id,
            },
        )
        db.session.commit()
        db.session.expire_all()

        results = search_dataset_images(image_bytes, "skin")

        self.assertEqual(results["exact_matches"], [])
        self.assertEqual(results["similar_matches"], [])

    def test_unsafe_reference_paths_are_not_searched(self):
        image_bytes = self._image_bytes()
        self._add_record(
            image_bytes,
            "unsafe",
            image_path="../outside.png",
        )

        results = search_dataset_images(image_bytes, "skin")

        self.assertEqual(results["exact_matches"], [])
        self.assertEqual(results["similar_matches"], [])

    def test_invalid_area_and_similarity_threshold_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "Unsupported body area"):
            search_dataset_images(self._image_bytes(), "hair")

        with self.assertRaisesRegex(ValueError, "threshold"):
            search_dataset_images(
                self._image_bytes(),
                "skin",
                similarity_threshold=1.1,
            )


if __name__ == "__main__":
    unittest.main()
