import hashlib
import io
import re
import tempfile
import unittest
from datetime import datetime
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
    DatasetReferenceReview,
    User,
)
from app.model_service import get_model_status
from app.services import dataset_image_search
from reference_evidence_validation import canonical_evidence_snapshot


class ReferenceLibraryAdminTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.root = Path(self.temporary_directory.name)
        self.storage_root = self.root / "reference-assets"
        self.storage_root.mkdir()
        self.app = create_app({
            "TESTING": True,
            "SECRET_KEY": "reference-admin-test-secret",
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            "WTF_CSRF_ENABLED": True,
            "UPLOAD_FOLDER": str(self.root / "uploads"),
            "REFERENCE_ASSET_FOLDER": str(self.storage_root),
            "REFERENCE_EVIDENCE_FOLDER": str(
                self.root / "private-reference-evidence"
            ),
        })
        self.app_context = self.app.app_context()
        self.app_context.push()
        self.addCleanup(self.app_context.pop)
        db.create_all()
        self.addCleanup(db.drop_all)
        self.client = self.app.test_client()
        admin = User(
            username="reference-admin",
            email="reference-admin@example.test",
            password_hash="test-hash",
            role="admin",
        )
        customer = User(
            username="reference-customer",
            email="reference-customer@example.test",
            password_hash="test-hash",
            role="customer",
        )
        db.session.add_all([admin, customer])
        db.session.commit()
        self.admin_id = admin.id
        self.customer_id = customer.id
        self.asset = self._create_pending_asset()

    def tearDown(self):
        db.session.remove()
        db.engine.dispose()

    def _png_bytes(self, color="purple"):
        output = io.BytesIO()
        Image.new("RGB", (20, 16), color).save(output, format="PNG")
        return output.getvalue()

    def _create_pending_asset(self):
        image_bytes = self._png_bytes()
        path = self.storage_root / "pending.png"
        path.write_bytes(image_bytes)
        asset = DatasetReferenceAsset(
            source_name="Source awaiting review",
            source_url=(
                "https://www.kaggle.com/datasets/"
                "vitamin-observations/reference-records"
            ),
            source_identifier="source-record-001",
            original_source_path="source/skin/pending.png",
            source_label_unverified="unverified folder",
            stored_image_path="reference-assets/pending.png",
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
        )
        db.session.add(asset)
        db.session.commit()
        return asset

    def _act_as(self, user_id):
        with self.client.session_transaction() as session:
            session["user_id"] = user_id

    def _csrf_token(self):
        page = self.client.get("/admin/reference-assets")
        self.assertEqual(page.status_code, 200)
        match = re.search(
            rb'name="csrf_token" value="([^"]+)"',
            page.data,
        )
        self.assertIsNotNone(match)
        return match.group(1).decode("ascii")

    def _review_data(self, csrf_token, **overrides):
        data = {
            "csrf_token": csrf_token,
            "decision": "REFERENCE_ELIGIBLE",
            "body_area": "skin",
            "licence": "CC BY 4.0",
            "rights_evidence_reference": "reviewed-rights-evidence",
            "reason": (
                "Admin reviewed source metadata and image integrity."
            ),
            "reference_only_confirmation": "yes",
            "licence_evidence_decision": "VERIFIED",
            "licence_evidence_rationale": (
                "Compared the licence text with the published source licence "
                "record."
            ),
            "rights_evidence_decision": "VERIFIED",
            "rights_evidence_rationale": (
                "Reviewed rights evidence and confirmed permission for "
                "reference-only use."
            ),
            "provenance_evidence_decision": "VERIFIED",
            "provenance_evidence_rationale": (
                "Compared source URL, identifier, and path with the original "
                "source provenance."
            ),
            "body_area_evidence_decision": "VERIFIED",
            "body_area_evidence_rationale": (
                "Visually inspected the image and observed the skin area "
                "directly, not the folder label."
            ),
        }
        data.update(overrides)
        return data

    def _upload_evidence_documents(self, csrf_token, color="purple"):
        for evidence_type in (
            "LICENCE",
            "RIGHTS",
            "PROVENANCE",
            "BODY_AREA",
        ):
            response = self.client.post(
                "/admin/reference-assets/{}/evidence/{}".format(
                    self.asset.id,
                    evidence_type,
                ),
                data={
                    "csrf_token": csrf_token,
                    "evidence_document": (
                        io.BytesIO(self._png_bytes(color)),
                        evidence_type.lower() + "-evidence.png",
                    ),
                },
                content_type="multipart/form-data",
                follow_redirects=True,
            )
            self.assertEqual(response.status_code, 200)

    def _unreviewed_evidence(self):
        return {
            "licence_evidence_decision": "UNREVIEWED",
            "licence_evidence_rationale": "",
            "rights_evidence_decision": "UNREVIEWED",
            "rights_evidence_rationale": "",
            "provenance_evidence_decision": "UNREVIEWED",
            "provenance_evidence_rationale": "",
            "body_area_evidence_decision": "UNREVIEWED",
            "body_area_evidence_rationale": "",
        }

    def test_reference_admin_routes_require_admin_role(self):
        self.assertEqual(
            self.client.get("/admin/reference-assets").status_code,
            302,
        )
        self._act_as(self.customer_id)
        self.assertEqual(
            self.client.get("/admin/reference-assets").status_code,
            403,
        )
        self.assertEqual(
            self.client.get(
                "/admin/reference-assets/{}/image".format(self.asset.id)
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(
                "/admin/reference-assets/{}/evidence/1".format(self.asset.id)
            ).status_code,
            403,
        )
        csrf_enabled = self.app.config["WTF_CSRF_ENABLED"]
        self.app.config["WTF_CSRF_ENABLED"] = False
        try:
            response = self.client.post(
                "/admin/reference-assets/{}/review".format(self.asset.id),
                data={"decision": "REFERENCE_ELIGIBLE"},
            )
        finally:
            self.app.config["WTF_CSRF_ENABLED"] = csrf_enabled
        self.assertEqual(response.status_code, 403)

    def test_evidence_upload_requires_admin_and_csrf(self):
        csrf_enabled = self.app.config["WTF_CSRF_ENABLED"]
        self.app.config["WTF_CSRF_ENABLED"] = False
        try:
            response = self.client.post(
                "/admin/reference-assets/{}/evidence/LICENCE".format(
                    self.asset.id
                ),
                data={},
            )
            self.assertEqual(response.status_code, 302)

            self._act_as(self.customer_id)
            response = self.client.post(
                "/admin/reference-assets/{}/evidence/LICENCE".format(
                    self.asset.id
                ),
                data={},
            )
        finally:
            self.app.config["WTF_CSRF_ENABLED"] = csrf_enabled
        self.assertEqual(response.status_code, 403)

        self._act_as(self.admin_id)
        response = self.client.post(
            "/admin/reference-assets/{}/evidence/LICENCE".format(
                self.asset.id
            ),
            data={},
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(DatasetReferenceEvidenceDocument.query.count(), 0)

    def test_invalid_evidence_content_is_rejected(self):
        self._act_as(self.admin_id)
        csrf_token = self._csrf_token()

        for filename, content in (
            ("not-an-image.png", b"not a PNG"),
            ("misnamed.pdf", self._png_bytes()),
        ):
            with self.subTest(filename=filename):
                response = self.client.post(
                    "/admin/reference-assets/{}/evidence/LICENCE".format(
                        self.asset.id
                    ),
                    data={
                        "csrf_token": csrf_token,
                        "evidence_document": (
                            io.BytesIO(content),
                            filename,
                        ),
                    },
                    content_type="multipart/form-data",
                    follow_redirects=True,
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(
                    DatasetReferenceEvidenceDocument.query.count(),
                    0,
                )

    def test_oversized_evidence_document_is_rejected(self):
        self._act_as(self.admin_id)
        csrf_token = self._csrf_token()
        response = self.client.post(
            "/admin/reference-assets/{}/evidence/LICENCE".format(
                self.asset.id
            ),
            data={
                "csrf_token": csrf_token,
                "evidence_document": (
                    io.BytesIO(b"x" * (5 * 1024 * 1024 + 1)),
                    "oversized.png",
                ),
            },
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(DatasetReferenceEvidenceDocument.query.count(), 0)

    def test_attached_documents_remain_pending_until_review(self):
        self._act_as(self.admin_id)
        self._upload_evidence_documents(self._csrf_token())
        self.assertEqual(
            db.session.get(
                DatasetReferenceAsset,
                self.asset.id,
            ).reference_search_status,
            "PENDING_REFERENCE_REVIEW",
        )
        self.assertEqual(
            DatasetReferenceEvidenceDocument.query.filter_by(
                asset_id=self.asset.id,
                is_active=True,
            ).count(),
            4,
        )

    def test_evidence_hash_mismatch_blocks_admin_download(self):
        self._act_as(self.admin_id)
        self.client.post(
            "/admin/reference-assets/{}/evidence/LICENCE".format(
                self.asset.id
            ),
            data={
                "csrf_token": self._csrf_token(),
                "evidence_document": (
                    io.BytesIO(self._png_bytes()),
                    "licence.png",
                ),
            },
            content_type="multipart/form-data",
        )
        document = DatasetReferenceEvidenceDocument.query.one()
        document_path = (
            self.root
            / "private-reference-evidence"
            / document.storage_key
        )
        response = self.client.get(
            "/admin/reference-assets/{}/evidence/{}?preview=1".format(
                self.asset.id,
                document.id,
            )
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("inline", response.headers["Content-Disposition"])
        self.assertEqual(
            response.headers["X-Content-Type-Options"],
            "nosniff",
        )
        response.close()
        document_path.write_bytes(b"tampered evidence")

        response = self.client.get(
            "/admin/reference-assets/{}/evidence/{}".format(
                self.asset.id,
                document.id,
            )
        )
        self.assertEqual(response.status_code, 404)

    def test_review_post_requires_csrf(self):
        self._act_as(self.admin_id)
        response = self.client.post(
            "/admin/reference-assets/{}/review".format(self.asset.id),
            data=self._review_data(""),
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            db.session.get(
                DatasetReferenceAsset,
                self.asset.id,
            ).reference_search_status,
            "PENDING_REFERENCE_REVIEW",
        )

    def test_admin_can_make_integrity_checked_reference_only_review(self):
        self._act_as(self.admin_id)
        csrf_token = self._csrf_token()
        training_record = DatasetRecord(
            image_id="independent-training-record",
            image_path="dataset/references/independent.jpg",
            target_class="Existing research label",
            training_approved=False,
        )
        db.session.add(training_record)
        db.session.commit()
        model_status_before = get_model_status()
        self._upload_evidence_documents(self._csrf_token())

        with patch.object(dataset_image_search, "PROJECT_ROOT", self.root):
            response = self.client.post(
                "/admin/reference-assets/{}/review".format(self.asset.id),
                data=self._review_data(csrf_token),
                follow_redirects=True,
            )

        self.assertEqual(response.status_code, 200)
        asset = db.session.get(DatasetReferenceAsset, self.asset.id)
        self.assertEqual(
            asset.reference_search_status,
            "REFERENCE_ELIGIBLE",
        )
        self.assertEqual(asset.reviewed_by_user_id, self.admin_id)
        self.assertIsInstance(asset.reviewed_at, datetime)
        history = DatasetReferenceReview.query.one()
        self.assertEqual(history.previous_status, "PENDING_REFERENCE_REVIEW")
        self.assertEqual(history.new_status, "REFERENCE_ELIGIBLE")
        self.assertEqual(history.reviewer_user_id, self.admin_id)
        self.assertTrue(history.reason)
        evidence_reviews = DatasetReferenceEvidenceReview.query.order_by(
            DatasetReferenceEvidenceReview.evidence_type,
        ).all()
        self.assertEqual(len(evidence_reviews), 4)
        for evidence_review in evidence_reviews:
            self.assertEqual(evidence_review.decision, "VERIFIED")
            self.assertEqual(evidence_review.reviewer_user_id, self.admin_id)
            self.assertIsInstance(evidence_review.reviewed_at, datetime)
            self.assertTrue(evidence_review.rationale)
            self.assertEqual(len(evidence_review.evidence_snapshot_sha256), 64)
        self.assertFalse(
            hasattr(asset, "training_approved"),
        )
        self.assertFalse(
            hasattr(asset, "target_class"),
        )
        self.assertFalse(training_record.training_approved)
        self.assertEqual(get_model_status(), model_status_before)
        self.assertIn(b"Training approval and clinical validity", response.data)

    def test_replacing_evidence_demotes_eligible_asset_and_removes_old_file(self):
        self._act_as(self.admin_id)
        csrf_token = self._csrf_token()
        self._upload_evidence_documents(csrf_token)
        with patch.object(dataset_image_search, "PROJECT_ROOT", self.root):
            response = self.client.post(
                "/admin/reference-assets/{}/review".format(self.asset.id),
                data=self._review_data(csrf_token),
                follow_redirects=True,
            )
        self.assertEqual(response.status_code, 200)

        previous = DatasetReferenceEvidenceDocument.query.filter_by(
            asset_id=self.asset.id,
            evidence_type="LICENCE",
            is_active=True,
        ).one()
        previous_hash = previous.sha256
        previous_path = (
            self.root
            / "private-reference-evidence"
            / previous.storage_key
        )
        response = self.client.post(
            "/admin/reference-assets/{}/evidence/LICENCE".format(
                self.asset.id
            ),
            data={
                "csrf_token": csrf_token,
                "evidence_document": (
                    io.BytesIO(self._png_bytes("orange")),
                    "replacement.png",
                ),
            },
            content_type="multipart/form-data",
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        asset = db.session.get(DatasetReferenceAsset, self.asset.id)
        self.assertEqual(
            asset.reference_search_status,
            "PENDING_REFERENCE_REVIEW",
        )
        self.assertIsNone(asset.reviewed_by_user_id)
        self.assertFalse(previous.is_active)
        self.assertFalse(previous_path.exists())
        replacement = DatasetReferenceEvidenceDocument.query.filter_by(
            asset_id=self.asset.id,
            evidence_type="LICENCE",
            is_active=True,
        ).one()
        self.assertNotEqual(replacement.sha256, previous_hash)
        previous_review = DatasetReferenceEvidenceReview.query.filter_by(
            asset_id=self.asset.id,
            evidence_type="LICENCE",
        ).one()
        self.assertNotEqual(
            previous_review.evidence_snapshot_json,
            canonical_evidence_snapshot(
                asset,
                "LICENCE",
                [replacement.sha256],
            ),
        )

    def test_deleting_evidence_demotes_eligible_asset_and_removes_file(self):
        self._act_as(self.admin_id)
        csrf_token = self._csrf_token()
        self._upload_evidence_documents(csrf_token)
        with patch.object(dataset_image_search, "PROJECT_ROOT", self.root):
            response = self.client.post(
                "/admin/reference-assets/{}/review".format(self.asset.id),
                data=self._review_data(csrf_token),
                follow_redirects=True,
            )
        self.assertEqual(response.status_code, 200)

        document = DatasetReferenceEvidenceDocument.query.filter_by(
            asset_id=self.asset.id,
            evidence_type="RIGHTS",
            is_active=True,
        ).one()
        document_path = (
            self.root
            / "private-reference-evidence"
            / document.storage_key
        )
        response = self.client.post(
            "/admin/reference-assets/{}/evidence/{}/delete".format(
                self.asset.id,
                document.id,
            ),
            data={"csrf_token": csrf_token},
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        asset = db.session.get(DatasetReferenceAsset, self.asset.id)
        self.assertEqual(
            asset.reference_search_status,
            "PENDING_REFERENCE_REVIEW",
        )
        self.assertFalse(document.is_active)
        self.assertFalse(document_path.exists())

    def test_eligibility_requires_four_explicit_verified_decisions(self):
        self._act_as(self.admin_id)
        csrf_token = self._csrf_token()

        for evidence_field in (
            "licence_evidence_decision",
            "rights_evidence_decision",
            "provenance_evidence_decision",
            "body_area_evidence_decision",
        ):
            with self.subTest(evidence_field=evidence_field):
                response = self.client.post(
                    "/admin/reference-assets/{}/review".format(self.asset.id),
                    data=self._review_data(
                        csrf_token,
                        **{evidence_field: "UNREVIEWED"},
                    ),
                    follow_redirects=True,
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(
                    db.session.get(
                        DatasetReferenceAsset,
                        self.asset.id,
                    ).reference_search_status,
                    "PENDING_REFERENCE_REVIEW",
                )
                self.assertEqual(
                    DatasetReferenceEvidenceReview.query.count(),
                    0,
                )

    def test_placeholder_evidence_and_fixture_rationales_cannot_be_verified(self):
        self._act_as(self.admin_id)
        csrf_token = self._csrf_token()
        self._upload_evidence_documents(csrf_token)

        for overrides in (
            {"licence": "PLACEHOLDER licence"},
            {"rights_evidence_reference": "fixture-only evidence"},
            {"rights_evidence_reference": "unverified rights statement"},
            {
                "body_area_evidence_rationale": (
                    "This fixture body area was not inspected from the image."
                ),
            },
        ):
            with self.subTest(overrides=overrides):
                response = self.client.post(
                    "/admin/reference-assets/{}/review".format(self.asset.id),
                    data=self._review_data(csrf_token, **overrides),
                    follow_redirects=True,
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(
                    db.session.get(
                        DatasetReferenceAsset,
                        self.asset.id,
                    ).reference_search_status,
                    "PENDING_REFERENCE_REVIEW",
                )
                self.assertEqual(
                    DatasetReferenceEvidenceReview.query.count(),
                    0,
                )

    def test_rejected_evidence_decision_cannot_make_asset_eligible(self):
        self._act_as(self.admin_id)
        csrf_token = self._csrf_token()
        response = self.client.post(
            "/admin/reference-assets/{}/review".format(self.asset.id),
            data=self._review_data(
                csrf_token,
                rights_evidence_decision="REJECTED",
                rights_evidence_rationale=(
                    "Rights evidence does not authorize reference use."
                ),
            ),
            follow_redirects=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            db.session.get(
                DatasetReferenceAsset,
                self.asset.id,
            ).reference_search_status,
            "PENDING_REFERENCE_REVIEW",
        )
        self.assertEqual(DatasetReferenceEvidenceReview.query.count(), 0)

    def test_admin_can_record_rejected_excluded_and_pending_states(self):
        self._act_as(self.admin_id)
        csrf_token = self._csrf_token()

        for decision in ("REFERENCE_REJECTED", "REFERENCE_EXCLUDED"):
            response = self.client.post(
                "/admin/reference-assets/{}/review".format(self.asset.id),
                data=self._review_data(
                    csrf_token,
                    decision=decision,
                    reference_only_confirmation="",
                    **self._unreviewed_evidence()
                ),
                follow_redirects=True,
            )
            self.assertEqual(response.status_code, 200)
            self.assertEqual(
                db.session.get(
                    DatasetReferenceAsset,
                    self.asset.id,
                ).reference_search_status,
                decision,
            )

        response = self.client.post(
            "/admin/reference-assets/{}/review".format(self.asset.id),
            data=self._review_data(
                csrf_token,
                decision="PENDING_REFERENCE_REVIEW",
                reference_only_confirmation="",
                **self._unreviewed_evidence()
            ),
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        asset = db.session.get(DatasetReferenceAsset, self.asset.id)
        self.assertEqual(
            asset.reference_search_status,
            "PENDING_REFERENCE_REVIEW",
        )
        self.assertIsNone(asset.reviewed_by_user_id)
        self.assertEqual(DatasetReferenceReview.query.count(), 3)

    def test_missing_rights_evidence_and_corrupt_file_cannot_be_eligible(self):
        self._act_as(self.admin_id)
        csrf_token = self._csrf_token()
        self._upload_evidence_documents(csrf_token)
        response = self.client.post(
            "/admin/reference-assets/{}/review".format(self.asset.id),
            data=self._review_data(
                csrf_token,
                rights_evidence_reference="",
            ),
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            db.session.get(
                DatasetReferenceAsset,
                self.asset.id,
            ).reference_search_status,
            "PENDING_REFERENCE_REVIEW",
        )

        (self.storage_root / "pending.png").write_bytes(b"corrupt")
        with patch.object(dataset_image_search, "PROJECT_ROOT", self.root):
            response = self.client.post(
                "/admin/reference-assets/{}/review".format(self.asset.id),
                data=self._review_data(csrf_token),
                follow_redirects=True,
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            db.session.get(
                DatasetReferenceAsset,
                self.asset.id,
            ).reference_search_status,
            "PENDING_REFERENCE_REVIEW",
        )
        self.assertEqual(DatasetReferenceReview.query.count(), 0)


if __name__ == "__main__":
    unittest.main()
