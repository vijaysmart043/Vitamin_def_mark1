import uuid
import warnings
from pathlib import Path

from flask import (
    Blueprint,
    current_app,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    g,
    send_from_directory,
)
from PIL import Image, UnidentifiedImageError
from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db
from app.models import UploadRecord
from app.auth_helpers import login_required
from app.services.body_areas import BODY_AREA_LABELS

uploads_bp = Blueprint("uploads", __name__)

ALLOWED_FORMATS = {"JPEG": "jpg", "PNG": "png"}
MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_IMAGE_PIXELS = 20_000_000


def _upload_redirect(destination="upload", upload_id=None):
    """Redirect only to one of the application's known upload destinations."""
    if destination == "prediction":
        if upload_id is not None:
            return redirect(
                url_for("predictions.prediction", upload_id=upload_id)
            )
        return redirect(url_for("predictions.prediction"))
    if destination == "analysis" and upload_id is not None:
        return redirect(
            url_for(
                "image_analysis.analysis_page",
                upload_id=upload_id,
            )
        )

    return redirect(url_for("uploads.upload"))


@uploads_bp.route("/upload", methods=["GET", "POST"])
@login_required
def upload():
    if request.method == "POST":
        # Accept only this fixed destination flag; never accept an arbitrary URL.
        destination = request.form.get("return_to", "")
        if destination not in {"prediction", "analysis"}:
            destination = "upload"
        body_area = request.form.get("body_area", "").strip()

        if body_area and body_area not in BODY_AREA_LABELS:
            flash("Please select a valid body area.", "danger")
            return _upload_redirect(destination)

        image_file = request.files.get("image")

        if image_file is None or not image_file.filename:
            flash("Please select an image file.", "danger")
            return _upload_redirect(destination)

        image_file.stream.seek(0, 2)
        file_size = image_file.stream.tell()
        image_file.stream.seek(0)

        if file_size == 0:
            flash("The selected file is empty.", "danger")
            return _upload_redirect(destination)

        if file_size > MAX_FILE_BYTES:
            flash("Image must be 10 MB or smaller.", "danger")
            return _upload_redirect(destination)

        try:
            with warnings.catch_warnings():
                warnings.simplefilter(
                    "error",
                    Image.DecompressionBombWarning
                )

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
                flash(
                    "Only genuine JPEG and PNG images are accepted.",
                    "danger"
                )
                return _upload_redirect(destination)

        except (
            UnidentifiedImageError,
            OSError,
            ValueError,
            Image.DecompressionBombError,
            Image.DecompressionBombWarning,
        ):
            flash(
                "The file is not a valid or supported image.",
                "danger"
            )
            return _upload_redirect(destination)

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
            review_status="PENDING_REVIEW",
            body_area=body_area or None,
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
            flash(
                "The image could not be saved. Please try again.",
                "danger"
            )
            return _upload_redirect(destination)

        flash(
            "Image uploaded successfully. It is pending review.",
            "success"
        )

        return _upload_redirect(destination, upload_id=record.id)

    upload_records = (
        UploadRecord.query
        .filter_by(user_id=g.user.id)
        .order_by(UploadRecord.created_at.desc())
        .all()
    )

    return render_template(
        "upload.html",
        uploads=upload_records,
        body_area_labels=BODY_AREA_LABELS,
    )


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

    upload_folder = Path(
        current_app.config["UPLOAD_FOLDER"]
    ).resolve()

    # Use only the stored basename, never a user-supplied path.
    stored_filename = Path(record.stored_filename).name
    image_path = (upload_folder / stored_filename).resolve()

    if image_path.parent != upload_folder:
        current_app.logger.error(
            "Unsafe upload path detected for record %s",
            upload_id
        )
        flash("The upload could not be deleted.", "danger")
        return redirect(url_for("uploads.upload"))

    # Temporarily move the file so it can be restored if the DB commit fails.
    quarantine_path = (
        upload_folder / f".deleting-{uuid.uuid4().hex}"
    )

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

        current_app.logger.exception(
            "Upload deletion failed: %s",
            upload_id
        )
        flash(
            "The upload could not be deleted. Please try again.",
            "danger"
        )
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