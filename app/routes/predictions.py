
import json
import uuid
from pathlib import Path

from flask import (
    Blueprint,
    abort,
    render_template,
    request,
    flash,
    g,
    current_app,
    send_file,
    url_for,
)

from sqlalchemy.exc import SQLAlchemyError

from app.auth_helpers import login_required
from app.extensions import db
from app.models import UploadRecord, Prediction, PredictionArtifact
from app.model_service import (
    get_model_status,
    predict_image,
    get_configured_class_labels,
    generate_gradcam_overlay,
    ModelUnavailableError,
)
from app.services.body_areas import BODY_AREA_LABELS


predictions_bp = Blueprint("predictions", __name__)
GRADCAM_DIRECTORY = "prediction_explanations"


def _supported_body_areas(model_status):
    declared = model_status.get("supported_modalities")

    if not isinstance(declared, list) or any(
        type(area) is not str or area not in BODY_AREA_LABELS
        for area in declared
    ):
        return []

    return [
        area for area in BODY_AREA_LABELS
        if area in declared
    ]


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


def _save_gradcam_overlay(overlay):
    upload_folder = Path(
        current_app.config["UPLOAD_FOLDER"]
    ).resolve()

    output_folder = (
        upload_folder / GRADCAM_DIRECTORY
    ).resolve()

    try:
        output_folder.relative_to(upload_folder)
    except ValueError as exc:
        raise OSError(
            "Unsafe Grad-CAM output directory."
        ) from exc

    output_folder.mkdir(parents=True, exist_ok=True)

    filename = f"{uuid.uuid4().hex}.png"
    output_path = (output_folder / filename).resolve()

    try:
        output_path.relative_to(output_folder)

        with output_path.open("xb") as output_file:
            overlay.save(
                output_file,
                format="PNG",
                optimize=True
            )

    except (OSError, ValueError):
        if output_path.exists():
            output_path.unlink()
        raise

    return filename, output_path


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
    selected_body_area = ""

    supported_body_areas = _supported_body_areas(
        model_status
    )

    status_code = 200

    # NEW: Select an uploaded image supplied through the URL.
    # The image must belong to the currently logged-in user.
    if request.method == "GET":
        requested_upload_id = request.args.get(
            "upload_id", ""
        ).strip()

        if requested_upload_id:
            if requested_upload_id.isdigit():
                selected_upload = UploadRecord.query.filter_by(
                    id=int(requested_upload_id),
                    user_id=g.user.id
                ).first()

                if selected_upload is None:
                    flash(
                        "The requested image was not found "
                        "in your account.",
                        "warning"
                    )
                elif selected_upload.body_area in BODY_AREA_LABELS:
                    selected_body_area = selected_upload.body_area
            else:
                flash(
                    "The requested image selection is invalid.",
                    "warning"
                )

    if request.method == "POST":
        upload_id = request.form.get(
            "upload_id", ""
        ).strip()

        selected_body_area = request.form.get(
            "body_area", ""
        ).strip()

        if selected_body_area not in BODY_AREA_LABELS:
            flash(
                "Please select a valid body area.",
                "danger"
            )
            status_code = 400

        elif not upload_id.isdigit():
            flash(
                "Please select a valid uploaded image.",
                "danger"
            )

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

            elif not model_status.get("available", False):
                flash(
                    "Prediction unavailable: "
                    + model_status.get(
                        "message",
                        "Model readiness checks did not pass.",
                    ),
                    "warning"
                )

            elif selected_body_area not in supported_body_areas:
                flash(
                    "Prediction unavailable: no verified model contract "
                    "declares support for the selected body area.",
                    "warning",
                )

            else:
                gradcam_path = None

                try:
                    image_path = _resolve_upload_path(
                        selected_upload.stored_filename
                    )

                    result = predict_image(image_path)

                    result["body_area"] = BODY_AREA_LABELS[
                        selected_body_area
                    ]

                    gradcam_filename = None
                    gradcam_status = "UNAVAILABLE"

                    try:
                        overlay = generate_gradcam_overlay(
                            image_path,
                            result["class_index"],
                        )

                        gradcam_filename, gradcam_path = (
                            _save_gradcam_overlay(overlay)
                        )

                        gradcam_status = "AVAILABLE"

                    except (
                        ModelUnavailableError,
                        ValueError,
                        OSError
                    ) as exc:
                        current_app.logger.warning(
                            "Grad-CAM unavailable for upload %s: %s",
                            selected_upload.id,
                            exc,
                        )

                    except Exception:
                        current_app.logger.exception(
                            "Unexpected Grad-CAM failure for upload %s.",
                            selected_upload.id,
                        )

                    prediction_record = Prediction(
                        user_id=g.user.id,
                        image_path=selected_upload.stored_filename,
                        predicted_class=result["predicted_class"],
                        confidence=result["model_output_score"],
                        model_name=(
                            result["model_name"]
                            + " "
                            + result["model_version"]
                        ),
                        result_status="EXPERIMENTAL"
                    )

                    db.session.add(prediction_record)
                    db.session.flush()

                    artifact = PredictionArtifact(
                        prediction_id=prediction_record.id,
                        upload_id=selected_upload.id,
                        user_id=g.user.id,
                        body_area=selected_body_area,
                        architecture=result["architecture"],
                        model_sha256=result["model_sha256"],
                        preprocessing_version=result[
                            "preprocessing_version"
                        ],
                        training_seed=result["training_seed"],
                        output_scores_json=json.dumps(
                            result["probabilities"],
                            allow_nan=False,
                            separators=(",", ":"),
                        ),
                        gradcam_filename=gradcam_filename,
                        gradcam_status=gradcam_status,
                    )

                    db.session.add(artifact)
                    db.session.commit()

                    result["class_scores"] = sorted(
                        zip(
                            result["class_labels"],
                            result["probabilities"],
                        ),
                        key=lambda item: item[1],
                        reverse=True,
                    )

                    result["gradcam_available"] = (
                        gradcam_status == "AVAILABLE"
                    )

                    if gradcam_status == "AVAILABLE":
                        result["gradcam_url"] = url_for(
                            "predictions.prediction_gradcam",
                            artifact_id=artifact.id,
                        )

                    prediction_result = result

                    if gradcam_status == "AVAILABLE":
                        flash(
                            "Research inference and Grad-CAM were saved.",
                            "success",
                        )
                    else:
                        flash(
                            "The research prediction was saved, but "
                            "Grad-CAM was unavailable for this model.",
                            "warning",
                        )

                except (
                    ModelUnavailableError,
                    ValueError,
                    OSError
                ) as exc:
                    db.session.rollback()

                    if gradcam_path:
                        try:
                            gradcam_path.unlink(missing_ok=True)
                        except OSError:
                            current_app.logger.exception(
                                "Could not remove an unsaved Grad-CAM image."
                            )

                    current_app.logger.warning(
                        "Prediction unavailable: %s",
                        exc
                    )

                    flash(
                        "Prediction could not be completed: " + str(exc),
                        "warning"
                    )

                except SQLAlchemyError:
                    db.session.rollback()

                    if gradcam_path:
                        try:
                            gradcam_path.unlink(missing_ok=True)
                        except OSError:
                            current_app.logger.exception(
                                "Could not remove an unsaved Grad-CAM image."
                            )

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

                    if gradcam_path:
                        try:
                            gradcam_path.unlink(missing_ok=True)
                        except OSError:
                            current_app.logger.exception(
                                "Could not remove an unsaved Grad-CAM image."
                            )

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
        class_labels=get_configured_class_labels(),
        body_area_labels=BODY_AREA_LABELS,
        supported_body_areas=supported_body_areas,
        selected_body_area=selected_body_area,
    ), status_code


