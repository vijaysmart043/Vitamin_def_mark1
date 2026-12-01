
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parent
BACKUP = ROOT / "backups" / "before_upload_module"

FILES = {
    "app/models.py": r'''
from datetime import datetime, timezone
from app.extensions import db

def utc_now():
    return datetime.now(timezone.utc)

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utc_now)

class DatasetRecord(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    image_id = db.Column(db.String(100), unique=True, nullable=False)
    image_path = db.Column(db.String(500), nullable=False)
    target_class = db.Column(db.String(100), nullable=False)
    source_name = db.Column(db.String(200))
    source_url = db.Column(db.String(500))
    patient_group = db.Column(db.String(150))
    modality = db.Column(db.String(100))
    licence = db.Column(db.String(150))
    review_status = db.Column(db.String(50), default="PENDING")
    training_approved = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utc_now)

class Prediction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    image_path = db.Column(db.String(500))
    predicted_class = db.Column(db.String(100))
    confidence = db.Column(db.Float)
    model_name = db.Column(db.String(100))
    result_status = db.Column(db.String(50), default="EXPERIMENTAL")
    created_at = db.Column(db.DateTime(timezone=True), default=utc_now)

class UploadRecord(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    original_filename = db.Column(db.String(255), nullable=False)
    stored_filename = db.Column(db.String(100), unique=True, nullable=False)
    file_size = db.Column(db.Integer, nullable=False)
    image_format = db.Column(db.String(20), nullable=False)
    review_status = db.Column(db.String(50), default="PENDING_REVIEW")
    created_at = db.Column(db.DateTime(timezone=True), default=utc_now)
'''
,
    "app/__init__.py": r'''
from pathlib import Path

from flask import Flask
from flask_wtf.csrf import CSRFProtect

from config import Config
from app.extensions import db

csrf = CSRFProtect()

def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    upload_folder = Path(app.instance_path) / "uploads"
    upload_folder.mkdir(parents=True, exist_ok=True)
    app.config["UPLOAD_FOLDER"] = str(upload_folder)

    db.init_app(app)
    csrf.init_app(app)

    from app.routes.main import main_bp
    from app.routes.auth import auth_bp
    from app.routes.uploads import uploads_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(uploads_bp)

    from app.auth_helpers import load_logged_in_user, inject_user

    app.before_request(load_logged_in_user)
    app.context_processor(inject_user)

    with app.app_context():
        from app import models
        db.create_all()

    return app
'''
,
    "app/routes/uploads.py": r'''
import uuid
import warnings
from pathlib import Path

from flask import (
    Blueprint, current_app, render_template, request,
    redirect, url_for, flash, g, abort, send_from_directory
)
from PIL import Image, UnidentifiedImageError, ImageFile
from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db
from app.models import UploadRecord
from app.auth_helpers import login_required

uploads_bp = Blueprint("uploads", __name__)

ALLOWED_FORMATS = {
    "JPEG": "jpg",
    "PNG": "png"
}

MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_IMAGE_PIXELS = 20_000_000


@uploads_bp.route("/upload", methods=["GET", "POST"])
@login_required
def upload():
    if request.method == "POST":
        image_file = request.files.get("image")

        if image_file is None or not image_file.filename:
            flash("Please select an image file.", "danger")
            return redirect(url_for("uploads.upload"))

        # Check the actual uploaded size.
        image_file.stream.seek(0, 2)
        file_size = image_file.stream.tell()
        image_file.stream.seek(0)

        if file_size == 0:
            flash("The selected file is empty.", "danger")
            return redirect(url_for("uploads.upload"))

        if file_size > MAX_FILE_BYTES:
            flash("Image must be 10 MB or smaller.", "danger")
            return redirect(url_for("uploads.upload"))

        # Verify the image content, not just its filename or extension.
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)

                image = Image.open(image_file.stream)
                detected_format = image.format
                image.verify()

                image_file.stream.seek(0)
                image = Image.open(image_file.stream)

                width, height = image.size

                if width <= 0 or height <= 0:
                    raise ValueError("Invalid image dimensions.")

                if width * height > MAX_IMAGE_PIXELS:
                    raise ValueError("Image dimensions are too large.")

                image.load()

            if detected_format not in ALLOWED_FORMATS:
                flash("Only genuine JPEG and PNG images are accepted.", "danger")
                return redirect(url_for("uploads.upload"))

        except (
            UnidentifiedImageError,
            OSError,
            ValueError,
            Image.DecompressionBombError,
            Image.DecompressionBombWarning
        ):
            flash("The file is not a valid or supported image.", "danger")
            return redirect(url_for("uploads.upload"))

        extension = ALLOWED_FORMATS[detected_format]
        stored_filename = f"{uuid.uuid4().hex}.{extension}"

        upload_folder = Path(current_app.config["UPLOAD_FOLDER"])
        upload_folder.mkdir(parents=True, exist_ok=True)

        destination = upload_folder / stored_filename

        record = UploadRecord(
            user_id=g.user.id,
            original_filename=Path(image_file.filename).name[:255],
            stored_filename=stored_filename,
            file_size=file_size,
            image_format=detected_format,
            review_status="PENDING_REVIEW"
        )

        try:
            image_file.stream.seek(0)
            image_file.save(destination)

            db.session.add(record)
            db.session.commit()

        except (OSError, SQLAlchemyError):
            db.session.rollback()

            if destination.exists():
                destination.unlink()

            current_app.logger.exception("Image upload failed.")
            flash("The image could not be saved. Please try again.", "danger")
            return redirect(url_for("uploads.upload"))

        flash("Image uploaded successfully. It is pending review.", "success")
        return redirect(url_for("uploads.upload"))

    upload_records = (
        UploadRecord.query
        .filter_by(user_id=g.user.id)
        .order_by(UploadRecord.created_at.desc())
        .all()
    )

    return render_template("upload.html", uploads=upload_records)


@uploads_bp.get("/uploads/<int:upload_id>/image")
@login_required
def uploaded_image(upload_id):
    record = UploadRecord.query.filter_by(
        id=upload_id,
        user_id=g.user.id
    ).first_or_404()

    return send_from_directory(
        current_app.config["UPLOAD_FOLDER"],
        record.stored_filename
    )
'''
,
    "app/templates/upload.html": r'''
{% extends "base.html" %}

{% block title %}Image Upload | VitaScan AI{% endblock %}

{% block content %}
<section class="page-heading">
    <p class="eyebrow">IMAGE MANAGEMENT</p>
    <h1>Upload Medical Images</h1>
    <p class="muted">
        Upload a clinical image for the experimental project.
        Uploaded files remain pending review until separately assessed.
    </p>
</section>

<section class="upload-panel">
    <h2>Select an image</h2>

    <form method="POST" enctype="multipart/form-data">
        <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">

        <label for="image">Choose JPEG or PNG image (maximum 10 MB)</label>
        <input id="image" name="image" type="file"
               accept=".jpg,.jpeg,.png,image/jpeg,image/png" required>

        <button class="primary-button" type="submit">
            Upload Image
        </button>
    </form>

    <p class="muted small-note">
        Uploading does not automatically approve an image for model training
        and does not produce a diagnosis.
    </p>
</section>

<section class="history-section">
    <h2>Your Upload History</h2>

    {% if uploads %}
        <div class="upload-grid">
            {% for item in uploads %}
                <article class="upload-card">
                    <a href="{{ url_for('uploads.uploaded_image', upload_id=item.id) }}"
                       target="_blank" rel="noopener">
                        <img class="upload-preview"
                             src="{{ url_for('uploads.uploaded_image', upload_id=item.id) }}"
                             alt="Uploaded medical image">
                    </a>

                    <h3>{{ item.original_filename }}</h3>
                    <p>{{ item.image_format }} ·
                       {{ "%.2f"|format(item.file_size / 1024) }} KB</p>
                    <span class="status">{{ item.review_status }}</span>
                    <p class="muted small-note">
                        {{ item.created_at.strftime("%d %b %Y, %H:%M") }}
                    </p>
                </article>
            {% endfor %}
        </div>
    {% else %}
        <p class="muted">You have not uploaded any images yet.</p>
    {% endif %}
</section>
{% endblock %}
'''
,
    "app/templates/dashboard.html": r'''
{% extends "base.html" %}

{% block title %}Dashboard | VitaScan AI{% endblock %}

{% block content %}
<section class="page-heading">
    <p class="eyebrow">YOUR WORKSPACE</p>
    <h1>Welcome, {{ current_user.username }}</h1>
    <p>You are successfully logged in.</p>
</section>

<div class="card-grid">
    <article class="feature-card">
        <h2>Image Upload</h2>
        <p>Upload and manage your clinical images.</p>
        <a class="primary-button" href="{{ url_for('uploads.upload') }}">
            Open Uploads
        </a>
    </article>

    <article class="feature-card">
        <h2>Model Evaluation</h2>
        <p>Accuracy, precision, recall, F1 and confusion matrix.</p>
        <span class="status">Coming next</span>
    </article>

    <article class="feature-card">
        <h2>Dataset Management</h2>
        <p>Research records, source details and training approval.</p>
        <span class="status">Coming next</span>
    </article>

    <article class="feature-card">
        <h2>Explainable AI</h2>
        <p>Grad-CAM visualization will be integrated here.</p>
        <span class="status">Coming next</span>
    </article>
</div>

<p class="muted">
    Predictions will remain unavailable until a suitable model has been
    trained and evaluated on an approved dataset.
</p>
{% endblock %}
'''
}


