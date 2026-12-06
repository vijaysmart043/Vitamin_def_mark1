
from pathlib import Path

from flask import Flask
from flask_wtf.csrf import CSRFProtect
from sqlalchemy import inspect
from sqlalchemy.exc import SQLAlchemyError

from config import Config
from app.extensions import db

csrf = CSRFProtect()


def _ensure_prediction_body_area_column():
    table_name = "prediction_artifact"
    column_name = "body_area"
    inspector = inspect(db.engine)
    if not inspector.has_table(table_name):
        return

    columns = {
        column["name"]
        for column in inspector.get_columns(table_name)
    }
    if column_name in columns:
        return

    preparer = db.engine.dialect.identifier_preparer
    table_sql = preparer.quote(table_name)
    column_sql = preparer.quote(column_name)
    statement = (
        "ALTER TABLE {} ADD COLUMN {} VARCHAR(20)".format(
            table_sql,
            column_sql,
        )
    )

    try:
        with db.engine.begin() as connection:
            connection_columns = {
                column["name"]
                for column in inspect(connection).get_columns(table_name)
            }
            if column_name not in connection_columns:
                connection.exec_driver_sql(statement)
    except SQLAlchemyError:
        refreshed_columns = {
            column["name"]
            for column in inspect(db.engine).get_columns(table_name)
        }
        if column_name not in refreshed_columns:
            raise


def _ensure_upload_body_area_column():
    table_name = "upload_record"
    column_name = "body_area"
    inspector = inspect(db.engine)
    if not inspector.has_table(table_name):
        return

    columns = {
        column["name"]
        for column in inspector.get_columns(table_name)
    }
    if column_name in columns:
        return

    preparer = db.engine.dialect.identifier_preparer
    table_sql = preparer.quote(table_name)
    column_sql = preparer.quote(column_name)
    statement = "ALTER TABLE {} ADD COLUMN {} VARCHAR(20)".format(
        table_sql,
        column_sql,
    )

    try:
        with db.engine.begin() as connection:
            connection_columns = {
                column["name"]
                for column in inspect(connection).get_columns(table_name)
            }
            if column_name not in connection_columns:
                connection.exec_driver_sql(statement)
    except SQLAlchemyError:
        refreshed_columns = {
            column["name"]
            for column in inspect(db.engine).get_columns(table_name)
        }
        if column_name not in refreshed_columns:
            raise


def _ensure_reference_asset_schema(app):
    table_name = "dataset_reference_asset"
    inspector = inspect(db.engine)
    if not inspector.has_table(table_name):
        return

    column_definitions = {
        "filename_extension": "VARCHAR(20)",
        "detected_format": "VARCHAR(20)",
        "provenance_json": "TEXT",
    }
    columns = {
        column["name"]
        for column in inspector.get_columns(table_name)
    }
    preparer = db.engine.dialect.identifier_preparer
    table_sql = preparer.quote(table_name)

    with db.engine.begin() as connection:
        for column_name, column_type in column_definitions.items():
            if column_name in columns:
                continue
            column_sql = preparer.quote(column_name)
            connection.exec_driver_sql(
                "ALTER TABLE {} ADD COLUMN {} {}".format(
                    table_sql,
                    column_sql,
                    column_type,
                )
            )

        connection_inspector = inspect(connection)
        unique_indexes = {
            index["name"]
            for index in connection_inspector.get_indexes(table_name)
            if index.get("unique")
        }
        unique_constraints = {
            constraint.get("name")
            for constraint in connection_inspector.get_unique_constraints(
                table_name
            )
        }
        index_name = "uq_dataset_reference_asset_sha256"
        if index_name in unique_indexes or index_name in unique_constraints:
            return

        duplicate = connection.exec_driver_sql(
            "SELECT sha256 FROM {} GROUP BY sha256 "
            "HAVING COUNT(*) > 1 LIMIT 1".format(table_sql)
        ).first()
        if duplicate:
            app.logger.error(
                "Reference asset SHA-256 uniqueness migration is blocked "
                "because duplicate records require manual review."
            )
            return

        index_sql = preparer.quote(index_name)
        sha_sql = preparer.quote("sha256")
        connection.exec_driver_sql(
            "CREATE UNIQUE INDEX {} ON {} ({})".format(
                index_sql,
                table_sql,
                sha_sql,
            )
        )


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
    app.config["REFERENCE_ASSET_FOLDER"] = str(
        Path(
            app.config.get("REFERENCE_ASSET_FOLDER")
            or (Path(app.instance_path) / "reference_assets")
        )
    )
    app.config["REFERENCE_EVIDENCE_FOLDER"] = str(
        Path(
            app.config.get("REFERENCE_EVIDENCE_FOLDER")
            or (Path(app.instance_path) / "reference_evidence")
        )
    )

    db.init_app(app)
    csrf.init_app(app)

    from app.routes.main import main_bp
    from app.routes.auth import auth_bp
    from app.routes.uploads import uploads_bp
    from app.routes.predictions import predictions_bp
    from app.routes.history import history_bp
    from app.routes.evaluation import evaluation_bp
    from app.routes.dataset import dataset_bp
    from app.routes.image_analysis import image_analysis_bp
    from app.routes.reference_library import reference_library_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(uploads_bp)
    app.register_blueprint(predictions_bp)
    app.register_blueprint(history_bp)
    app.register_blueprint(evaluation_bp)
    app.register_blueprint(dataset_bp)
    app.register_blueprint(image_analysis_bp)
    app.register_blueprint(reference_library_bp)

    from app.auth_helpers import load_logged_in_user, inject_user

    app.before_request(load_logged_in_user)
    app.context_processor(inject_user)

    with app.app_context():
        from app import models
        db.create_all()
        _ensure_prediction_body_area_column()
        _ensure_upload_body_area_column()
        _ensure_reference_asset_schema(app)

    return app
