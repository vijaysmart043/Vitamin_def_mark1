from flask import Blueprint, jsonify, render_template

main_bp = Blueprint("main", __name__)

@main_bp.get("/")
def index():
    return render_template("index.html")

@main_bp.get("/dashboard")
def dashboard():
    return render_template("dashboard.html")

@main_bp.get("/health")
def health():
    return jsonify({
        "status": "ok",
        "application": "Vitamin Deficiency Detection",
        "database": "configured"
    })