def main():
    for relative_path, content in FILES.items():
        path = ROOT / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)

        if path.exists():
            backup_path = BACKUP / relative_path
            backup_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, backup_path)
            print("BACKUP:", relative_path)

        path.write_text(content.lstrip(), encoding="utf-8")
        print("UPDATED:", relative_path)

    css_path = ROOT / "app" / "static" / "css" / "style.css"
    css_backup = BACKUP / "app" / "static" / "css" / "style.css"
    css_backup.parent.mkdir(parents=True, exist_ok=True)

    if css_path.exists():
        shutil.copy2(css_path, css_backup)

    css_addition = r"""

.upload-panel {
    background: white;
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 25px;
    margin: 20px 0 35px;
}

.upload-panel h2, .history-section h2 {
    color: var(--navy);
}

.upload-panel label {
    display: block;
    margin: 15px 0 10px;
    font-weight: bold;
}

.upload-panel input[type="file"] {
    display: block;
    width: 100%;
    padding: 12px;
    border: 1px solid var(--border);
    border-radius: 8px;
    margin-bottom: 18px;
}

.small-note {
    font-size: 12px;
}

.upload-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
    gap: 18px;
    margin: 20px 0 45px;
}

.upload-card {
    background: white;
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 15px;
    overflow: hidden;
}

.upload-card h3 {
    font-size: 15px;
    overflow-wrap: anywhere;
}

.upload-card p {
    color: var(--muted);
    font-size: 13px;
}

.upload-preview {
    display: block;
    width: 100%;
    height: 170px;
    object-fit: contain;
    background: #f1f5f9;
    border-radius: 8px;
}
"""

    existing_css = css_path.read_text(encoding="utf-8") if css_path.exists() else ""
    if ".upload-panel {" not in existing_css:
        with css_path.open("a", encoding="utf-8") as file:
            file.write(css_addition)
        print("UPDATED: app/static/css/style.css")
    else:
        print("SKIPPED CSS: upload styles already exist")

    print("\nUPLOAD MODULE FILES CREATED.")
    print("Existing database file was not deleted.")
    print("Backups saved in:", BACKUP)


if __name__ == "__main__":
    main()
