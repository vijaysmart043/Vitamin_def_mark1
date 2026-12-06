from datetime import datetime, timezone

from app.extensions import db


def utc_now():
    return datetime.now(timezone.utc)


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)

    # customer = normal account; admin = administrator
    role = db.Column(
        db.String(20),
        nullable=False,
        default="customer",
        server_default="customer"
    )

    created_at = db.Column(db.DateTime(timezone=True), default=utc_now)



class DatasetRecord(db.Model):
    id = db.Column(db.Integer, primary_key=True)

    image_id = db.Column(
        db.String(100),
        unique=True,
        nullable=False
    )
    image_path = db.Column(db.String(500), nullable=False)
    target_class = db.Column(db.String(100), nullable=False)

    source_name = db.Column(db.String(200))
    source_url = db.Column(db.String(500))
    patient_group = db.Column(db.String(150))
    modality = db.Column(db.String(100))
    licence = db.Column(db.String(150))

    review_status = db.Column(
        db.String(50),
        default="PENDING"
    )
    training_approved = db.Column(
        db.Boolean,
        default=False
    )

    # Preserves the complete original research-manifest row.
    research_metadata_json = db.Column(db.Text)

    created_at = db.Column(
        db.DateTime(timezone=True),
        default=utc_now
    )



class Prediction(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    image_path = db.Column(db.String(500))
    predicted_class = db.Column(db.String(100))
    confidence = db.Column(db.Float)
    model_name = db.Column(db.String(100))
    result_status = db.Column(db.String(50), default="EXPERIMENTAL")

    created_at = db.Column(db.DateTime(timezone=True), default=utc_now)

    research_artifact = db.relationship(
        "PredictionArtifact",
        back_populates="prediction",
        uselist=False,
        cascade="all, delete-orphan",
    )


class UploadRecord(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False
    )
    original_filename = db.Column(db.String(255), nullable=False)
    stored_filename = db.Column(db.String(100), unique=True, nullable=False)
    file_size = db.Column(db.Integer, nullable=False)
    image_format = db.Column(db.String(20), nullable=False)
    review_status = db.Column(
        db.String(50),
        default="PENDING_REVIEW"
    )
    body_area = db.Column(db.String(20), nullable=True)

    created_at = db.Column(db.DateTime(timezone=True), default=utc_now)


class PredictionArtifact(db.Model):
    """Optional provenance and derived image for a prediction record."""

    id = db.Column(db.Integer, primary_key=True)
    prediction_id = db.Column(
        db.Integer,
        db.ForeignKey("prediction.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    upload_id = db.Column(
        db.Integer,
        db.ForeignKey("upload_record.id", ondelete="SET NULL"),
        nullable=True,
    )
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False,
    )
    body_area = db.Column(db.String(20), nullable=True)
    architecture = db.Column(db.String(50), nullable=False)
    model_sha256 = db.Column(db.String(64), nullable=False)
    preprocessing_version = db.Column(db.String(100), nullable=False)
    training_seed = db.Column(db.Integer, nullable=False)
    output_scores_json = db.Column(db.Text, nullable=False)
    gradcam_filename = db.Column(db.String(100))
    gradcam_status = db.Column(
        db.String(30),
        nullable=False,
        default="UNAVAILABLE",
    )
    created_at = db.Column(db.DateTime(timezone=True), default=utc_now)

    prediction = db.relationship(
        "Prediction",
        back_populates="research_artifact",
    )


class EvaluationRun(db.Model):
    id = db.Column(db.Integer, primary_key=True)

    model_name = db.Column(db.String(150), nullable=False)
    model_version = db.Column(db.String(100))

    accuracy = db.Column(db.Float)
    precision_macro = db.Column(db.Float)
    recall_macro = db.Column(db.Float)
    f1_macro = db.Column(db.Float)

    test_samples = db.Column(db.Integer)
    class_labels_json = db.Column(db.Text)
    confusion_matrix_json = db.Column(db.Text)
    training_history_json = db.Column(db.Text)

    dataset_version = db.Column(db.String(150))
    evaluation_status = db.Column(
        db.String(50),
        nullable=False,
        default="PENDING"
    )

    evaluation_notes = db.Column(db.Text)

    created_at = db.Column(
        db.DateTime(timezone=True),
        default=utc_now
    )