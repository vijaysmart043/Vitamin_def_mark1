
from flask import Blueprint, jsonify, render_template
from app.auth_helpers import login_required

main_bp = Blueprint("main", __name__)


@main_bp.get("/")
def index():
    return render_template("index.html")


@main_bp.get("/dashboard")
@login_required
def dashboard():
    return render_template("dashboard.html")


@main_bp.get("/about")
def about():
    return render_template("about.html")


@main_bp.get("/health")
def health():
    return jsonify({
        "status": "ok",
        "application": "Vitamin Deficiency Detection",
        "database": "configured"
    })
