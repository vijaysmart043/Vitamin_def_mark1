import hashlib
import io
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from app import create_app
from app.extensions import db
from app.models import (
    DatasetRecord,
    DatasetReferenceAsset,
    DatasetReferenceEvidenceDocument,
    DatasetReferenceEvidenceReview,
    UploadRecord,
    User,
)
from app.services.body_areas import BODY_AREA_LABELS
from app.services import dataset_image_search
from app.services.image_analysis import (
    IMAGE_NOT_SUITABLE,
    INSUFFICIENT_VALIDATED_MODEL,
    MODEL_UNAVAILABLE,
    analyze_upload,
    body_area_model_status,
)
from werkzeug.security import generate_password_hash
from reference_evidence_validation import (
    REFERENCE_EVIDENCE_TYPES,
    canonical_evidence_snapshot,
    evidence_snapshot_sha256,
)


class ImageAnalysisTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.root = Path(self.temporary_directory.name)
        self.upload_directory = self.root / "uploads"
        self.upload_directory.mkdir()
        self.app = create_app({
            "TESTING": True,
            "SECRET_KEY": "image-analysis-test-secret",
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            "WTF_CSRF_ENABLED": False,
            "UPLOAD_FOLDER": str(self.upload_directory),
            "REFERENCE_ASSET_FOLDER": str(self.root / "reference-assets"),
            "REFERENCE_EVIDENCE_FOLDER": str(
                self.root / "reference-evidence"
            ),
        })
        self.app_context = self.app.app_context()
        self.app_context.push()
        self.addCleanup(self.app_context.pop)
        db.create_all()
        self.addCleanup(db.drop_all)
        self.client = self.app.test_client()
        customer = User(
            username="analysis-customer",
            email="analysis@example.test",
            password_hash=generate_password_hash("AnalysisPass123"),
            role="customer",
        )
        other = User(
            username="analysis-other",
            email="other-analysis@example.test",
            password_hash=generate_password_hash("OtherPass123"),
            role="customer",
        )
        db.session.add_all([customer, other])
        db.session.commit()
        self.customer_id = customer.id
        self.other_user_id = other.id

    def _login(self):
        return self.client.post(
            "/login",
            data={
                "email": "analysis@example.test",
                "password": "AnalysisPass123",
            },
        )

    def _png_bytes(self):
        output = io.BytesIO()
        Image.new("RGB", (16, 16), "navy").save(output, format="PNG")
        return output.getvalue()

    def _gradient_png_bytes(self):
        image = Image.new("RGB", (16, 16))
        pixels = image.load()
        for y in range(16):
            for x in range(16):
                level = 255 if x % 2 else 0
                pixels[x, y] = (level, level, level)
        output = io.BytesIO()
        image.save(output, format="PNG")
        return output.getvalue()

    def _create_upload(self, content=None, stored_filename="source.png"):
        if content is None:
            content = self._png_bytes()
        image_path = self.upload_directory / stored_filename
        image_path.write_bytes(content)
        upload = UploadRecord(
            user_id=self.customer_id,
            original_filename=stored_filename,
            stored_filename=stored_filename,
            file_size=len(content),
            image_format="PNG",
            review_status="PENDING_REVIEW",
        )
        db.session.add(upload)
        db.session.commit()
        return upload

    def _create_eligible_reference(self, image_bytes, image_id, image_path):
        relative_path = Path("dataset") / image_path
        full_path = self.root / relative_path
        full_path.parent.mkdir(parents=True, exist_ok=True)
        full_path.write_bytes(image_bytes)
        digest = hashlib.sha256(image_bytes).hexdigest()
        metadata = {
            "sha256": digest,
            "expected_sha256": digest,
            "body_area": "skin",
            "admin_review": {
                "clinical_decision": "ACCEPTED",
                "rights_decision": "ACCEPTED",
                "verified_licence": "CC BY 4.0",
                "rights_evidence_reference": "review-record",
            },
        }
        record = DatasetRecord(
            image_id=image_id,
            image_path=str(relative_path),
            target_class="Vitamin C deficiency",
            source_name="Reviewed source",
            source_url="https://research.example.test/reference",
            modality="skin",
            licence="CC BY 4.0",
            review_status="REVIEW_CHECKS_PASSED",
            training_approved=False,
            research_metadata_json=json.dumps(metadata),
        )
        db.session.add(record)
        db.session.commit()
        return record, full_path

    def _create_eligible_reference_asset(self, image_bytes, image_id):
        relative_path = Path("reference-assets") / (image_id + ".png")
        full_path = self.root / relative_path
        full_path.parent.mkdir(parents=True, exist_ok=True)
        full_path.write_bytes(image_bytes)
        reviewer = User(
            username="reference-asset-admin",
            email="reference-asset-admin@example.test",
            password_hash="test-hash",
            role="admin",
        )
        db.session.add(reviewer)
        db.session.flush()
        asset = DatasetReferenceAsset(
            source_name="Reviewed reference source",
            source_url=(
                "https://www.kaggle.com/datasets/"
                "vitamin-observations/reference-records"
            ),
            source_identifier=image_id,
            original_source_path="source/skin/" + image_id + ".png",
            source_label_unverified="Unverified folder",
            stored_image_path=relative_path.as_posix(),
            filename_extension=".png",
            detected_format="PNG",
            provenance_json=(
                '{"source_record_identifier":"record-001",'
                '"source_record_url":"https://www.kaggle.com/datasets/'
                'vitamin-observations/reference-records",'
                '"source_type":"KAGGLE_EXTRACTED"}'
            ),
            sha256=hashlib.sha256(image_bytes).hexdigest(),
            body_area="skin",
            reference_search_status="PENDING_REFERENCE_REVIEW",
            licence="CC BY 4.0",
            rights_evidence_reference="rights-record-001",
            reviewed_by_user_id=reviewer.id,
            reviewed_at=datetime.now(timezone.utc),
        )
        db.session.add(asset)
        db.session.flush()
        document_hashes = {}
        for evidence_type in REFERENCE_EVIDENCE_TYPES:
            document_hash = hashlib.sha256(image_bytes).hexdigest()
            stored_filename = hashlib.sha256(
                (image_id + evidence_type).encode("utf-8")
            ).hexdigest()[:48] + ".png"
            storage_key = "{}/{}/{}".format(
                asset.id,
                evidence_type.lower(),
                stored_filename,
            )
            document_path = self.root / "reference-evidence" / storage_key
            document_path.parent.mkdir(parents=True, exist_ok=True)
            document_path.write_bytes(image_bytes)
            db.session.add(DatasetReferenceEvidenceDocument(
                asset_id=asset.id,
                evidence_type=evidence_type,
                original_filename=evidence_type.lower() + "-evidence.png",
                stored_filename=stored_filename,
                storage_key=storage_key,
                detected_content_type="image/png",
                file_size=len(image_bytes),
                sha256=document_hash,
                uploaded_by_user_id=reviewer.id,
                uploaded_at=asset.reviewed_at,
                is_active=True,
            ))
            document_hashes[evidence_type] = document_hash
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
                evidence_snapshot_sha256=evidence_snapshot_sha256(snapshot),
                rationale=rationales[evidence_type],
                reviewer_user_id=reviewer.id,
                reviewed_at=asset.reviewed_at,
            ))
        db.session.flush()
        asset.reference_search_status = "REFERENCE_ELIGIBLE"
        db.session.commit()
        return asset, full_path

    def test_all_body_areas_fail_closed_without_validated_models(self):
        upload = self._create_upload()
        with patch(
            "app.services.image_analysis.get_model_status",
            return_value={
                "available": False,
                "supported_modalities": [],
                "message": "No trained model manifest has been installed.",
            },
        ):
            for body_area in BODY_AREA_LABELS:
                with self.subTest(body_area=body_area):
                    result = analyze_upload(upload, body_area)
                    self.assertEqual(
                        result["model_availability_status"],
                        INSUFFICIENT_VALIDATED_MODEL,
                    )
                    self.assertEqual(
                        result["image_validation_status"],
                        "VALID",
                    )
                    self.assertIsNone(result["prediction"])
                    self.assertEqual(result["explainability_status"], "UNAVAILABLE")
                    self.assertIsNone(result["gradcam"])

    def test_declared_area_with_unavailable_runtime_is_not_inferred(self):
        status, _ = body_area_model_status(
            "skin",
            {
                "available": False,
                "supported_modalities": ["skin"],
            },
        )
        self.assertEqual(status, MODEL_UNAVAILABLE)

    def test_corrupt_image_returns_image_not_suitable(self):
        upload = self._create_upload(b"not an image")

        result = analyze_upload(upload, "skin")

        self.assertEqual(
            result["image_validation_status"],
            IMAGE_NOT_SUITABLE,
        )
        self.assertEqual(result["model_availability_status"], INSUFFICIENT_VALIDATED_MODEL)
        self.assertEqual(result["dataset_matches"]["exact_matches"], [])

    def test_path_traversal_upload_path_is_rejected(self):
        upload = self._create_upload(stored_filename="..\\outside.png")

        result = analyze_upload(upload, "skin")

        self.assertEqual(
            result["image_validation_status"],
            IMAGE_NOT_SUITABLE,
        )
        self.assertIn("path is invalid", result["image_validation_message"])

    def test_unknown_body_area_is_rejected(self):
        upload = self._create_upload()
        with self.assertRaisesRegex(ValueError, "Unsupported body area"):
            analyze_upload(upload, "hair")

    def test_analysis_page_selects_each_area_and_shows_safeguard_status(self):
        upload = self._create_upload()
        self._login()

        page = self.client.get("/image-analysis/{}".format(upload.id))

        self.assertEqual(page.status_code, 200)
        for area in BODY_AREA_LABELS:
            self.assertIn('value="{}"'.format(area).encode(), page.data)

        for area in BODY_AREA_LABELS:
            response = self.client.post(
                "/image-analysis/{}".format(upload.id),
                data={"body_area": area},
                follow_redirects=True,
            )
            self.assertEqual(response.status_code, 200)
            self.assertIn(area.title().encode(), response.data)
            self.assertIn(
                INSUFFICIENT_VALIDATED_MODEL.encode(),
                response.data,
            )
            self.assertIn(
                b"Visual similarity does not establish vitamin deficiency",
                response.data,
            )

    def test_report_pdf_is_available_only_to_the_upload_owner(self):
        upload = self._create_upload()
        upload.body_area = "eyes"
        db.session.commit()
        self._login()

        response = self.client.get(
            "/image-analysis/{}/report.pdf".format(upload.id)
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "application/pdf")
        self.assertTrue(response.data.startswith(b"%PDF-"))

        other_upload = UploadRecord(
            user_id=self.other_user_id,
            original_filename="other.png",
            stored_filename="other.png",
            file_size=upload.file_size,
            image_format="PNG",
            review_status="PENDING_REVIEW",
            body_area="eyes",
        )
        (self.upload_directory / "other.png").write_bytes(self._png_bytes())
        db.session.add(other_upload)
        db.session.commit()
        forbidden = self.client.get(
            "/image-analysis/{}/report.pdf".format(other_upload.id)
        )
        self.assertEqual(forbidden.status_code, 404)

    def test_analysis_page_requires_login_and_rejects_other_users_upload(self):
        upload = self._create_upload()

        unauthenticated = self.client.get(
            "/image-analysis/{}".format(upload.id)
        )
        self.assertEqual(unauthenticated.status_code, 302)

        self._login()
        other_upload = UploadRecord(
            user_id=self.other_user_id,
            original_filename="other.png",
            stored_filename="other.png",
            file_size=upload.file_size,
            image_format="PNG",
            review_status="PENDING_REVIEW",
            body_area="skin",
        )
        (self.upload_directory / "other.png").write_bytes(self._png_bytes())
        db.session.add(other_upload)
        db.session.commit()

        response = self.client.get(
            "/image-analysis/{}".format(other_upload.id)
        )
        self.assertEqual(response.status_code, 404)

    def test_reference_image_route_serves_only_an_eligible_match(self):
        image_bytes = self._png_bytes()
        upload = self._create_upload(image_bytes)
        upload.body_area = "skin"
        eligible, expected_path = self._create_eligible_reference(
            image_bytes,
            "eligible-reference",
            "eligible.png",
        )
        unrelated, _ = self._create_eligible_reference(
            self._gradient_png_bytes(),
            "unrelated-reference",
            "unrelated.png",
        )
        self._login()

        with (
            patch.object(dataset_image_search, "PROJECT_ROOT", self.root),
            patch(
                "app.services.image_analysis.get_model_status",
                return_value={
                    "available": False,
                    "supported_modalities": [],
                    "message": "No validated modality.",
                },
            ),
        ):
            analysis = analyze_upload(upload, "skin")
            matched = self.client.get(
                "/image-analysis/{}/reference/{}/image".format(
                    upload.id,
                    eligible.id,
                )
            )
            not_matched = self.client.get(
                "/image-analysis/{}/reference/{}/image".format(
                    upload.id,
                    unrelated.id,
                )
            )

        self.assertEqual(matched.status_code, 200)
        self.assertEqual(matched.mimetype, "image/png")
        matched_data = matched.get_data()
        matched.close()
        self.assertEqual(matched_data, expected_path.read_bytes())
        self.assertNotIn(
            unrelated.id,
            {
                match["record_id"]
                for category in ("exact_matches", "similar_matches")
                for match in analysis["dataset_matches"][category]
            },
            msg=str(analysis["dataset_matches"]),
        )
        not_matched_status = not_matched.status_code
        not_matched.close()
        self.assertEqual(not_matched_status, 404)

    def test_reference_asset_image_route_is_owner_and_integrity_gated(self):
        image_bytes = self._png_bytes()
        upload = self._create_upload(image_bytes)
        upload.body_area = "skin"
        asset, expected_path = self._create_eligible_reference_asset(
            image_bytes,
            "eligible-library-asset",
        )
        self._login()

        with patch.object(dataset_image_search, "PROJECT_ROOT", self.root):
            response = self.client.get(
                "/image-analysis/{}/reference-asset/{}/image".format(
                    upload.id,
                    asset.id,
                )
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "image/png")
        data = response.get_data()
        response.close()
        self.assertEqual(data, expected_path.read_bytes())

        other_upload = UploadRecord(
            user_id=self.other_user_id,
            original_filename="other.png",
            stored_filename="other.png",
            file_size=len(image_bytes),
            image_format="PNG",
            review_status="PENDING_REVIEW",
            body_area="skin",
        )
        (self.upload_directory / "other.png").write_bytes(image_bytes)
        db.session.add(other_upload)
        db.session.commit()
        unauthorized = self.client.get(
            "/image-analysis/{}/reference-asset/{}/image".format(
                other_upload.id,
                asset.id,
            )
        )
        self.assertEqual(unauthorized.status_code, 404)


if __name__ == "__main__":
    unittest.main()
