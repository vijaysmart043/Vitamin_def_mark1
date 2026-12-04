import io
import tempfile
import unittest
from pathlib import Path
from jinja2 import FileSystemLoader

from PIL import Image
from werkzeug.security import generate_password_hash

from app import create_app
from app.extensions import db
from app.models import User, UploadRecord, Prediction, EvaluationRun, DatasetRecord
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
            self.assertTrue(
                (Path(self.temp_dir.name) / record.stored_filename).is_file()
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
            data={"upload_id": str(upload_id)},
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
