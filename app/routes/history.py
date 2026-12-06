from flask import Blueprint, render_template, g
from sqlalchemy.orm import selectinload

from app.auth_helpers import login_required
from app.models import Prediction

history_bp = Blueprint("history", __name__)


@history_bp.get("/prediction-history")
@login_required
def prediction_history():

    predictions = (
        Prediction.query
        .options(selectinload(Prediction.research_artifact))
        .filter_by(user_id=g.user.id)
        .order_by(Prediction.created_at.desc())
        .all()
    )

    return render_template(
        "prediction_history.html",
        predictions=predictions
    )