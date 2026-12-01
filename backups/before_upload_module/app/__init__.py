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
