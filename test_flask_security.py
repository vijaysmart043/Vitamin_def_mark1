import io
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from jinja2 import FileSystemLoader

from PIL import Image
from werkzeug.security import generate_password_hash

from app import create_app
from app.extensions import db
from app.models import (
    User,
    UploadRecord,
    Prediction,
    PredictionArtifact,
    EvaluationRun,
    DatasetRecord,
)
from app.model_service import ModelUnavailableError
from app.routes.dataset import load_metadata, technical_checks


class FlaskSecurityTests(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()

        self.app = create_app({
            "TESTING": True,
            "SECRET_KEY": "isolated-test-secret",
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            "WTF_CSRF_ENABLED": False,
            "UPLOAD_FOLDER": self.temp_dir.name,
            "SESSION_COOKIE_SECURE": False,
        })

        self.client = self.app.test_client()

        with self.app.app_context():
            customer = User(
                username="testcustomer",
                email="customer@example.test",
                password_hash=generate_password_hash("CustomerPass123"),
                role="customer",
            )
            admin = User(
                username="testadmin",
                email="admin@example.test",
                password_hash=generate_password_hash("AdminPass123"),
                role="admin",
            )
            db.session.add_all([customer, admin])
            db.session.commit()

            self.customer_id = customer.id
            self.admin_id = admin.id

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

        self.temp_dir.cleanup()

    def login(self, email, password):
        return self.client.post(
            "/login",
            data={"email": email, "password": password},
            follow_redirects=False,
        )

    def make_png(self):
        buffer = io.BytesIO()
        Image.new("RGB", (10, 10), "blue").save(buffer, format="PNG")
        buffer.seek(0)
        return buffer

    def make_jpeg(self):
        buffer = io.BytesIO()
        Image.new("RGB", (10, 10), "blue").save(buffer, format="JPEG")
        buffer.seek(0)
        return buffer

    def create_upload_record(self, user_id, filename="test.png"):
        image_path = Path(self.temp_dir.name) / filename
        image_path.write_bytes(self.make_png().getvalue())

        record = UploadRecord(
            user_id=user_id,
            original_filename=filename,
            stored_filename=filename,
            file_size=image_path.stat().st_size,
            image_format="PNG",
            review_status="PENDING_REVIEW",
        )
        db.session.add(record)
        db.session.commit()
        return record.id, image_path

    def test_registration_creates_customer(self):
        response = self.client.post(
            "/register",
            data={
                "username": "newcustomer",
                "email": "new@example.test",
                "password": "NewPass123",
                "confirm_password": "NewPass123",
            },
        )
        self.assertEqual(response.status_code, 302)

        with self.app.app_context():
            user = User.query.filter_by(email="new@example.test").first()
            self.assertIsNotNone(user)
            self.assertEqual(user.role, "customer")
            self.assertNotEqual(user.password_hash, "NewPass123")

    def test_customer_can_login(self):
        response = self.login("customer@example.test", "CustomerPass123")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/dashboard", response.headers["Location"])

    def test_invalid_password_is_rejected(self):
        response = self.login("customer@example.test", "WrongPassword123")
        self.assertEqual(response.status_code, 200)

    def test_unauthenticated_user_is_redirected(self):
        response = self.client.get("/dashboard")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers["Location"])

    def test_unauthenticated_prediction_is_redirected(self):
        response = self.client.get("/prediction")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers["Location"])

    def test_customer_cannot_access_admin_dataset(self):
        self.login("customer@example.test", "CustomerPass123")
        response = self.client.get("/admin/dataset")
        self.assertEqual(response.status_code, 403)

    def test_admin_can_access_admin_dataset(self):
        self.login("admin@example.test", "AdminPass123")
        response = self.client.get("/admin/dataset")
        self.assertEqual(response.status_code, 200)

    def test_logout_clears_session(self):
        self.login("customer@example.test", "CustomerPass123")
        response = self.client.post("/logout")
        self.assertEqual(response.status_code, 302)

        protected = self.client.get("/dashboard")
        self.assertEqual(protected.status_code, 302)
        self.assertIn("/login", protected.headers["Location"])

    def test_external_next_redirect_is_rejected(self):
        response = self.client.post(
            "/login?next=https://example.com",
            data={
                "email": "customer@example.test",
                "password": "CustomerPass123",
            },
        )
        self.assertEqual(response.status_code, 302)
        self.assertIn("/dashboard", response.headers["Location"])
        self.assertNotIn("example.com", response.headers["Location"])

    def test_customer_can_upload_valid_png(self):
        self.login("customer@example.test", "CustomerPass123")
        response = self.client.post(
            "/upload",
            data={"image": (self.make_png(), "sample.png")},
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 302)

        with self.app.app_context():
            record = UploadRecord.query.filter_by(
                user_id=self.customer_id
            ).first()
            self.assertIsNotNone(record)
            self.assertEqual(record.image_format, "PNG")
            self.assertEqual(record.user_id, self.customer_id)
            self.assertEqual(record.review_status, "PENDING_REVIEW")
            self.assertTrue(
                (Path(self.temp_dir.name) / record.stored_filename).is_file()
            )

    def test_customer_can_upload_valid_jpeg(self):
        self.login("customer@example.test", "CustomerPass123")
        response = self.client.post(
            "/upload",
            data={"image": (self.make_jpeg(), "sample.jpg")},
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 302)

        with self.app.app_context():
            record = UploadRecord.query.filter_by(
                user_id=self.customer_id
            ).first()
            self.assertIsNotNone(record)
            self.assertEqual(record.image_format, "JPEG")
            self.assertEqual(record.review_status, "PENDING_REVIEW")
            self.assertTrue(
                (Path(self.temp_dir.name) / record.stored_filename).is_file()
            )

    def test_upload_page_has_accessible_file_picker_and_csrf_token(self):
        self.login("customer@example.test", "CustomerPass123")
        self.app.config["WTF_CSRF_ENABLED"] = True

        response = self.client.get("/upload")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b'<form method="POST"', response.data)
        self.assertIn(b'action="/upload"', response.data)
        self.assertIn(b'enctype="multipart/form-data"', response.data)
        self.assertIn(b'name="csrf_token"', response.data)
        self.assertIn(b'<label for="image">Select an image</label>', response.data)
        self.assertIn(b'type="file"', response.data)
        self.assertIn(b'name="image"', response.data)
        self.assertIn(
            b'accept="image/jpeg,image/png,.jpg,.jpeg,.png"',
            response.data,
        )
        for area in ("skin", "eyes", "tongue", "lips", "nails"):
            self.assertIn(f'value="{area}"'.encode(), response.data)
        self.assertIn(b'type="submit"', response.data)
        self.assertIn(b'id="image-selection-status"', response.data)

    def test_customer_upload_associates_selected_body_area(self):
        self.login("customer@example.test", "CustomerPass123")
        response = self.client.post(
            "/upload",
            data={
                "body_area": "tongue",
                "image": (self.make_png(), "tongue.png"),
            },
            content_type="multipart/form-data",
        )

        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            record = UploadRecord.query.filter_by(
                user_id=self.customer_id
            ).one()
            self.assertEqual(record.body_area, "tongue")
            self.assertEqual(record.review_status, "PENDING_REVIEW")

    def test_customer_cannot_upload_with_an_unsupported_body_area(self):
        self.login("customer@example.test", "CustomerPass123")
        response = self.client.post(
            "/upload",
            data={
                "body_area": "hair",
                "image": (self.make_png(), "unsupported.png"),
            },
            content_type="multipart/form-data",
            follow_redirects=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Please select a valid body area.", response.data)
        with self.app.app_context():
            self.assertEqual(
                UploadRecord.query.filter_by(user_id=self.customer_id).count(),
                0,
            )

    def test_unauthenticated_user_cannot_upload(self):
        response = self.client.post(
            "/upload",
            data={"image": (self.make_png(), "sample.png")},
            content_type="multipart/form-data",
        )

        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers["Location"])
        with self.app.app_context():
            self.assertEqual(UploadRecord.query.count(), 0)

    def test_upload_requires_a_file(self):
        self.login("customer@example.test", "CustomerPass123")
        response = self.client.post(
            "/upload",
            data={},
            content_type="multipart/form-data",
            follow_redirects=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Please select an image file.", response.data)
        with self.app.app_context():
            self.assertEqual(
                UploadRecord.query.filter_by(user_id=self.customer_id).count(),
                0,
            )

    def test_upload_rejects_valid_gif_format(self):
        self.login("customer@example.test", "CustomerPass123")
        image_buffer = io.BytesIO()
        Image.new("RGB", (10, 10), "green").save(
            image_buffer,
            format="GIF",
        )
        image_buffer.seek(0)
        response = self.client.post(
            "/upload",
            data={"image": (image_buffer, "not-supported.gif")},
            content_type="multipart/form-data",
            follow_redirects=True,
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn(
            b"Only genuine JPEG and PNG images are accepted.",
            response.data,
        )
        with self.app.app_context():
            self.assertEqual(
                UploadRecord.query.filter_by(user_id=self.customer_id).count(),
                0,
            )

    def test_upload_rejects_file_over_request_size_limit(self):
        self.login("customer@example.test", "CustomerPass123")
        oversized = io.BytesIO(b"x" * (10 * 1024 * 1024 + 1))
        response = self.client.post(
            "/upload",
            data={"image": (oversized, "oversized.png")},
            content_type="multipart/form-data",
        )

        self.assertEqual(response.status_code, 413)
        with self.app.app_context():
            self.assertEqual(
                UploadRecord.query.filter_by(user_id=self.customer_id).count(),
                0,
            )

    def test_invalid_image_upload_is_rejected(self):
        self.login("customer@example.test", "CustomerPass123")
        response = self.client.post(
            "/upload",
            data={"image": (io.BytesIO(b"not an image"), "fake.png")},
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 302)

        with self.app.app_context():
            self.assertEqual(
                UploadRecord.query.filter_by(user_id=self.customer_id).count(),
                0,
            )

    def test_customer_cannot_view_another_users_image(self):
        with self.app.app_context():
            upload_id, image_path = self.create_upload_record(
                self.admin_id, "admin-image.png"
            )

        self.login("customer@example.test", "CustomerPass123")
        response = self.client.get(f"/uploads/{upload_id}/image")
        self.assertEqual(response.status_code, 404)
        self.assertTrue(image_path.is_file())

    def test_customer_cannot_delete_another_users_image(self):
        with self.app.app_context():
            upload_id, image_path = self.create_upload_record(
                self.admin_id, "protected-image.png"
            )

        self.login("customer@example.test", "CustomerPass123")
        response = self.client.post(f"/uploads/{upload_id}/delete")
        self.assertEqual(response.status_code, 404)
        self.assertTrue(image_path.is_file())

        with self.app.app_context():
            self.assertIsNotNone(db.session.get(UploadRecord, upload_id))

    def test_customer_can_view_own_image(self):
        with self.app.app_context():
            upload_id, image_path = self.create_upload_record(
                self.customer_id, "customer-image.png"
            )

        self.login("customer@example.test", "CustomerPass123")
        response = self.client.get(f"/uploads/{upload_id}/image")
        self.assertEqual(response.status_code, 200)
        image_data = response.get_data()
        response.close()
        self.assertEqual(image_data, image_path.read_bytes())

    def test_customer_can_delete_own_image(self):
        with self.app.app_context():
            upload_id, image_path = self.create_upload_record(
                self.customer_id, "delete-image.png"
            )

        self.login("customer@example.test", "CustomerPass123")
        response = self.client.post(f"/uploads/{upload_id}/delete")
        self.assertEqual(response.status_code, 302)
        self.assertFalse(image_path.exists())

        with self.app.app_context():
            self.assertIsNone(db.session.get(UploadRecord, upload_id))

    def test_csrf_rejects_post_without_token(self):
        self.app.config["WTF_CSRF_ENABLED"] = True
        response = self.client.post("/logout")
        self.assertEqual(response.status_code, 400)

    def test_upload_post_requires_csrf_token(self):
        self.login("customer@example.test", "CustomerPass123")
        self.app.config["WTF_CSRF_ENABLED"] = True

        response = self.client.post(
            "/upload",
            data={"image": (self.make_png(), "sample.png")},
            content_type="multipart/form-data",
        )

        self.assertEqual(response.status_code, 400)
        with self.app.app_context():
            self.assertEqual(
                UploadRecord.query.filter_by(user_id=self.customer_id).count(),
                0,
            )

    def test_prediction_post_requires_csrf_token(self):
        self.login("customer@example.test", "CustomerPass123")
        self.app.config["WTF_CSRF_ENABLED"] = True

        response = self.client.post(
            "/prediction",
            data={"upload_id": "1"},
        )

        self.assertEqual(response.status_code, 400)
        with self.app.app_context():
            self.assertEqual(
                Prediction.query.filter_by(user_id=self.customer_id).count(),
                0,
            )

    def test_prediction_page_fails_closed_without_a_model_manifest(self):
        self.login("customer@example.test", "CustomerPass123")

        with patch(
            "app.model_service.MANIFEST_PATH",
            Path(self.temp_dir.name) / "missing-model-manifest.json",
        ):
            response = self.client.get("/prediction")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"INFERENCE UNAVAILABLE", response.data)
        self.assertNotIn(b"EXPERIMENTAL MODEL OUTPUT", response.data)

    def test_prediction_submission_without_a_model_creates_no_result(self):
        with self.app.app_context():
            upload_id, image_path = self.create_upload_record(
                self.customer_id,
                "owned-image.png",
            )

        self.login("customer@example.test", "CustomerPass123")
        with patch(
            "app.model_service.MANIFEST_PATH",
            Path(self.temp_dir.name) / "missing-model-manifest.json",
        ):
            response = self.client.post(
                "/prediction",
                data={
                    "upload_id": str(upload_id),
                    "body_area": "skin",
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Prediction unavailable", response.data)
        self.assertNotIn(b"EXPERIMENTAL MODEL OUTPUT", response.data)
        self.assertNotIn(b"Raw model output score", response.data)
        self.assertTrue(image_path.is_file())
        with self.app.app_context():
            self.assertEqual(
                Prediction.query.filter_by(user_id=self.customer_id).count(),
                0,
            )

    def test_missing_or_invalid_body_area_is_rejected(self):
        with self.app.app_context():
            upload_id, _ = self.create_upload_record(
                self.customer_id,
                "body-area-validation.png",
            )

        self.login("customer@example.test", "CustomerPass123")
        for body_area in ("", "face", "Skin"):
            with self.subTest(body_area=body_area):
                data = {"upload_id": str(upload_id)}
                if body_area:
                    data["body_area"] = body_area
                response = self.client.post("/prediction", data=data)

                self.assertEqual(response.status_code, 400)
                self.assertIn(b"Please select a valid body area", response.data)

        with self.app.app_context():
            self.assertEqual(
                Prediction.query.filter_by(user_id=self.customer_id).count(),
                0,
            )

    def test_unsupported_body_area_never_calls_inference(self):
        with self.app.app_context():
            upload_id, _ = self.create_upload_record(
                self.customer_id,
                "unsupported-area.png",
            )

        self.login("customer@example.test", "CustomerPass123")
        available_status = {
            "available": True,
            "model_name": "Test-only model",
            "model_version": "fixture",
            "architecture": "custom_cnn",
            "preprocessing_version": "fixture",
            "supported_modalities": [],
            "message": "Test-only status",
        }
        with patch(
            "app.routes.predictions.get_model_status",
            return_value=available_status,
        ), patch(
            "app.routes.predictions.predict_image"
        ) as predict_mock:
            response = self.client.post(
                "/prediction",
                data={
                    "upload_id": str(upload_id),
                    "body_area": "skin",
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertIn(
            b"no verified model contract declares support",
            response.data,
        )
        self.assertNotIn(b"EXPERIMENTAL MODEL OUTPUT", response.data)
        predict_mock.assert_not_called()
        with self.app.app_context():
            self.assertEqual(
                Prediction.query.filter_by(user_id=self.customer_id).count(),
                0,
            )

    def test_successful_mocked_inference_records_body_area_and_handles_gradcam_failure(self):
        with self.app.app_context():
            upload_id, _ = self.create_upload_record(
                self.customer_id,
                "mocked-success.png",
            )

        self.login("customer@example.test", "CustomerPass123")
        labels = ["Test-only class {}".format(index) for index in range(14)]
        probabilities = [0.0] * len(labels)
        probabilities[0] = 0.75
        probabilities[1] = 0.25
        mocked_result = {
            "predicted_class": labels[0],
            "confidence": 0.75,
            "model_output_score": 0.75,
            "class_index": 0,
            "model_name": "custom_cnn",
            "model_version": "test-contract-v1",
            "architecture": "custom_cnn",
            "model_sha256": "a" * 64,
            "preprocessing_version": "test-preprocessing-v1",
            "training_seed": 42,
            "class_labels": labels,
            "probabilities": probabilities,
            "result_status": "EXPERIMENTAL",
        }
        mocked_ready_status = {
            "available": True,
            "model_name": "custom_cnn",
            "model_version": "test-contract-v1",
            "architecture": "custom_cnn",
            "preprocessing_version": "test-preprocessing-v1",
            "supported_modalities": ["skin"],
            "message": "Test-only validated model contract",
        }
        with patch(
            "app.routes.predictions.get_model_status",
            return_value=mocked_ready_status,
        ), patch(
            "app.routes.predictions.predict_image",
            return_value=mocked_result,
        ) as predict_mock, patch(
            "app.routes.predictions.generate_gradcam_overlay",
            side_effect=ValueError("test-only Grad-CAM failure"),
        ) as gradcam_mock:
            response = self.client.post(
                "/prediction",
                data={
                    "upload_id": str(upload_id),
                    "body_area": "skin",
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertIn(labels[0].encode(), response.data)
        self.assertIn(b"Raw model output score", response.data)
        self.assertIn(b"Selected body area", response.data)
        self.assertIn(b"Skin", response.data)
        self.assertIn(b"mocked-success.png", response.data)
        self.assertIn(b"Grad-CAM image could not be generated", response.data)
        predict_mock.assert_called_once()
        gradcam_mock.assert_called_once()

        with self.app.app_context():
            prediction = Prediction.query.filter_by(
                user_id=self.customer_id,
            ).one()
            self.assertEqual(prediction.predicted_class, labels[0])
            self.assertEqual(prediction.confidence, 0.75)
            self.assertEqual(prediction.result_status, "EXPERIMENTAL")
            artifact = prediction.research_artifact
            self.assertEqual(artifact.body_area, "skin")
            self.assertEqual(artifact.gradcam_status, "UNAVAILABLE")
            self.assertIsNone(artifact.gradcam_filename)
            self.assertEqual(
                json.loads(artifact.output_scores_json),
                probabilities,
            )

        history = self.client.get("/prediction-history")
        self.assertEqual(history.status_code, 200)
        self.assertIn(b"Skin", history.data)
        self.assertIn(
            f"/uploads/{upload_id}/image".encode(),
            history.data,
        )

    def test_failed_inference_is_not_saved_or_shown_in_history(self):
        with self.app.app_context():
            upload_id, _ = self.create_upload_record(
                self.customer_id,
                "failed-inference.png",
            )

        self.login("customer@example.test", "CustomerPass123")
        available_status = {
            "available": True,
            "model_name": "Test-only readiness fixture",
            "model_version": "fixture",
            "architecture": "custom_cnn",
            "preprocessing_version": "fixture",
            "supported_modalities": ["skin"],
            "message": "Test-only status",
        }
        with patch(
            "app.routes.predictions.get_model_status",
            return_value=available_status,
        ), patch(
            "app.routes.predictions.predict_image",
            side_effect=ModelUnavailableError("Inference unavailable"),
        ) as predict_mock:
            response = self.client.post(
                "/prediction",
                data={
                    "upload_id": str(upload_id),
                    "body_area": "skin",
                },
            )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(predict_mock.called)
        self.assertNotIn(b"EXPERIMENTAL MODEL OUTPUT", response.data)
        self.assertNotIn(b"Raw model output score", response.data)
        with self.app.app_context():
            self.assertEqual(
                Prediction.query.filter_by(user_id=self.customer_id).count(),
                0,
            )

        history = self.client.get("/prediction-history")
        self.assertEqual(history.status_code, 200)
        self.assertIn(b"No prediction records yet", history.data)

    def test_customer_cannot_view_another_users_gradcam(self):
        with self.app.app_context():
            prediction = Prediction(
                user_id=self.admin_id,
                image_path="admin-image.png",
                predicted_class="Research fixture",
                confidence=0.5,
                model_name="Research fixture",
                result_status="EXPERIMENTAL",
            )
            db.session.add(prediction)
            db.session.flush()
            artifact = PredictionArtifact(
                prediction_id=prediction.id,
                user_id=self.admin_id,
                architecture="custom_cnn",
                model_sha256="a" * 64,
                preprocessing_version="test-fixture",
                training_seed=42,
                output_scores_json="[]",
                gradcam_filename="private.png",
                gradcam_status="AVAILABLE",
            )
            db.session.add(artifact)
            db.session.commit()
            artifact_id = artifact.id

            private_folder = Path(self.temp_dir.name) / "prediction_explanations"
            private_folder.mkdir()
            (private_folder / "private.png").write_bytes(b"private test image")

        self.login("customer@example.test", "CustomerPass123")
        response = self.client.get(
            f"/prediction-artifacts/{artifact_id}/gradcam"
        )

        self.assertEqual(response.status_code, 404)

    def test_customer_can_view_own_gradcam(self):
        with self.app.app_context():
            prediction = Prediction(
                user_id=self.customer_id,
                image_path="customer-image.png",
                predicted_class="Research fixture",
                confidence=0.5,
                model_name="Research fixture",
                result_status="EXPERIMENTAL",
            )
            db.session.add(prediction)
            db.session.flush()
            artifact = PredictionArtifact(
                prediction_id=prediction.id,
                user_id=self.customer_id,
                architecture="custom_cnn",
                model_sha256="b" * 64,
                preprocessing_version="test-fixture",
                training_seed=42,
                output_scores_json="[]",
                gradcam_filename="owned.png",
                gradcam_status="AVAILABLE",
            )
            db.session.add(artifact)
            db.session.commit()
            artifact_id = artifact.id

            private_folder = Path(self.temp_dir.name) / "prediction_explanations"
            private_folder.mkdir()
            image_bytes = b"owned test image"
            (private_folder / "owned.png").write_bytes(image_bytes)

        self.login("customer@example.test", "CustomerPass123")
        response = self.client.get(
            f"/prediction-artifacts/{artifact_id}/gradcam"
        )

        self.assertEqual(response.status_code, 200)
        try:
            self.assertEqual(response.get_data(), image_bytes)
        finally:
            response.close()


    def test_prediction_history_is_isolated_by_user(self):
        with self.app.app_context():
            db.session.add_all([
                Prediction(
                    user_id=self.customer_id,
                    predicted_class="CUSTOMER_PRIVATE_RESULT",
                    confidence=0.75,
                    model_name="TestModel",
                    result_status="EXPERIMENTAL",
                ),
                Prediction(
                    user_id=self.admin_id,
                    predicted_class="ADMIN_PRIVATE_RESULT",
                    confidence=0.85,
                    model_name="TestModel",
                    result_status="EXPERIMENTAL",
                ),
            ])
            db.session.commit()

        self.login("customer@example.test", "CustomerPass123")
        response = self.client.get("/prediction-history")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"CUSTOMER_PRIVATE_RESULT", response.data)
        self.assertNotIn(b"ADMIN_PRIVATE_RESULT", response.data)

    def test_customer_cannot_submit_another_users_upload_for_prediction(self):
        with self.app.app_context():
            upload_id, image_path = self.create_upload_record(
                self.admin_id, "admin-private-image.png"
            )

        self.login("customer@example.test", "CustomerPass123")
        response = self.client.post(
            "/prediction",
            data={
                "upload_id": str(upload_id),
                "body_area": "skin",
            },
        )

        self.assertEqual(response.status_code, 200)

        with self.app.app_context():
            self.assertEqual(
                Prediction.query.filter_by(user_id=self.customer_id).count(),
                0,
            )

        self.assertTrue(image_path.is_file())


    def test_invalid_database_evaluation_metrics_display_as_na(self):
        with self.app.app_context():
            record = EvaluationRun(
                model_name="Synthetic Test Model",
                accuracy=1.5,
                precision_macro=-0.2,
                recall_macro=0.5,
                f1_macro=0.9,
                test_samples=210,
                evaluation_status="COMPLETED",
            )
            db.session.add(record)
            db.session.commit()
            record_id = record.id

        self.login("customer@example.test", "CustomerPass123")
        response = self.client.get("/model-evaluation")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Macro Precision", response.data)
        self.assertIn(b"0.5000", response.data)
        self.assertNotIn(b"1.5000", response.data)
        self.assertNotIn(b"-0.2000", response.data)

        with self.app.app_context():
            original = db.session.get(EvaluationRun, record_id)
            self.assertEqual(original.accuracy, 1.5)
            self.assertEqual(original.precision_macro, -0.2)

    def test_synthetic_evaluations_remain_separate_from_real_reports(self):
        self.login("customer@example.test", "CustomerPass123")
        with patch(
            "app.routes.evaluation.load_research_evaluations",
            return_value=[],
        ):
            response = self.client.get("/model-evaluation")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"PHASE 1", response.data)
        self.assertIn(b"PHASE 4", response.data)
        self.assertIn(
            b"No authorized non-synthetic evaluation reports are available",
            response.data,
        )
        self.assertIn(b"SYNTHETIC ONLY", response.data)

    def test_task1_symptom_education_theme_and_pdf_features(self):
        self.login("customer@example.test", "CustomerPass123")

        checklist = self.client.get("/symptom-exploration")
        self.assertEqual(checklist.status_code, 200)
        self.assertIn(b"Energy and General Health", checklist.data)

        match = self.client.post(
            "/symptom-exploration",
            data={"symptoms": ["dry_eyes"]},
        )
        self.assertEqual(match.status_code, 200)
        self.assertIn(b"Vitamin A", match.data)

        education = self.client.get("/vitamin-education")
        self.assertEqual(education.status_code, 200)
        self.assertIn(b"Vitamin A", education.data)

        dashboard = self.client.get("/dashboard")
        self.assertEqual(dashboard.status_code, 200)
        self.assertIn(b'theme-toggle', dashboard.data)

        report = self.client.post(
            "/symptom-exploration/report",
            data={"symptoms": ["dry_eyes"]},
        )
        self.assertEqual(report.status_code, 200)
        self.assertEqual(report.mimetype, "application/pdf")
        self.assertTrue(report.data.startswith(b"%PDF-"))

    def test_body_area_schema_upgrade_preserves_existing_artifacts(self):
        with tempfile.TemporaryDirectory() as directory:
            database_path = Path(directory) / "legacy.sqlite"
            connection = sqlite3.connect(database_path)
            try:
                connection.execute(
                    """
                    CREATE TABLE prediction_artifact (
                        id INTEGER PRIMARY KEY,
                        prediction_id INTEGER NOT NULL UNIQUE,
                        upload_id INTEGER,
                        user_id INTEGER NOT NULL,
                        architecture VARCHAR(50) NOT NULL,
                        model_sha256 VARCHAR(64) NOT NULL,
                        preprocessing_version VARCHAR(100) NOT NULL,
                        training_seed INTEGER NOT NULL,
                        output_scores_json TEXT NOT NULL,
                        gradcam_filename VARCHAR(100),
                        gradcam_status VARCHAR(30) NOT NULL,
                        created_at DATETIME
                    )
                    """
                )
                connection.execute(
                    """
                    INSERT INTO prediction_artifact (
                        id, prediction_id, upload_id, user_id, architecture,
                        model_sha256, preprocessing_version, training_seed,
                        output_scores_json, gradcam_filename, gradcam_status,
                        created_at
                    ) VALUES (
                        41, 12, 7, 3, 'custom_cnn', ?, 'pre-v1', 42,
                        '[0.8,0.2]', NULL, 'UNAVAILABLE',
                        '2025-01-02 03:04:05'
                    )
                    """,
                    ("b" * 64,),
                )
                connection.execute(
                    """
                    CREATE TABLE upload_record (
                        id INTEGER PRIMARY KEY,
                        user_id INTEGER NOT NULL,
                        original_filename VARCHAR(255) NOT NULL,
                        stored_filename VARCHAR(100) NOT NULL UNIQUE,
                        file_size INTEGER NOT NULL,
                        image_format VARCHAR(20) NOT NULL,
                        review_status VARCHAR(50),
                        created_at DATETIME
                    )
                    """
                )
                connection.execute(
                    """
                    INSERT INTO upload_record (
                        id, user_id, original_filename, stored_filename,
                        file_size, image_format, review_status, created_at
                    ) VALUES (
                        51, 3, 'existing.png', 'existing.png',
                        123, 'PNG', 'PENDING_REVIEW',
                        '2025-01-02 03:04:05'
                    )
                    """
                )
                connection.commit()
            finally:
                connection.close()

            legacy_app = create_app({
                "TESTING": True,
                "SECRET_KEY": "legacy-schema-test-secret",
                "SQLALCHEMY_DATABASE_URI": (
                    "sqlite:///" + database_path.as_posix()
                ),
                "WTF_CSRF_ENABLED": False,
                "UPLOAD_FOLDER": str(Path(directory) / "uploads"),
                "SESSION_COOKIE_SECURE": False,
            })
            with legacy_app.app_context():
                artifact = db.session.get(PredictionArtifact, 41)
                self.assertIsNotNone(artifact)
                self.assertEqual(artifact.prediction_id, 12)
                self.assertEqual(artifact.output_scores_json, "[0.8,0.2]")
                self.assertIsNone(artifact.body_area)
                upload = db.session.get(UploadRecord, 51)
                self.assertIsNotNone(upload)
                self.assertEqual(upload.original_filename, "existing.png")
                self.assertIsNone(upload.body_area)
                db.session.remove()
                db.engine.dispose()


    def test_customer_can_access_all_protected_pages(self):
        login_response = self.login(
            "customer@example.test",
            "CustomerPass123",
        )
        self.assertEqual(login_response.status_code, 302)

        for page in [
            "/dashboard",
            "/symptom-exploration",
            "/research-progress",
            "/upload",
            "/prediction",
            "/prediction-history",
            "/model-evaluation",
        ]:
            with self.subTest(page=page):
                response = self.client.get(page)
                self.assertEqual(response.status_code, 200)

if __name__ == "__main__":
    unittest.main(verbosity=2)

class DatasetManagementTests(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.project_dir = Path(self.temp_dir.name)
        (self.project_dir / "app").mkdir()

        self.app = create_app({
            "TESTING": True,
            "SECRET_KEY": "isolated-dataset-test-secret",
            "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
            "WTF_CSRF_ENABLED": False,
            "UPLOAD_FOLDER": str(self.project_dir / "uploads"),
            "SESSION_COOKIE_SECURE": False,
        })
        self.app.root_path = str(self.project_dir / "app")
        self.app.template_folder = str(Path(__file__).resolve().parent / "app" / "templates")
        self.app.jinja_loader = FileSystemLoader(self.app.template_folder)
        self.client = self.app.test_client()

        with self.app.app_context():
            customer = User(
                username="datasetcustomer",
                email="datasetcustomer@example.test",
                password_hash=generate_password_hash("CustomerPass123"),
                role="customer",
            )
            admin = User(
                username="datasetadmin",
                email="datasetadmin@example.test",
                password_hash=generate_password_hash("AdminPass123"),
                role="admin",
            )
            db.session.add_all([customer, admin])
            db.session.commit()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()
        self.temp_dir.cleanup()

    def login_admin(self):
        return self.client.post(
            "/login",
            data={
                "email": "datasetadmin@example.test",
                "password": "AdminPass123",
            },
        )

    def login_customer(self):
        return self.client.post(
            "/login",
            data={
                "email": "datasetcustomer@example.test",
                "password": "CustomerPass123",
            },
        )

    def make_dataset_image(self, relative_path="dataset/test.png"):
        image_path = self.project_dir / relative_path
        image_path.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (10, 10), "blue").save(image_path, format="PNG")
        return relative_path

    def valid_dataset_form(self, **overrides):
        data = {
            "image_id": "TEST-IMAGE-001",
            "image_path": self.make_dataset_image(),
            "target_class": "Vitamin A deficiency",
            "source_name": "Isolated Test Source",
            "source_url": "https://example.test/dataset",
            "patient_group": "TEST-GROUP-001",
            "modality": "Research image",
            "licence": "Test licence",
        }
        data.update(overrides)
        return data

    def test_admin_can_register_dataset_record(self):
        self.login_admin()
        response = self.client.post(
            "/admin/dataset",
            data=self.valid_dataset_form(),
        )

        self.assertEqual(response.status_code, 302)

        with self.app.app_context():
            record = DatasetRecord.query.filter_by(
                image_id="TEST-IMAGE-001"
            ).first()
            self.assertIsNotNone(record)
            self.assertEqual(record.review_status, "PENDING")
            self.assertFalse(record.training_approved)

            metadata = load_metadata(record)

            self.assertTrue(metadata.get("sha256"))
            self.assertEqual(
                metadata.get("sha256"),
                metadata.get("expected_sha256"),
            )

            checks = technical_checks(record, metadata)

            self.assertTrue(checks["file_exists"])
            self.assertTrue(checks["image_valid"])
            self.assertTrue(
                checks["hash_matches"],
                checks["message"],
            )
            self.assertEqual(
                checks["actual_sha256"],
                metadata["expected_sha256"],
            )

    def test_customer_cannot_register_dataset_record(self):
        self.login_customer()
        response = self.client.post(
            "/admin/dataset",
            data=self.valid_dataset_form(),
        )

        self.assertEqual(response.status_code, 403)

        with self.app.app_context():
            self.assertEqual(DatasetRecord.query.count(), 0)

    def test_dataset_registration_rejects_missing_required_field(self):
        self.login_admin()
        data = self.valid_dataset_form()
        data["source_name"] = ""

        response = self.client.post("/admin/dataset", data=data)

        self.assertEqual(response.status_code, 200)

        with self.app.app_context():
            self.assertEqual(DatasetRecord.query.count(), 0)

    def test_dataset_registration_rejects_invalid_target_class(self):
        self.login_admin()
        data = self.valid_dataset_form(
            target_class="Unrecognized deficiency"
        )

        response = self.client.post("/admin/dataset", data=data)

        self.assertEqual(response.status_code, 200)

        with self.app.app_context():
            self.assertEqual(DatasetRecord.query.count(), 0)





    def test_dataset_registration_rejects_malformed_source_url(self):
        self.login_admin()
        data = self.valid_dataset_form(source_url="https://")

        response = self.client.post("/admin/dataset", data=data)

        self.assertEqual(response.status_code, 200)

        with self.app.app_context():
            self.assertEqual(DatasetRecord.query.count(), 0)

    def test_dataset_registration_rejects_oversized_image_id(self):
        self.login_admin()
        data = self.valid_dataset_form(
            image_id="A" * 101
        )

        response = self.client.post("/admin/dataset", data=data)

        self.assertEqual(response.status_code, 200)

        with self.app.app_context():
            self.assertEqual(DatasetRecord.query.count(), 0)

    def test_dataset_registration_rejects_path_traversal(self):
        self.login_admin()
        data = self.valid_dataset_form(
            image_path="../outside.png"
        )

        response = self.client.post("/admin/dataset", data=data)

        self.assertEqual(response.status_code, 200)

        with self.app.app_context():
            self.assertEqual(DatasetRecord.query.count(), 0)

    def test_dataset_registration_rejects_corrupt_image(self):
        self.login_admin()
        data = self.valid_dataset_form()
        corrupt_path = self.project_dir / data["image_path"]
        corrupt_path.write_bytes(b"This is not a valid image file")

        response = self.client.post("/admin/dataset", data=data)

        self.assertEqual(response.status_code, 200)

        with self.app.app_context():
            self.assertEqual(DatasetRecord.query.count(), 0)

    def test_dataset_registration_rejects_duplicate_image_content(self):
        self.login_admin()

        first_data = self.valid_dataset_form(
            image_id="DUPLICATE-IMAGE-001"
        )
        first_response = self.client.post(
            "/admin/dataset",
            data=first_data,
        )
        self.assertEqual(first_response.status_code, 302)

        second_data = self.valid_dataset_form(
            image_id="DUPLICATE-IMAGE-002",
            image_path="dataset/duplicate.png",
        )

        original_path = self.project_dir / first_data["image_path"]
        duplicate_path = self.project_dir / second_data["image_path"]
        duplicate_path.parent.mkdir(parents=True, exist_ok=True)
        duplicate_path.write_bytes(original_path.read_bytes())

        second_response = self.client.post(
            "/admin/dataset",
            data=second_data,
        )

        self.assertEqual(second_response.status_code, 200)

        with self.app.app_context():
            self.assertEqual(DatasetRecord.query.count(), 1)
