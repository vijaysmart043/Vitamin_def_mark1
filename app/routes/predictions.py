from flask import (
    Blueprint,
    render_template,
    request,
    flash,
    g
)

from app.auth_helpers import login_required
from app.models import UploadRecord

predictions_bp = Blueprint("predictions", __name__)


@predictions_bp.route("/prediction", methods=["GET", "POST"])
@login_required
def prediction():

    uploads = (
        UploadRecord.query
        .filter_by(user_id=g.user.id)
        .order_by(UploadRecord.created_at.desc())
        .all()
    )

    selected_upload = None

    if request.method == "POST":

        upload_id = request.form.get("upload_id", "").strip()

        if not upload_id.isdigit():
            flash("Please select a valid uploaded image.", "danger")

        else:
            selected_upload = UploadRecord.query.filter_by(
                id=int(upload_id),
                user_id=g.user.id
            ).first()

            if selected_upload is None:
                flash(
                    "The selected image was not found in your account.",
                    "danger"
                )

            else:
                flash(
                    "Image selected successfully. Prediction is currently "
                    "unavailable because a validated model has not yet "
                    "been installed.",
                    "warning"
                )

    return render_template(
        "prediction.html",
        uploads=uploads,
        selected_upload=selected_upload,
        prediction_available=False
    )