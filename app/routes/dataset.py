
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image

from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    current_app,
    abort,
    g,
    send_file,
)

from app.auth_helpers import admin_required
from app.extensions import db
from app.models import DatasetRecord


dataset_bp = Blueprint("dataset", __name__)

TARGET_CLASSES = [
    "Vitamin A deficiency",
    "Vitamin B complex deficiency",
    "Vitamin B12 deficiency",
    "Vitamin B2 deficiency",
    "Vitamin B3 deficiency",
    "Vitamin B9 deficiency",
    "Vitamin C deficiency",
    "Vitamin D deficiency",
    "Vitamin E deficiency",
    "Vitamin K deficiency",
    "Zinc deficiency",
    "Iron deficiency",
    "Biotin deficiency",
    "Protein deficiency",
]

REVIEW_CHOICES = {"PENDING", "ACCEPTED", "REJECTED"}


def utc_timestamp():
    return datetime.now(timezone.utc).isoformat()


def load_metadata(record):
    try:
        data = json.loads(record.research_metadata_json or "{}")
        return data if isinstance(data, dict) else {}
    except (json.JSONDecodeError, TypeError):
        return {}


def save_metadata(record, metadata):
    record.research_metadata_json = json.dumps(
        metadata,
        ensure_ascii=False,
    )


def technical_checks(record, metadata):
    project_root = Path(current_app.root_path).parent.resolve()
    relative_path = str(record.image_path or "").strip()

    result = {
        "file_exists": False,
        "image_valid": False,
        "hash_matches": False,
        "actual_sha256": "",
        "expected_sha256": str(
            metadata.get("expected_sha256")
            or metadata.get("sha256", "")
        ).strip(),
        "message": "",
    }

    if not relative_path:
        result["message"] = "Image path is missing."
        return result

    resolved_path = (project_root / relative_path).resolve()

    if not resolved_path.is_relative_to(project_root):
        result["message"] = "Image path is outside the project."
        return result

    if not resolved_path.is_file():
        result["message"] = "Image file does not exist."
        return result

    result["file_exists"] = True

    try:
        with Image.open(resolved_path) as image:
            image.verify()

        with Image.open(resolved_path) as image:
            image.load()

        result["image_valid"] = True

        digest = hashlib.sha256()

        with resolved_path.open("rb") as file:
            for chunk in iter(lambda: file.read(1024 * 1024), b""):
                digest.update(chunk)

        result["actual_sha256"] = digest.hexdigest()

        expected = result["expected_sha256"]

        result["hash_matches"] = (
            bool(expected)
            and result["actual_sha256"].lower() == expected.lower()
        )

        result["message"] = (
            "Image and SHA-256 verified."
            if result["image_valid"] and result["hash_matches"]
            else "Image exists, but hash verification is incomplete or failed."
        )

    except Exception as error:
        result["message"] = f"Image verification failed: {error}"

    return result


def training_eligibility(record, metadata):
    if record.review_status == "TEST_ONLY":
        return False, "Test records cannot enter training."

    if record.target_class not in TARGET_CLASSES:
        return False, "Unrecognized target class."

    review = metadata.get("admin_review", {})

    if review.get("clinical_decision") != "ACCEPTED":
        return False, "Clinical evidence review is not accepted."

    if review.get("rights_decision") != "ACCEPTED":
        return False, "Image rights review is not accepted."

    if review.get("patient_group_reviewed") is not True:
        return False, "Patient-group review is incomplete."

    if not review.get("verified_licence"):
        return False, "Verified licence information is missing."

    if not review.get("rights_evidence_reference"):
        return False, "Rights evidence reference is missing."

    confidence = str(
        metadata.get("patient_group_confidence", "")
    ).upper()

    if any(term in confidence for term in (
        "UNPROVEN",
        "UNKNOWN",
        "UNCERTAIN",
    )):
        return False, "Patient independence or grouping remains unresolved."

    if not record.patient_group:
        return False, "Patient-group information is missing."

    checks = technical_checks(record, metadata)

    if not checks["file_exists"]:
        return False, "Image file is unavailable."

    if not checks["image_valid"]:
        return False, "Image validation failed."

    if not checks["hash_matches"]:
        return False, "SHA-256 verification failed."

    if not review.get("clinical_notes"):
        return False, "Clinical review rationale is missing."

    if not review.get("rights_notes"):
        return False, "Rights review rationale is missing."

    return True, "All current training eligibility checks passed."


# ============================================================
# ADMIN DATASET MANAGEMENT AND REGISTRATION
# ============================================================

