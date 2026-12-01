
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parent
BACKUP = ROOT / "backups" / "before_upload_deletion"

files = {
    "app/routes/uploads.py": r'''
import uuid
import warnings
from pathlib import Path

from flask import (
    Blueprint, current_app, render_template, request,
    redirect, url_for, flash, g, send_from_directory
)
from PIL import Image, UnidentifiedImageError

from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db
from app.models import UploadRecord
from app.auth_helpers import login_required

uploads_bp = Blueprint("uploads", __name__)

ALLOWED_FORMATS = {"JPEG": "jpg", "PNG": "png"}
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

        image_file.stream.seek(0, 2)
        file_size = image_file.stream.tell()
        image_file.stream.seek(0)

        if file_size == 0:
            flash("The selected file is empty.", "danger")
            return redirect(url_for("uploads.upload"))

        if file_size > MAX_FILE_BYTES:
            flash("Image must be 10 MB or smaller.", "danger")
            return redirect(url_for("uploads.upload"))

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


@uploads_bp.post("/uploads/<int:upload_id>/delete")
@login_required
def delete_upload(upload_id):
    record = UploadRecord.query.filter_by(
        id=upload_id,
        user_id=g.user.id
    ).first_or_404()

    upload_folder = Path(current_app.config["UPLOAD_FOLDER"]).resolve()

    # Use only the stored basename, never a user-supplied path.
    stored_filename = Path(record.stored_filename).name
    image_path = (upload_folder / stored_filename).resolve()

    if image_path.parent != upload_folder:
        current_app.logger.error("Unsafe upload path detected for record %s", upload_id)
        flash("The upload could not be deleted.", "danger")
        return redirect(url_for("uploads.upload"))

    # Temporarily move the file so it can be restored if the DB commit fails.
    quarantine_path = upload_folder / f".deleting-{uuid.uuid4().hex}"

    file_was_moved = False

    try:
        if image_path.exists():
            image_path.replace(quarantine_path)
            file_was_moved = True

        db.session.delete(record)
        db.session.commit()

    except (OSError, SQLAlchemyError):
        db.session.rollback()

        if file_was_moved and quarantine_path.exists():
            try:
                quarantine_path.replace(image_path)
            except OSError:
                current_app.logger.exception(
                    "Could not restore image after deletion failure: %s",
                    upload_id
                )

        current_app.logger.exception("Upload deletion failed: %s", upload_id)
        flash("The upload could not be deleted. Please try again.", "danger")
        return redirect(url_for("uploads.upload"))

    # Database deletion succeeded. Now permanently remove the quarantined file.
    if file_was_moved:
        try:
            quarantine_path.unlink()
        except OSError:
            current_app.logger.exception(
                "Could not remove quarantined image: %s",
                upload_id
            )
            flash(
                "Upload record deleted, but its stored file needs cleanup.",
                "warning"
            )
            return redirect(url_for("uploads.upload"))

    flash("Uploaded image deleted successfully.", "success")
    return redirect(url_for("uploads.upload"))
''',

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

                    <p>
                        {{ item.image_format }} ·
                        {{ "%.2f"|format(item.file_size / 1024) }} KB
                    </p>

                    <span class="status">{{ item.review_status }}</span>

                    <p class="muted small-note">
                        {{ item.created_at.strftime("%d %b %Y, %H:%M") }}
                    </p>

                    <form method="POST"
                          action="{{ url_for('uploads.delete_upload', upload_id=item.id) }}"
                          onsubmit="return confirm('Permanently delete this uploaded image?');">

                        <input type="hidden" name="csrf_token"
                               value="{{ csrf_token() }}">

                        <button class="delete-button" type="submit">
                            Delete Image
                        </button>
                    </form>
                </article>
            {% endfor %}
        </div>
    {% else %}
        <p class="muted">You have not uploaded any images yet.</p>
    {% endif %}
</section>
{% endblock %}
'''
}


def main():
    for relative_path, content in files.items():
        path = ROOT / relative_path

        if not path.exists():
            raise FileNotFoundError(f"Required existing file not found: {path}")

        backup_path = BACKUP / relative_path
        backup_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, backup_path)

        path.write_text(content.lstrip(), encoding="utf-8")
        print("BACKUP:", relative_path)
        print("UPDATED:", relative_path)

    css_path = ROOT / "app" / "static" / "css" / "style.css"
    css_text = css_path.read_text(encoding="utf-8")

    css_marker = "/* UPLOAD DELETION STYLES */"

    if css_marker not in css_text:
        backup_path = BACKUP / "app" / "static" / "css" / "style.css"
        backup_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(css_path, backup_path)

        css_text += r"""

/* UPLOAD DELETION STYLES */
.delete-button {
    width: 100%;
    margin-top: 14px;
    padding: 11px 15px;
    border: 1px solid #dc2626;
    border-radius: 8px;
    background: white;
    color: #b91c1c;
    font-weight: bold;
    cursor: pointer;
}

.delete-button:hover {
    background: #fee2e2;
}

.delete-button:focus-visible {
    outline: 3px solid #fca5a5;
    outline-offset: 2px;
}
"""
        css_path.write_text(css_text, encoding="utf-8")
        print("UPDATED: app/static/css/style.css")
    else:
        print("SKIPPED: deletion CSS already exists")

    print("\nUpload deletion implementation installed.")
    print("Backups:", BACKUP)


if __name__ == "__main__":
    main()