@predictions_bp.get(
    "/prediction-artifacts/<int:artifact_id>/gradcam"
)
@login_required
def prediction_gradcam(artifact_id):

    artifact = (
        PredictionArtifact.query
        .join(Prediction)
        .filter(
            PredictionArtifact.id == artifact_id,
            PredictionArtifact.user_id == g.user.id,
            Prediction.user_id == g.user.id,
        )
        .first_or_404()
    )

    if (
        artifact.gradcam_status != "AVAILABLE"
        or not artifact.gradcam_filename
    ):
        abort(404)

    upload_folder = Path(
        current_app.config["UPLOAD_FOLDER"]
    ).resolve()

    output_folder = (
        upload_folder / GRADCAM_DIRECTORY
    ).resolve()

    output_path = (
        output_folder / Path(
            artifact.gradcam_filename
        ).name
    ).resolve()

    try:
        output_folder.relative_to(upload_folder)
        output_path.relative_to(output_folder)

    except ValueError:
        current_app.logger.error(
            "Unsafe Grad-CAM path stored for artifact %s.",
            artifact_id,
        )
        abort(404)

    if not output_path.is_file():
        abort(404)

    response = send_file(
        output_path,
        mimetype="image/png",
        conditional=True,
    )

    response.headers["Cache-Control"] = "no-store"

    return response
