"""Admin-only review and private preview for reference-only image assets."""

from datetime import datetime, timezone

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    g,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)
from sqlalchemy.exc import SQLAlchemyError

from app.auth_helpers import admin_required
from app.extensions import db
from app.models import (
    DatasetReferenceAsset,
    DatasetReferenceEvidenceDocument,
    DatasetReferenceEvidenceReview,
    DatasetReferenceReview,
    REFERENCE_BODY_AREAS,
    REFERENCE_EVIDENCE_DECISIONS,
    REFERENCE_EVIDENCE_TYPES,
    REFERENCE_ELIGIBLE,
    REFERENCE_SEARCH_STATUSES,
)
from app.services.body_areas import BODY_AREA_LABELS
from app.services.dataset_image_search import verify_reference_asset_integrity
from app.services.reference_evidence_documents import (
    MAX_REFERENCE_EVIDENCE_DOCUMENT_BYTES,
    resolve_evidence_document_path,
    store_evidence_document,
    validate_evidence_document,
    verify_evidence_document_integrity,
)
from reference_evidence_validation import (
    REFERENCE_EVIDENCE_UNREVIEWED,
    canonical_evidence_snapshot,
    evidence_material_is_reviewable,
    evidence_rationale_is_valid,
    evidence_snapshot_sha256,
)


reference_library_bp = Blueprint("reference_library", __name__)

_REVIEW_ACTIONS = {
    "PENDING_REFERENCE_REVIEW",
    REFERENCE_ELIGIBLE,
    "REFERENCE_REJECTED",
    "REFERENCE_EXCLUDED",
}
_EVIDENCE_FORM_FIELDS = {
    "LICENCE": ("licence_evidence_decision", "licence_evidence_rationale"),
    "RIGHTS": ("rights_evidence_decision", "rights_evidence_rationale"),
    "PROVENANCE": (
        "provenance_evidence_decision",
        "provenance_evidence_rationale",
    ),
    "BODY_AREA": (
        "body_area_evidence_decision",
        "body_area_evidence_rationale",
    ),
}
_EVIDENCE_LABELS = {
    "LICENCE": "Licence",
    "RIGHTS": "Rights evidence",
    "PROVENANCE": "Source provenance",
    "BODY_AREA": "Body-area metadata",
}


def _utc_now():
    return datetime.now(timezone.utc)


@reference_library_bp.get("/admin/reference-assets")
@admin_required
def manage_reference_assets():
    assets = DatasetReferenceAsset.query.order_by(
        DatasetReferenceAsset.created_at.desc(),
        DatasetReferenceAsset.id.desc(),
    ).all()
    reviews = DatasetReferenceReview.query.order_by(
        DatasetReferenceReview.reviewed_at.desc(),
        DatasetReferenceReview.id.desc(),
    ).all()
    reviews_by_asset = {}
    for review in reviews:
        reviews_by_asset.setdefault(review.asset_id, []).append(review)
    evidence_reviews_by_asset = {}
    evidence_reviews = DatasetReferenceEvidenceReview.query.order_by(
        DatasetReferenceEvidenceReview.id.desc(),
    ).all()
    for evidence_review in evidence_reviews:
        reviews_for_asset = evidence_reviews_by_asset.setdefault(
            evidence_review.asset_id,
            {},
        )
        reviews_for_asset.setdefault(
            evidence_review.evidence_type,
            evidence_review,
        )
    evidence_documents_by_asset = {}
    evidence_documents = DatasetReferenceEvidenceDocument.query.order_by(
        DatasetReferenceEvidenceDocument.uploaded_at.desc(),
        DatasetReferenceEvidenceDocument.id.desc(),
    ).all()
    for evidence_document in evidence_documents:
        documents_for_asset = evidence_documents_by_asset.setdefault(
            evidence_document.asset_id,
            {},
        )
        documents_for_asset.setdefault(
            evidence_document.evidence_type,
            [],
        ).append(evidence_document)

    return render_template(
        "admin_reference_assets.html",
        assets=assets,
        reviews_by_asset=reviews_by_asset,
        evidence_reviews_by_asset=evidence_reviews_by_asset,
        evidence_documents_by_asset=evidence_documents_by_asset,
        body_area_labels=BODY_AREA_LABELS,
        statuses=REFERENCE_SEARCH_STATUSES,
        evidence_types=REFERENCE_EVIDENCE_TYPES,
        evidence_form_fields=_EVIDENCE_FORM_FIELDS,
        evidence_labels=_EVIDENCE_LABELS,
        evidence_unreviewed=REFERENCE_EVIDENCE_UNREVIEWED,
    )


