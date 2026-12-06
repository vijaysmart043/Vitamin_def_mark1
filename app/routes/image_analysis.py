import mimetypes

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

from app.auth_helpers import login_required
from app.extensions import db
from app.models import DatasetRecord, DatasetReferenceAsset, UploadRecord
from app.services.body_areas import BODY_AREA_LABELS
from app.services.dataset_image_search import (
    resolve_eligible_reference_asset_path,
    resolve_eligible_reference_path,
)
from app.services.image_analysis import analyze_upload
from app.services.image_analysis_report import create_image_analysis_report


image_analysis_bp = Blueprint("image_analysis", __name__)


def _owned_upload(upload_id):
    return UploadRecord.query.filter_by(
        id=upload_id,
        user_id=g.user.id,
    ).first_or_404()


@image_analysis_bp.route(
    "/image-analysis/<int:upload_id>",
    methods=["GET", "POST"],
)
@login_required
def analysis_page(upload_id):
    upload = _owned_upload(upload_id)

    if request.method == "POST":
        body_area = request.form.get("body_area", "").strip()
        if body_area not in BODY_AREA_LABELS:
            flash("Please select a supported body area.", "danger")
            return render_template(
                "image_analysis.html",
                upload=upload,
                body_area_labels=BODY_AREA_LABELS,
                analysis_result=None,
                status_code=400,
            ), 400

        upload.body_area = body_area
        try:
            db.session.commit()
        except SQLAlchemyError:
            db.session.rollback()
            current_app.logger.exception(
                "Could not save the selected body area for upload %s.",
                upload.id,
            )
            flash("The body area could not be saved.", "danger")
            return redirect(
                url_for(
                    "image_analysis.analysis_page",
                    upload_id=upload.id,
                )
            )
        return redirect(
            url_for(
                "image_analysis.analysis_page",
                upload_id=upload.id,
            )
        )

    analysis_result = None
    if upload.body_area in BODY_AREA_LABELS:
        analysis_result = analyze_upload(upload, upload.body_area)

    return render_template(
        "image_analysis.html",
        upload=upload,
        body_area_labels=BODY_AREA_LABELS,
        analysis_result=analysis_result,
    )


@image_analysis_bp.get(
    "/image-analysis/<int:upload_id>/report.pdf",
)
@login_required
def download_report(upload_id):
    upload = _owned_upload(upload_id)
    if upload.body_area not in BODY_AREA_LABELS:
        flash("Select a body area before generating a report.", "warning")
        return redirect(
            url_for(
                "image_analysis.analysis_page",
                upload_id=upload.id,
            )
        )

    report = analyze_upload(upload, upload.body_area)
    pdf = create_image_analysis_report(report)
    response = send_file(
        pdf,
        mimetype="application/pdf",
        as_attachment=True,
        download_name="vitascan-image-analysis-{}.pdf".format(upload.id),
    )
    response.headers["Cache-Control"] = "no-store"
    return response


@image_analysis_bp.get(
    "/image-analysis/<int:upload_id>/reference/<int:record_id>/image",
)
@login_required
def dataset_reference_image(upload_id, record_id):
    upload = _owned_upload(upload_id)
    if upload.body_area not in BODY_AREA_LABELS:
        abort(404)

    report = analyze_upload(upload, upload.body_area)
    matched_ids = {
        item["record_id"]
        for match_type in ("exact_matches", "similar_matches")
        for item in report["dataset_matches"][match_type]
        if item.get("reference_kind") == "DATASET_RECORD"
    }
    if record_id not in matched_ids:
        abort(404)

    record = db.session.get(DatasetRecord, record_id)
    if record is None:
        abort(404)
    try:
        image_path = resolve_eligible_reference_path(
            record,
            upload.body_area,
        )
    except (OSError, RuntimeError, ValueError):
        abort(404)

    mimetype = mimetypes.guess_type(image_path.name)[0] or "application/octet-stream"
    response = send_file(
        image_path,
        mimetype=mimetype,
        conditional=True,
        max_age=0,
    )
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@image_analysis_bp.get(
    "/image-analysis/<int:upload_id>/reference-asset/<int:asset_id>/image",
)
@login_required
def reference_asset_image(upload_id, asset_id):
    upload = _owned_upload(upload_id)
    if upload.body_area not in BODY_AREA_LABELS:
        abort(404)

    report = analyze_upload(upload, upload.body_area)
    matched_ids = {
        item["asset_id"]
        for match_type in ("exact_matches", "similar_matches")
        for item in report["dataset_matches"][match_type]
        if item.get("reference_kind") == "REFERENCE_ASSET"
    }
    if asset_id not in matched_ids:
        abort(404)

    asset = db.session.get(DatasetReferenceAsset, asset_id)
    if asset is None:
        abort(404)
    try:
        image_path = resolve_eligible_reference_asset_path(
            asset,
            upload.body_area,
        )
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
