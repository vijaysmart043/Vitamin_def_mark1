from flask import Blueprint, abort, flash, jsonify, render_template, request, send_file
from app.auth_helpers import login_required
from app.services.symptom_matcher import (
    SymptomMatchError,
    get_symptom_groups,
    match_symptoms,
)
from app.services.symptom_report import create_symptom_report
from app.services.vitamin_library import CATEGORIES, VITAMIN_LIBRARY

main_bp = Blueprint("main", __name__)


@main_bp.get("/")
def index():
    return render_template("index.html")


@main_bp.get("/dashboard")
@login_required
def dashboard():
    return render_template("dashboard.html")


@main_bp.get("/research-progress")
@login_required
def research_progress():
    return render_template("research_progress.html")


@main_bp.get("/about")
def about():
    return render_template("about.html")


@main_bp.get("/vitamin-education")
def vitamin_education():
    return render_template(
        "vitamin_education.html",
        nutrients=VITAMIN_LIBRARY,
        categories=CATEGORIES,
    )


@main_bp.get("/health")
def health():
    return jsonify({
        "status": "ok",
        "application": "Vitamin Deficiency Detection",
        "database": "configured"
    })


@main_bp.route("/symptom-exploration", methods=["GET", "POST"])
@login_required
def symptom_exploration():
    results = None
    status_code = 200

    if request.method == "POST":
        selected_ids = request.form.getlist("symptoms")
        try:
            results = match_symptoms(selected_ids)
            if results["error"]:
                flash(results["error"], "warning")
                status_code = 400
        except SymptomMatchError as error:
            flash(str(error), "danger")
            results = {"selected": [], "associations": [], "error": str(error)}
            status_code = 400

    return (
        render_template(
            "symptom_exploration.html",
            symptom_groups=get_symptom_groups(),
            symptom_results=results,
        ),
        status_code,
    )


@main_bp.post("/symptom-exploration/report")
@login_required
def symptom_exploration_report():
    try:
        results = match_symptoms(request.form.getlist("symptoms"))
    except SymptomMatchError:
        abort(400, description="Invalid symptom selection.")

    if results["error"]:
        abort(400, description="A symptom selection is required.")

    response = send_file(
        create_symptom_report(results),
        mimetype="application/pdf",
        as_attachment=True,
        download_name="vitascan-symptom-exploration.pdf",
    )
    response.headers["Cache-Control"] = "no-store"
    return response
