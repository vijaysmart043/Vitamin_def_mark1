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
