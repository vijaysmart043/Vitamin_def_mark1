from flask import Blueprint, render_template

from app.auth_helpers import login_required
from app.models import EvaluationRun

evaluation_bp = Blueprint("evaluation", __name__)


@evaluation_bp.get("/model-evaluation")
@login_required
def model_evaluation():

    latest_evaluation = (
        EvaluationRun.query
        .filter_by(evaluation_status="COMPLETED")
        .order_by(EvaluationRun.created_at.desc())
        .first()
    )

    return render_template(
        "model_evaluation.html",
        evaluation=latest_evaluation
    )