def _invalidate_reference_eligibility(asset, reason, reviewed_at):
    previous_status = asset.reference_search_status
    if previous_status != REFERENCE_ELIGIBLE:
        return

    asset.reference_search_status = "PENDING_REFERENCE_REVIEW"
    asset.reviewed_by_user_id = None
    asset.reviewed_at = None
    db.session.add(DatasetReferenceReview(
        asset_id=asset.id,
        reviewer_user_id=g.user.id,
        previous_status=previous_status,
        new_status="PENDING_REFERENCE_REVIEW",
        reason=reason,
        body_area=asset.body_area,
        licence=asset.licence,
        rights_evidence_reference=asset.rights_evidence_reference,
        reviewed_at=reviewed_at,
    ))


@reference_library_bp.post(
    "/admin/reference-assets/<int:asset_id>/evidence/<string:evidence_type>",
)
@admin_required
def upload_reference_evidence_document(asset_id, evidence_type):
    if evidence_type not in REFERENCE_EVIDENCE_TYPES:
        abort(404)
    asset = db.session.get(DatasetReferenceAsset, asset_id)
    if asset is None:
        abort(404)

    upload = request.files.get("evidence_document")
    if upload is None:
        flash("Choose an evidence document to upload.", "danger")
        return redirect(url_for("reference_library.manage_reference_assets"))

    try:
        data = upload.stream.read(
            MAX_REFERENCE_EVIDENCE_DOCUMENT_BYTES + 1,
        )
        metadata = validate_evidence_document(upload.filename or "", data)
        stored_filename, storage_key, new_path = store_evidence_document(
            asset.id,
            evidence_type,
            metadata["extension"],
            data,
        )
    except (OSError, RuntimeError, ValueError) as error:
        flash(str(error), "danger")
        return redirect(url_for("reference_library.manage_reference_assets"))

    uploaded_at = _utc_now()
    existing_document = DatasetReferenceEvidenceDocument.query.filter_by(
        asset_id=asset.id,
        evidence_type=evidence_type,
        is_active=True,
    ).first()
    if existing_document is not None:
        existing_document.is_active = False
        existing_document.deactivated_at = uploaded_at
        existing_document.deactivated_by_user_id = g.user.id
        existing_document.deactivation_reason = "REPLACED"

    _invalidate_reference_eligibility(
        asset,
        "Evidence document replaced; this domain requires a new review.",
        uploaded_at,
    )

    try:
        db.session.flush()
        document = DatasetReferenceEvidenceDocument(
            asset_id=asset.id,
            evidence_type=evidence_type,
            original_filename=upload.filename,
            stored_filename=stored_filename,
            storage_key=storage_key,
            detected_content_type=metadata["detected_content_type"],
            file_size=metadata["file_size"],
            sha256=metadata["sha256"],
            uploaded_by_user_id=g.user.id,
            uploaded_at=uploaded_at,
            is_active=True,
        )
        db.session.add(document)
        db.session.flush()
        verify_evidence_document_integrity(document)
        db.session.commit()
    except (OSError, RuntimeError, SQLAlchemyError, ValueError):
        db.session.rollback()
        try:
            new_path.unlink()
        except FileNotFoundError:
            pass
        except OSError:
            current_app.logger.exception(
                "Could not remove uncommitted reference evidence file."
            )
        current_app.logger.exception(
            "Reference evidence document upload failed for asset %s.",
            asset.id,
        )
        flash(
            "Evidence document was not saved; no verification was granted.",
            "danger",
        )
        return redirect(url_for("reference_library.manage_reference_assets"))

    if existing_document is not None:
        try:
            old_path = resolve_evidence_document_path(existing_document)
            old_path.unlink()
        except FileNotFoundError:
            pass
        except (OSError, RuntimeError, ValueError):
            current_app.logger.exception(
                "Could not remove replaced reference evidence file %s.",
                existing_document.id,
            )
            flash(
                "The new evidence is saved but the previous private file "
                "could not be removed.",
                "warning",
            )
            return redirect(url_for("reference_library.manage_reference_assets"))

    flash(
        "Evidence document attached. It remains unverified until an admin "
        "reviews this domain.",
        "success",
    )
    return redirect(url_for("reference_library.manage_reference_assets"))


