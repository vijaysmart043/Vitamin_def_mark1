from pathlib import Path

from flask import (
    Blueprint,
    render_template,
    request,
    flash,
    g,
    current_app,
)

from sqlalchemy.exc import SQLAlchemyError

from app.auth_helpers import login_required
from app.extensions import db
from app.models import UploadRecord, Prediction
from app.model_service import (
    get_model_status,
    predict_image,
    get_configured_class_labels,
    ModelUnavailableError,
)


predictions_bp = Blueprint("predictions", __name__)


def _resolve_upload_path(stored_filename):
    upload_folder = Path(
        current_app.config["UPLOAD_FOLDER"]
    ).resolve()

    filename = Path(stored_filename).name
    image_path = (upload_folder / filename).resolve()

    if image_path.parent != upload_folder:
        raise ValueError("Unsafe upload path.")

    if not image_path.is_file():
        raise FileNotFoundError("Uploaded image file is missing.")

    return image_path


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
    prediction_result = None
    model_status = get_model_status()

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

            elif not model_status["available"]:
                flash(
                    "Prediction unavailable: " + model_status["message"],
                    "warning"
                )

            else:
                try:
                    image_path = _resolve_upload_path(
                        selected_upload.stored_filename
                    )

                    result = predict_image(image_path)

                    prediction_record = Prediction(
                        user_id=g.user.id,
                        image_path=selected_upload.stored_filename,
                        predicted_class=result["predicted_class"],
                        confidence=result["confidence"],
                        model_name=(
                            result["model_name"]
                            + " "
                            + result["model_version"]
                        ),
                        result_status="EXPERIMENTAL"
                    )

                    db.session.add(prediction_record)
                    db.session.commit()

                    prediction_result = result

                    flash(
                        "Research inference completed and saved.",
                        "success"
                    )

                except (ModelUnavailableError, ValueError, OSError) as exc:
                    db.session.rollback()
                    current_app.logger.warning(
                        "Prediction unavailable: %s", exc
                    )
                    flash(
                        "Prediction could not be completed: " + str(exc),
                        "warning"
                    )

                except SQLAlchemyError:
                    db.session.rollback()
                    current_app.logger.exception(
                        "Could not save prediction history."
                    )
                    flash(
                        "Inference completed, but its history could not "
                        "be saved. No result has been recorded.",
                        "danger"
                    )
                except Exception:
                    db.session.rollback()
                    current_app.logger.exception(
                        "Unexpected prediction processing failure."
                    )
                    flash(
                        "Prediction could not be completed because of "
                        "an unexpected application error.",
                        "danger"
                    )

    return render_template(
        "prediction.html",
        uploads=uploads,
        selected_upload=selected_upload,
        prediction_available=model_status["available"],
        model_status=model_status,
        prediction_result=prediction_result,
        class_labels=get_configured_class_labels()
    )