@dataset_bp.route("/admin/dataset", methods=["GET", "POST"])
@admin_required
def dataset_management():

    if request.method == "POST":
        image_id = request.form.get("image_id", "").strip()
        image_path = request.form.get("image_path", "").strip()
        target_class = request.form.get("target_class", "").strip()
        source_name = request.form.get("source_name", "").strip()
        source_url = request.form.get("source_url", "").strip()
        patient_group = request.form.get("patient_group", "").strip()
        modality = request.form.get("modality", "").strip()
        licence = request.form.get("licence", "").strip()

        required_values = [
            image_id, image_path, target_class, source_name,
            source_url, patient_group, modality, licence,
        ]

        field_limits = {
            "image_id": 100,
            "image_path": 500,
            "target_class": 100,
            "source_name": 200,
            "source_url": 500,
            "patient_group": 150,
            "modality": 100,
            "licence": 150,
        }

        submitted_values = {
            "image_id": image_id,
            "image_path": image_path,
            "target_class": target_class,
            "source_name": source_name,
            "source_url": source_url,
            "patient_group": patient_group,
            "modality": modality,
            "licence": licence,
        }

        oversized_fields = [
            name for name, value in submitted_values.items()
            if len(value) > field_limits[name]
        ]

        if not all(required_values):
            flash("Please complete all dataset fields.", "danger")

        elif oversized_fields:
            flash(
                "One or more fields exceed their permitted length: "
                + ", ".join(oversized_fields),
                "danger",
            )

        elif target_class not in TARGET_CLASSES:
            flash("Invalid target class selected.", "danger")

        else:
            try:
                parsed_url = urlsplit(source_url)
                valid_url = (
                    parsed_url.scheme.lower() in {"http", "https"}
                    and bool(parsed_url.hostname)
                    and parsed_url.username is None
                    and parsed_url.password is None
                )
                parsed_url.port
            except ValueError:
                valid_url = False

            if not valid_url:
                flash("Enter a valid HTTP or HTTPS source URL.", "danger")

            elif Path(image_path).is_absolute():
                flash("Use a project-relative image path.", "danger")

            else:
                project_root = Path(current_app.root_path).parent.resolve()

                try:
                    resolved_path = (project_root / image_path).resolve()
                except (OSError, ValueError, RuntimeError):
                    resolved_path = None

                if resolved_path is None or not resolved_path.is_relative_to(project_root):
                    flash(
                        "Image path must remain inside the project folder.",
                        "danger",
                    )

                elif not resolved_path.is_file():
                    flash("The specified image file does not exist.", "danger")

                elif DatasetRecord.query.filter_by(image_id=image_id).first():
                    flash("This image ID already exists.", "danger")

                else:
                    try:
                        with Image.open(resolved_path) as image:
                            image.verify()

                        with Image.open(resolved_path) as image:
                            image.load()

                        digest = hashlib.sha256()
                        with resolved_path.open("rb") as image_file:
                            for chunk in iter(
                                lambda: image_file.read(1024 * 1024), b""
                            ):
                                digest.update(chunk)

                        image_sha256 = digest.hexdigest()

                        duplicate_found = False

                        for existing_record in DatasetRecord.query.all():
                            existing_metadata = load_metadata(existing_record)
                            existing_hash = str(
                                existing_metadata.get("sha256", "")
                            ).lower()

                            if existing_hash:
                                if existing_hash == image_sha256:
                                    duplicate_found = True
                                    break
                                continue

                            existing_relative_path = str(
                                existing_record.image_path or ""
                            ).strip()

                            try:
                                existing_path = (
                                    project_root / existing_relative_path
                                ).resolve()
                            except (OSError, ValueError, RuntimeError):
                                continue

                            if (
                                not existing_path.is_relative_to(project_root)
                                or not existing_path.is_file()
                            ):
                                continue

                            existing_digest = hashlib.sha256()
                            try:
                                with existing_path.open("rb") as existing_file:
                                    for chunk in iter(
                                        lambda: existing_file.read(1024 * 1024),
                                        b"",
                                    ):
                                        existing_digest.update(chunk)
                            except OSError:
                                continue

                            if existing_digest.hexdigest() == image_sha256:
                                duplicate_found = True
                                break

                        if duplicate_found:
                            flash(
                                "This image content is already registered.",
                                "danger",
                            )

                        else:
                            record = DatasetRecord(
                                image_id=image_id,
                                image_path=image_path,
                                target_class=target_class,
                                source_name=source_name,
                                source_url=source_url,
                                patient_group=patient_group,
                                modality=modality,
                                licence=licence,
                                review_status="PENDING",
                                training_approved=False,
                                research_metadata_json=json.dumps(
                                    {
                                        "sha256": image_sha256,
                                        "expected_sha256": image_sha256,
                                    },
                                    ensure_ascii=False,
                                ),
                            )

                            try:
                                db.session.add(record)
                                db.session.commit()
                                flash(
                                    "Dataset record added as pending review.",
                                    "success",
                                )
                                return redirect(
                                    url_for("dataset.dataset_management")
                                )

                            except Exception:
                                db.session.rollback()
                                current_app.logger.exception(
                                    "Dataset registration failed"
                                )
                                flash(
                                    "Could not save the dataset record.",
                                    "danger",
                                )

                    except Exception:
                        current_app.logger.exception(
                            "Dataset image validation failed"
                        )
                        flash(
                            "The specified file is not a valid readable image.",
                            "danger",
                        )

    records = DatasetRecord.query.order_by(
        DatasetRecord.created_at.desc()
    ).all()

    return render_template(
        "admin_dataset.html",
        records=records,
        target_classes=TARGET_CLASSES,
    )


