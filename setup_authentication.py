
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parent

FILES = {
    "app/__init__.py": r'''
from flask import Flask
from flask_wtf.csrf import CSRFProtect
from config import Config
from app.extensions import db

csrf = CSRFProtect()

def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)

    db.init_app(app)
    csrf.init_app(app)

    from app.routes.main import main_bp
    from app.routes.auth import auth_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)

    from app.auth_helpers import load_logged_in_user

    app.before_request(load_logged_in_user)

    from app.auth_helpers import inject_user
    app.context_processor(inject_user)

    with app.app_context():
        from app import models
        db.create_all()

    return app
''',

    "app/auth_helpers.py": r'''
from functools import wraps
from flask import session, g, redirect, url_for, flash, request
from app.models import User

def load_logged_in_user():
    user_id = session.get("user_id")

    if user_id is None:
        g.user = None
    else:
        g.user = User.query.get(user_id)

        if g.user is None:
            session.clear()

def inject_user():
    return {"current_user": getattr(g, "user", None)}

def login_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if getattr(g, "user", None) is None:
            flash("Please log in to access that page.", "warning")
            return redirect(url_for("auth.login", next=request.path))

        return view(*args, **kwargs)

    return wrapped_view
''',

    "app/routes/auth.py": r'''
import re

from flask import (
    Blueprint, render_template, request, redirect,
    url_for, flash, session, g
)
from werkzeug.security import generate_password_hash, check_password_hash
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models import User

auth_bp = Blueprint("auth", __name__)

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if g.user is not None:
        return redirect(url_for("main.dashboard"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        error = None

        if len(username) < 3 or len(username) > 80:
            error = "Username must contain 3 to 80 characters."
        elif not EMAIL_PATTERN.match(email) or len(email) > 150:
            error = "Enter a valid email address."
        elif len(password) < 8:
            error = "Password must contain at least 8 characters."
        elif password != confirm_password:
            error = "Passwords do not match."
        elif User.query.filter_by(username=username).first():
            error = "That username is already registered."
        elif User.query.filter_by(email=email).first():
            error = "That email address is already registered."

        if error is None:
            user = User(
                username=username,
                email=email,
                password_hash=generate_password_hash(password)
            )

            try:
                db.session.add(user)
                db.session.commit()
                flash("Registration successful. Please log in.", "success")
                return redirect(url_for("auth.login"))
            except IntegrityError:
                db.session.rollback()
                error = "Username or email is already in use."

        flash(error, "danger")

    return render_template("register.html")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if g.user is not None:
        return redirect(url_for("main.dashboard"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        user = User.query.filter_by(email=email).first()

        if user is None or not check_password_hash(
            user.password_hash, password
        ):
            flash("Incorrect email or password.", "danger")
        else:
            session.clear()
            session["user_id"] = user.id

            flash(f"Welcome back, {user.username}.", "success")

            # Only allow local relative destinations.
            next_url = request.args.get("next", "")
            if next_url.startswith("/") and not next_url.startswith("//"):
                return redirect(next_url)

            return redirect(url_for("main.dashboard"))

    return render_template("login.html")


@auth_bp.post("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("main.index"))
''',

    "app/routes/main.py": r'''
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

            {% if current_user %}
                <a href="{{ url_for('main.dashboard') }}">Dashboard</a>
                <span class="nav-user">{{ current_user.username }}</span>
                <form method="POST" action="{{ url_for('auth.logout') }}"
                      class="nav-form">
                    <input type="hidden" name="csrf_token"
                           value="{{ csrf_token() }}">
                    <button class="nav-button" type="submit">Logout</button>
                </form>
            {% else %}
                <a href="{{ url_for('auth.login') }}">Login</a>
                <a href="{{ url_for('auth.register') }}">Register</a>
            {% endif %}
        </nav>
    </header>

    <main class="container">
        {% with messages = get_flashed_messages(with_categories=true) %}
            {% for category, message in messages %}
                <div class="flash {{ category }}">{{ message }}</div>
            {% endfor %}
        {% endwith %}

        {% block content %}{% endblock %}
    </main>

    <footer>
        Vitamin Deficiency Detection Using Deep Learning and Explainable AI
        <p>Experimental academic project. Not a medical diagnostic service.</p>
    </footer>
</body>
</html>
''',

    "app/templates/register.html": r'''
{% extends "base.html" %}

{% block title %}Register | VitaScan AI{% endblock %}

{% block content %}
<section class="auth-wrapper">
    <div class="auth-card">
        <p class="eyebrow">CREATE YOUR ACCOUNT</p>
        <h1>Register</h1>
        <p class="muted">Create an account to access your research dashboard.</p>

        <form method="POST">
            <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">

            <label for="username">Username</label>
            <input id="username" name="username" type="text"
                   minlength="3" maxlength="80" required
                   autocomplete="username">

            <label for="email">Email address</label>
            <input id="email" name="email" type="email"
                   maxlength="150" required autocomplete="email">

            <label for="password">Password</label>
            <input id="password" name="password" type="password"
                   minlength="8" required autocomplete="new-password">

            <label for="confirm_password">Confirm password</label>
            <input id="confirm_password" name="confirm_password"
                   type="password" minlength="8" required
                   autocomplete="new-password">

            <button class="primary-button full-width" type="submit">
                Create Account
            </button>
        </form>

        <p class="auth-footer">
            Already registered?
            <a href="{{ url_for('auth.login') }}">Log in</a>
        </p>
    </div>
</section>
{% endblock %}
''',

    "app/templates/login.html": r'''
{% extends "base.html" %}

{% block title %}Login | VitaScan AI{% endblock %}

{% block content %}
<section class="auth-wrapper">
    <div class="auth-card">
        <p class="eyebrow">WELCOME BACK</p>
        <h1>Login</h1>
        <p class="muted">Sign in to access your dashboard.</p>

        <form method="POST">
            <input type="hidden" name="csrf_token" value="{{ csrf_token() }}">

            <label for="email">Email address</label>
            <input id="email" name="email" type="email"
                   required autocomplete="email">

            <label for="password">Password</label>
            <input id="password" name="password" type="password"
                   required autocomplete="current-password">

            <button class="primary-button full-width" type="submit">
                Login
            </button>
        </form>

        <p class="auth-footer">
            New user?
            <a href="{{ url_for('auth.register') }}">Create an account</a>
        </p>
    </div>
</section>
{% endblock %}
''',

    "app/templates/dashboard.html": r'''
{% extends "base.html" %}

{% block title %}Dashboard | VitaScan AI{% endblock %}

{% block content %}
<section class="page-heading">
    <p class="eyebrow">YOUR WORKSPACE</p>
    <h1>Welcome, {{ current_user.username }}</h1>
    <p>You are successfully logged in.</p>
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

* { box-sizing: border-box; }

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

.brand span { color: var(--blue); }

nav {
    display: flex;
    align-items: center;
    gap: 20px;
}

nav a, .nav-user {
    color: var(--text);
    text-decoration: none;
    font-size: 14px;
}

.nav-user { color: var(--blue); font-weight: bold; }

.nav-form { margin: 0; }

.nav-button {
    border: 0;
    background: transparent;
    color: var(--blue);
    cursor: pointer;
    font-size: 14px;
}

.container {
    width: min(1100px, 90%);
    margin: 0 auto;
    min-height: 75vh;
}

.hero { padding: 100px 20px 75px; text-align: center; }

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

h1 span { color: var(--blue); }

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
    border: 0;
    border-radius: 8px;
    text-decoration: none;
    font-weight: bold;
    cursor: pointer;
}

.full-width { width: 100%; margin-top: 20px; }

.notice, .feature-card, .auth-card {
    background: white;
    padding: 24px;
    border: 1px solid var(--border);
    border-radius: 12px;
}

.notice { margin: 0 auto 50px; max-width: 850px; }

.notice p, .feature-card p, .muted {
    color: var(--muted);
    line-height: 1.6;
}

.page-heading { padding: 55px 0 25px; }
.page-heading h1 { font-size: 36px; }

.card-grid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 20px;
    padding-bottom: 50px;
}

.feature-card h2 { color: var(--navy); font-size: 20px; }
.status { color: var(--blue); font-size: 12px; font-weight: bold; }

.auth-wrapper {
    display: flex;
    justify-content: center;
    padding: 55px 0;
}

.auth-card { width: min(450px, 100%); }
.auth-card h1 { font-size: 36px; }

.auth-card label {
    display: block;
    margin: 17px 0 7px;
    font-weight: bold;
    font-size: 14px;
}

.auth-card input {
    width: 100%;
    padding: 12px;
    border: 1px solid var(--border);
    border-radius: 7px;
    font-size: 15px;
}

.auth-footer { margin-top: 22px; text-align: center; }
.auth-footer a { color: var(--blue); }

.flash {
    padding: 13px 16px;
    margin: 18px 0;
    border-radius: 8px;
    background: #e2e8f0;
}

.flash.success { background: #dcfce7; color: #166534; }
.flash.danger { background: #fee2e2; color: #991b1b; }
.flash.warning { background: #fef3c7; color: #92400e; }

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
    nav { gap: 12px; flex-wrap: wrap; }
    .card-grid { grid-template-columns: 1fr; }
    .hero { padding-top: 65px; }
}
'''
}


def main():
    backup_dir = ROOT / "backups" / "before_authentication"

    for relative_path, content in FILES.items():
        path = ROOT / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)

        if path.exists():
            backup_path = backup_dir / relative_path
            backup_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, backup_path)
            print("BACKUP:", relative_path)

        path.write_text(content.lstrip(), encoding="utf-8")
        print("UPDATED:", relative_path)

    print("\nAUTHENTICATION FILES CREATED.")
    print("Existing app.db and user data were not deleted.")
    print("Backups saved in:", backup_dir)


if __name__ == "__main__":
    main()