@reference_library_bp.post(
    "/admin/reference-assets/<int:asset_id>/evidence/<int:document_id>/delete",
)
@admin_required
def delete_reference_evidence_document(asset_id, document_id):
    asset = db.session.get(DatasetReferenceAsset, asset_id)
    document = db.session.get(
        DatasetReferenceEvidenceDocument,
        document_id,
    )
    if (
        asset is None
        or document is None
        or document.asset_id != asset.id
        or not document.is_active
    ):
        abort(404)

    deactivated_at = _utc_now()
    document.is_active = False
    document.deactivated_at = deactivated_at
    document.deactivated_by_user_id = g.user.id
    document.deactivation_reason = "DELETED"
    _invalidate_reference_eligibility(
        asset,
        "Evidence document deleted; this domain requires a new review.",
        deactivated_at,
    )

    try:
        db.session.commit()
    except (SQLAlchemyError, ValueError):
        db.session.rollback()
        current_app.logger.exception(
            "Reference evidence document deletion failed for asset %s.",
            asset.id,
        )
        flash("Evidence document could not be deleted.", "danger")
        return redirect(url_for("reference_library.manage_reference_assets"))

    try:
        path = resolve_evidence_document_path(document)
        path.unlink()
    except FileNotFoundError:
        pass
    except (OSError, RuntimeError, ValueError):
        current_app.logger.exception(
            "Could not remove private reference evidence file %s.",
            document.id,
        )
        flash(
            "The evidence is deactivated, but its private file could not "
            "be removed.",
            "warning",
        )
        return redirect(url_for("reference_library.manage_reference_assets"))

    flash(
        "Evidence document deleted. This domain must be reviewed again.",
        "success",
    )
    return redirect(url_for("reference_library.manage_reference_assets"))


@reference_library_bp.get(
    "/admin/reference-assets/<int:asset_id>/evidence/<int:document_id>",
)
@admin_required
def download_reference_evidence_document(asset_id, document_id):
    document = DatasetReferenceEvidenceDocument.query.filter_by(
        id=document_id,
        asset_id=asset_id,
        is_active=True,
    ).first_or_404()
    try:
        path = verify_evidence_document_integrity(document)
    except (OSError, RuntimeError, ValueError):
        abort(404)

    response = send_file(
        path,
        mimetype=document.detected_content_type,
        as_attachment=request.args.get("preview") != "1",
        download_name=document.original_filename,
        conditional=True,
        max_age=0,
    )
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Content-Security-Policy"] = "sandbox"
    response.headers["X-Frame-Options"] = "DENY"
    return response