# ============================================================
# ADMIN-ONLY RESEARCH IMAGE PREVIEW
# ============================================================

@dataset_bp.get("/admin/dataset/<int:record_id>/image")
@admin_required
def dataset_record_image(record_id):

    record = db.session.get(DatasetRecord, record_id)

    if record is None:
        abort(404)

    metadata = load_metadata(record)
    checks = technical_checks(record, metadata)

    if not checks["file_exists"] or not checks["image_valid"]:
        abort(404)

    project_root = Path(current_app.root_path).parent.resolve()
    image_path = (project_root / record.image_path).resolve()

    if not image_path.is_relative_to(project_root):
        abort(403)

    return send_file(
        image_path,
        conditional=True,
        max_age=0,
    )


# ============================================================
# ADMIN RESEARCH RECORD REVIEW
# ============================================================

@dataset_bp.route(
    "/admin/dataset/<int:record_id>/review",
    methods=["GET", "POST"],
)
@admin_required
def review_dataset_record(record_id):

    record = db.session.get(DatasetRecord, record_id)

    if record is None:
        abort(404)

    if record.review_status == "TEST_ONLY":
        flash("Test records cannot be reviewed for training.", "warning")
        return redirect(url_for("dataset.dataset_management"))

    metadata = load_metadata(record)
    review = metadata.setdefault("admin_review", {})

    if request.method == "POST":
        clinical = request.form.get("clinical_decision", "PENDING")
        rights = request.form.get("rights_decision", "PENDING")

        patient_reviewed = (
            request.form.get("patient_group_reviewed") == "yes"
        )

        clinical_notes = request.form.get(
            "clinical_notes", ""
        ).strip()

        rights_notes = request.form.get(
            "rights_notes", ""
        ).strip()

        verified_licence = request.form.get(
            "verified_licence", ""
        ).strip()

        rights_reference = request.form.get(
            "rights_evidence_reference", ""
        ).strip()

        if clinical not in REVIEW_CHOICES or rights not in REVIEW_CHOICES:
            flash("Invalid review decision.", "danger")

        elif clinical != "PENDING" and len(clinical_notes) < 20:
            flash(
                "Provide at least 20 characters of clinical review rationale.",
                "danger",
            )

        elif rights != "PENDING" and len(rights_notes) < 20:
            flash(
                "Provide at least 20 characters of rights review rationale.",
                "danger",
            )

        elif rights == "ACCEPTED" and (
            not verified_licence or not rights_reference
        ):
            flash(
                "Rights acceptance requires licence and evidence reference.",
                "danger",
            )

        else:
            review.update({
                "clinical_decision": clinical,
                "rights_decision": rights,
                "patient_group_reviewed": patient_reviewed,
                "clinical_notes": clinical_notes,
                "rights_notes": rights_notes,
                "verified_licence": verified_licence,
                "rights_evidence_reference": rights_reference,
                "reviewed_by": g.user.username,
                "reviewed_at": utc_timestamp(),
            })

            # Any changed review invalidates previous final approval.
            record.training_approved = False
            metadata.pop("final_training_review", None)

            if clinical == "REJECTED" or rights == "REJECTED":
                record.review_status = "REJECTED"
            else:
                eligible, _ = training_eligibility(record, metadata)

                if eligible:
                    record.review_status = "REVIEW_CHECKS_PASSED"
                elif clinical == "ACCEPTED" and rights == "ACCEPTED":
                    record.review_status = "PENDING_FINAL_APPROVAL"
                else:
                    record.review_status = "PENDING"

            save_metadata(record, metadata)

            try:
                db.session.commit()
                flash(
                    "Review decisions saved. Final training approval remains separate.",
                    "success",
                )

                return redirect(url_for(
                    "dataset.review_dataset_record",
                    record_id=record.id,
                ))

            except Exception:
                db.session.rollback()
                current_app.logger.exception("Review save failed")
                flash("Could not save review decisions.", "danger")

    checks = technical_checks(record, metadata)

    eligible, eligibility_message = training_eligibility(
        record, metadata
    )

    return render_template(
        "admin_dataset_review.html",
        record=record,
        metadata=metadata,
        review=review,
        checks=checks,
        eligible=eligible,
        eligibility_message=eligibility_message,
    )


# ============================================================
# FINAL TRAINING APPROVAL
# ============================================================

@dataset_bp.post(
    "/admin/dataset/<int:record_id>/approve-training",
)
@admin_required
def approve_training_record(record_id):
    record = db.session.get(DatasetRecord, record_id)

    if record is None:
        abort(404)

    if record.review_status == "TEST_ONLY":
        abort(403)

    flash(
        "Final training approval is disabled. "
        "Supervisor and institutional authorization must be "
        "verified through the project governance process.",
        "warning",
    )

    return redirect(url_for(
        "dataset.review_dataset_record",
        record_id=record.id,
    ))
