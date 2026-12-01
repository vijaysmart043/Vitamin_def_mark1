
from pathlib import Path

ROOT = Path(__file__).resolve().parent

FILES = {
    "config.py": r'''
from pathlib import Path
import os

BASE_DIR = Path(__file__).resolve().parent
DATABASE_DIR = BASE_DIR / "database"
DATABASE_DIR.mkdir(parents=True, exist_ok=True)

class Config:
    SECRET_KEY = os.environ.get(
        "SECRET_KEY", "development-only-change-before-deployment"
    )
    SQLALCHEMY_DATABASE_URI = (
        "sqlite:///" + (DATABASE_DIR / "app.db").as_posix()
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    MAX_CONTENT_LENGTH = 10 * 1024 * 1024
''',

    "app/extensions.py": r'''
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()
''',

    "app/__init__.py": r'''
from flask import Flask
from config import Config
from app.extensions import db

def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    db.init_app(app)

    from app.routes.main import main_bp
    app.register_blueprint(main_bp)

    with app.app_context():
        from app import models
        db.create_all()

    return app
''',

    "app/models.py": r'''
from datetime import datetime, timezone
from app.extensions import db

def utc_now():
    return datetime.now(timezone.utc)

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utc_now)

class DatasetRecord(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    image_id = db.Column(db.String(100), unique=True, nullable=False)
    image_path = db.Column(db.String(500), nullable=False)
    target_class = db.Column(db.String(100), nullable=False)
    source_name = db.Column(db.String(200))
    source_url = db.Column(db.String(500))
    patient_group = db.Column(db.String(150))
    modality = db.Column(db.String(100))
    licence = db.Column(db.String(150))
    review_status = db.Column(db.String(50), default="PENDING")
    training_approved = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime(timezone=True), default=utc_now)

class Prediction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    image_path = db.Column(db.String(500))
    predicted_class = db.Column(db.String(100))
    confidence = db.Column(db.Float)
    model_name = db.Column(db.String(100))
    result_status = db.Column(db.String(50), default="EXPERIMENTAL")
    created_at = db.Column(db.DateTime(timezone=True), default=utc_now)
''',

    "app/routes/__init__.py": "",

    "app/routes/main.py": r'''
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
''',

    "app/templates/base.html": r'''
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>{% block title %}Vitamin Deficiency Detection{% endblock %}</title>
    <link rel="stylesheet"
          href="{{ url_for('static', filename='css/style.css') }}">
</head>
<body>
    <header class="navbar">
        <a class="brand" href="{{ url_for('main.index') }}">
            VitaScan <span>AI</span>
        </a>
        <nav>
            <a href="{{ url_for('main.index') }}">Home</a>
            <a href="{{ url_for('main.dashboard') }}">Dashboard</a>
        </nav>
    </header>

    <main class="container">
        {% block content %}{% endblock %}
    </main>

    <footer>
        Vitamin Deficiency Detection Using Deep Learning and Explainable AI
        <p>Experimental academic project. Not a medical diagnostic service.</p>
    </footer>
</body>
</html>
''',

    "app/templates/index.html": r'''
{% extends "base.html" %}

{% block title %}Home | VitaScan AI{% endblock %}

{% block content %}
<section class="hero">
    <p class="eyebrow">DEEP LEARNING & EXPLAINABLE AI</p>
    <h1>Vitamin Deficiency<br><span>Detection System</span></h1>
    <p class="hero-text">
        An academic research application for exploring image-based
        deficiency classification and explainable AI.
    </p>
    <a class="primary-button" href="{{ url_for('main.dashboard') }}">
        Open Dashboard
    </a>
</section>

<section class="notice">
    <strong>Research disclaimer</strong>
    <p>
        This application is an experimental academic project.
        Predictions are not medical diagnoses and must not replace
        clinical assessment or laboratory testing.
    </p>
</section>
{% endblock %}
''',

    "app/templates/dashboard.html": r'''
{% extends "base.html" %}

{% block title %}Dashboard | VitaScan AI{% endblock %}

{% block content %}
<section class="page-heading">
    <p class="eyebrow">WORKSPACE</p>
    <h1>Research Dashboard</h1>
    <p>Application foundation is running successfully.</p>
</section>

<div class="card-grid">
    <article class="feature-card">
        <h2>Image Prediction</h2>
        <p>Image upload and model inference will be implemented here.</p>
        <span class="status">Coming next</span>
    </article>

    <article class="feature-card">
        <h2>Model Evaluation</h2>
        <p>Accuracy, precision, recall, F1 and confusion matrix.</p>
        <span class="status">Coming next</span>
    </article>

    <article class="feature-card">
        <h2>Dataset Management</h2>
        <p>Add images, labels, source details and review information.</p>
        <span class="status">Coming next</span>
    </article>

    <article class="feature-card">
        <h2>Explainable AI</h2>
        <p>Grad-CAM visualization will be integrated here.</p>
        <span class="status">Coming next</span>
    </article>
</div>
{% endblock %}
''',

    "app/static/css/style.css": r'''
:root {
    --navy: #172554;
    --blue: #2563eb;
    --light: #f4f7fc;
    --text: #1e293b;
    --muted: #64748b;
    --border: #e2e8f0;
}

* {
    box-sizing: border-box;
}

body {
    margin: 0;
    font-family: Arial, sans-serif;
    background: var(--light);
    color: var(--text);
}

.navbar {
    min-height: 68px;
    padding: 0 7%;
    background: white;
    border-bottom: 1px solid var(--border);
    display: flex;
    align-items: center;
    justify-content: space-between;
}

.brand {
    color: var(--navy);
    font-size: 23px;
    font-weight: 800;
    text-decoration: none;
}

.brand span {
    color: var(--blue);
}

nav {
    display: flex;
    gap: 24px;
}

nav a {
    color: var(--text);
    text-decoration: none;
    font-size: 14px;
}

.container {
    width: min(1100px, 90%);
    margin: 0 auto;
    min-height: 75vh;
}

.hero {
    padding: 100px 20px 75px;
    text-align: center;
}

.eyebrow {
    color: var(--blue);
    font-size: 12px;
    font-weight: bold;
    letter-spacing: 2px;
}

h1 {
    color: var(--navy);
    font-size: clamp(34px, 6vw, 54px);
    line-height: 1.15;
}

h1 span {
    color: var(--blue);
}

.hero-text {
    max-width: 620px;
    margin: 20px auto 30px;
    color: var(--muted);
    line-height: 1.7;
}

.primary-button {
    display: inline-block;
    padding: 14px 25px;
    background: var(--blue);
    color: white;
    border-radius: 8px;
    text-decoration: none;
    font-weight: bold;
}

.notice, .feature-card {
    background: white;
    padding: 24px;
    border: 1px solid var(--border);
    border-radius: 12px;
}

.notice {
    margin: 0 auto 50px;
    max-width: 850px;
}

.notice p, .feature-card p {
    color: var(--muted);
    line-height: 1.6;
}

.page-heading {
    padding: 55px 0 25px;
}

.page-heading h1 {
    font-size: 36px;
}

.card-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 20px;
    padding-bottom: 50px;
}

.feature-card h2 {
    color: var(--navy);
    font-size: 20px;
}

.status {
    color: var(--blue);
    font-size: 12px;
    font-weight: bold;
}

footer {
    padding: 25px;
    text-align: center;
    color: var(--muted);
    background: white;
    font-size: 13px;
}

@media (max-width: 650px) {
    .navbar {
        padding: 15px 5%;
        flex-wrap: wrap;
        gap: 14px;
    }

    .card-grid {
        grid-template-columns: 1fr;
    }

    .hero {
        padding-top: 65px;
    }
}
''',

    "run.py": r'''
from app import create_app

app = create_app()

if __name__ == "__main__":
    app.run(debug=True)
'''
}


def main():
    for relative_path, content in FILES.items():
        path = ROOT / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)

        if path.exists():
            raise FileExistsError(
                f"Refusing to overwrite existing file: {relative_path}"
            )

        path.write_text(content.lstrip(), encoding="utf-8")
        print("CREATED:", relative_path)

    print("\nFlask foundation files created successfully.")
    print("Existing research and dataset files were not modified.")


if __name__ == "__main__":
    main()