@reference_library_bp.post(
    "/admin/reference-assets/<int:asset_id>/review",
)
@admin_required
def review_reference_asset(asset_id):
    asset = db.session.get(DatasetReferenceAsset, asset_id)
    if asset is None:
        abort(404)

    decision = request.form.get("decision", "").strip()
    body_area = request.form.get("body_area", "").strip().lower()
    licence = request.form.get("licence", "").strip()
    rights_evidence = request.form.get(
        "rights_evidence_reference",
        "",
    ).strip()
    reason = request.form.get("reason", "").strip()

    if decision not in _REVIEW_ACTIONS:
        flash("Choose a supported reference review status.", "danger")
        return redirect(url_for("reference_library.manage_reference_assets"))
    if body_area not in REFERENCE_BODY_AREAS:
        flash("Select an explicit supported body area.", "danger")
        return redirect(url_for("reference_library.manage_reference_assets"))
    if not reason or len(reason) > 1000:
        flash("Provide a review reason of at most 1,000 characters.", "danger")
        return redirect(url_for("reference_library.manage_reference_assets"))
    if len(licence) > 150 or len(rights_evidence) > 500:
        flash("Licence or rights evidence exceeds the permitted length.", "danger")
        return redirect(url_for("reference_library.manage_reference_assets"))

    evidence_decisions = {}
    for evidence_type, (decision_field, rationale_field) in (
        _EVIDENCE_FORM_FIELDS.items()
    ):
        evidence_decision = (
            request.form.get(
                decision_field,
                REFERENCE_EVIDENCE_UNREVIEWED,
            )
            .strip()
            .upper()
        )
        evidence_rationale = request.form.get(rationale_field, "").strip()
        if evidence_decision not in (
            set(REFERENCE_EVIDENCE_DECISIONS)
            | {REFERENCE_EVIDENCE_UNREVIEWED}
        ):
            flash(
                "Choose a supported {} evidence decision.".format(
                    evidence_type.lower().replace("_", " ")
                ),
                "danger",
            )
            return redirect(url_for("reference_library.manage_reference_assets"))
        if evidence_decision == REFERENCE_EVIDENCE_UNREVIEWED:
            if evidence_rationale:
                flash(
                    "A rationale requires a corresponding evidence decision.",
                    "danger",
                )
                return redirect(
                    url_for("reference_library.manage_reference_assets")
                )
        elif not evidence_rationale_is_valid(
            evidence_type,
            evidence_decision,
            evidence_rationale,
        ):
            flash(
                "Provide a specific, non-placeholder rationale for the "
                "{} evidence decision.".format(
                    evidence_type.lower().replace("_", " ")
                ),
                "danger",
            )
            return redirect(url_for("reference_library.manage_reference_assets"))
        evidence_decisions[evidence_type] = (
            evidence_decision,
            evidence_rationale,
        )

    if decision == REFERENCE_ELIGIBLE:
        if (
            not licence
            or not rights_evidence
            or request.form.get("reference_only_confirmation") != "yes"
        ):
            flash(
                "Eligibility requires licence and rights evidence plus "
                "explicit reference-only confirmation.",
                "danger",
            )
            return redirect(url_for("reference_library.manage_reference_assets"))
        asset.body_area = body_area
        asset.licence = licence
        asset.rights_evidence_reference = rights_evidence
        for evidence_type in REFERENCE_EVIDENCE_TYPES:
            evidence_decision, _ = evidence_decisions[evidence_type]
            if evidence_decision != "VERIFIED":
                db.session.rollback()
                flash(
                    "Licence, rights, provenance, and body-area reviews must "
                    "each be explicitly verified before eligibility.",
                    "danger",
                )
                return redirect(
                    url_for("reference_library.manage_reference_assets")
                )
        try:
            verify_reference_asset_integrity(asset)
        except (OSError, RuntimeError, ValueError) as error:
            db.session.rollback()
            current_app.logger.warning(
                "Reference asset %s failed admin integrity review (%s).",
                asset.id,
                type(error).__name__,
            )
            flash(
                "The stored image failed integrity verification; it cannot "
                "be made reference-eligible.",
                "danger",
            )
            return redirect(url_for("reference_library.manage_reference_assets"))
    else:
        asset.body_area = body_area
        asset.licence = licence or None
        asset.rights_evidence_reference = rights_evidence or None

    evidence_documents = {}
    for evidence_type, (evidence_decision, _) in evidence_decisions.items():
        if evidence_decision != "VERIFIED":
            continue
        evidence_document = DatasetReferenceEvidenceDocument.query.filter_by(
            asset_id=asset.id,
            evidence_type=evidence_type,
            is_active=True,
        ).first()
        if evidence_document is None:
            db.session.rollback()
            flash(
                "Attach a supporting document before verifying {} evidence."
                .format(evidence_type.lower().replace("_", " ")),
                "danger",
            )
            return redirect(url_for("reference_library.manage_reference_assets"))
        if not evidence_material_is_reviewable(
            asset,
            evidence_type,
            [evidence_document.sha256],
        ):
            db.session.rollback()
            flash(
                "Placeholder, incomplete, or unverified {} evidence "
                "cannot be approved.".format(
                    evidence_type.lower().replace("_", " ")
                ),
                "danger",
            )
            return redirect(url_for("reference_library.manage_reference_assets"))
        try:
            verify_evidence_document_integrity(evidence_document)
        except (OSError, RuntimeError, ValueError):
            db.session.rollback()
            flash(
                "The {} evidence document failed integrity validation."
                .format(evidence_type.lower().replace("_", " ")),
                "danger",
            )
            return redirect(url_for("reference_library.manage_reference_assets"))
        evidence_documents[evidence_type] = evidence_document

    previous_status = (
        asset.reference_search_status or "PENDING_REFERENCE_REVIEW"
    )
    reviewed_at = _utc_now()
    asset.reference_search_status = (
        "PENDING_REFERENCE_REVIEW"
        if decision == REFERENCE_ELIGIBLE
        else decision
    )
    if asset.reference_search_status == "PENDING_REFERENCE_REVIEW":
        asset.reviewed_by_user_id = None
        asset.reviewed_at = None
    else:
        asset.reviewed_by_user_id = g.user.id
        asset.reviewed_at = reviewed_at
    asset.exclusion_reason = (
        reason
        if decision in {"REFERENCE_REJECTED", "REFERENCE_EXCLUDED"}
        else None
    )

    for evidence_type, (evidence_decision, evidence_rationale) in (
        evidence_decisions.items()
    ):
        if evidence_decision == REFERENCE_EVIDENCE_UNREVIEWED:
            continue
        document = evidence_documents.get(evidence_type)
        snapshot_json = canonical_evidence_snapshot(
            asset,
            evidence_type,
            [document.sha256] if document is not None else [],
        )
        db.session.add(DatasetReferenceEvidenceReview(
            asset_id=asset.id,
            evidence_type=evidence_type,
            decision=evidence_decision,
            evidence_snapshot_json=snapshot_json,
            evidence_snapshot_sha256=evidence_snapshot_sha256(
                snapshot_json,
            ),
            rationale=evidence_rationale,
            reviewer_user_id=g.user.id,
            reviewed_at=reviewed_at,
        ))

    try:
        db.session.flush()
        if decision == REFERENCE_ELIGIBLE:
            asset.reference_search_status = REFERENCE_ELIGIBLE
            asset.reviewed_by_user_id = g.user.id
            asset.reviewed_at = reviewed_at
            db.session.flush()

        db.session.add(DatasetReferenceReview(
            asset_id=asset.id,
            reviewer_user_id=g.user.id,
            previous_status=previous_status,
            new_status=decision,
            reason=reason,
            body_area=body_area,
            licence=licence or None,
            rights_evidence_reference=rights_evidence or None,
            reviewed_at=reviewed_at,
        ))

        db.session.commit()
    except (SQLAlchemyError, ValueError):
        db.session.rollback()
        current_app.logger.exception(
            "Reference asset review could not be saved."
        )
        flash(
            "Review was not saved. Verify the source, evidence, and image "
            "integrity before retrying.",
            "danger",
        )
        return redirect(url_for("reference_library.manage_reference_assets"))

    flash(
        "Reference review saved. Training approval and clinical validity "
        "were not changed.",
        "success",
    )
    return redirect(url_for("reference_library.manage_reference_assets"))


@reference_library_bp.get(
    "/admin/reference-assets/<int:asset_id>/image",
)
@admin_required
def reference_asset_admin_image(asset_id):
    asset = db.session.get(DatasetReferenceAsset, asset_id)
    if asset is None:
        abort(404)
    try:
        image_path = verify_reference_asset_integrity(asset)
    except (OSError, RuntimeError, ValueError):
        abort(404)

    mimetype = {
        "JPEG": "image/jpeg",
        "PNG": "image/png",
        "WEBP": "image/webp",
    }.get(asset.detected_format, "application/octet-stream")
    response = send_file(
        image_path,
        mimetype=mimetype,
        conditional=True,
        max_age=0,
    )
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response
