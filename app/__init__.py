
from pathlib import Path

from flask import Flask
from flask_wtf.csrf import CSRFProtect

from config import Config
from app.extensions import db

csrf = CSRFProtect()


def create_app(config_override=None):
    app = Flask(__name__)
    app.config.from_object(Config)

    if config_override:
        app.config.update(config_override)

    upload_folder = Path(
        app.config.get("UPLOAD_FOLDER")
        or (Path(app.instance_path) / "uploads")
    )
    upload_folder.mkdir(parents=True, exist_ok=True)
    app.config["UPLOAD_FOLDER"] = str(upload_folder)

    db.init_app(app)
    csrf.init_app(app)

    from app.routes.main import main_bp
    from app.routes.auth import auth_bp
    from app.routes.uploads import uploads_bp
    from app.routes.predictions import predictions_bp
    from app.routes.history import history_bp
    from app.routes.evaluation import evaluation_bp
    from app.routes.dataset import dataset_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(uploads_bp)
    app.register_blueprint(predictions_bp)
    app.register_blueprint(history_bp)
    app.register_blueprint(evaluation_bp)
    app.register_blueprint(dataset_bp)

    from app.auth_helpers import load_logged_in_user, inject_user

    app.before_request(load_logged_in_user)
    app.context_processor(inject_user)

    with app.app_context():
        from app import models
        db.create_all()

    return app
