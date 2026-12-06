from datetime import datetime, timezone
import json
import re

from sqlalchemy import Index, event, inspect as sa_inspect, text
from sqlalchemy.orm import validates

from app.extensions import db
from reference_evidence_validation import (
    REFERENCE_EVIDENCE_DECISIONS,
    REFERENCE_EVIDENCE_TYPES,
    MAX_REFERENCE_EVIDENCE_DOCUMENT_BYTES,
    REFERENCE_EVIDENCE_DOCUMENT_FORMATS,
    canonical_evidence_snapshot,
    evidence_material_is_reviewable,
    evidence_rationale_is_valid,
    evidence_snapshot_is_reviewable,
    evidence_snapshot_sha256,
)


def utc_now():
    return datetime.now(timezone.utc)


REFERENCE_BODY_AREAS = frozenset({
    "skin",
    "eyes",
    "tongue",
    "lips",
    "nails",
})
REFERENCE_SEARCH_STATUSES = frozenset({
    "PENDING_REFERENCE_REVIEW",
    "REFERENCE_ELIGIBLE",
    "REFERENCE_REJECTED",
    "REFERENCE_EXCLUDED",
    "DUPLICATE_CONFLICT",
})
PENDING_REFERENCE_REVIEW = "PENDING_REFERENCE_REVIEW"
REFERENCE_ELIGIBLE = "REFERENCE_ELIGIBLE"
SUPPORTED_REFERENCE_IMAGE_FORMATS = frozenset({"JPEG", "PNG", "WEBP"})
_SHA256_PATTERN = re.compile(r"[0-9a-fA-F]{64}\Z")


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


class DatasetReferenceAsset(db.Model):
    __tablename__ = "dataset_reference_asset"
    __table_args__ = (
        db.UniqueConstraint(
            "sha256",
            name="uq_dataset_reference_asset_sha256",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    source_name = db.Column(db.String(200))
    source_url = db.Column(db.String(500))
    source_identifier = db.Column(db.String(200))
    original_source_path = db.Column(db.String(1000))
    source_label_unverified = db.Column(db.String(200))
    stored_image_path = db.Column(db.String(500))
    filename_extension = db.Column(db.String(20))
    detected_format = db.Column(db.String(20))
    provenance_json = db.Column(db.Text)
    sha256 = db.Column(db.String(64), nullable=False)
    body_area = db.Column(db.String(20))
    reference_search_status = db.Column(
        db.String(40),
        nullable=False,
        default="PENDING_REFERENCE_REVIEW",
        server_default="PENDING_REFERENCE_REVIEW",
        index=True,
    )
    exclusion_reason = db.Column(db.Text)
    licence = db.Column(db.String(150))
    rights_evidence_reference = db.Column(db.String(500))
    reviewed_by_user_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
    )
    reviewed_at = db.Column(db.DateTime(timezone=True))
    created_at = db.Column(db.DateTime(timezone=True), default=utc_now)

    @validates("body_area")
    def validate_body_area(self, key, value):
        if value is None:
            return None
        if not isinstance(value, str):
            raise ValueError("Body area must be a supported area.")

        normalized = value.strip().lower()
        if normalized not in REFERENCE_BODY_AREAS:
            raise ValueError("Body area must be a supported area.")
        return normalized

    @validates("reference_search_status")
    def validate_reference_search_status(self, key, value):
        if (
            not isinstance(value, str)
            or value not in REFERENCE_SEARCH_STATUSES
        ):
            raise ValueError("Unknown reference search status.")
        return value

    @validates("sha256")
    def validate_sha256(self, key, value):
        if not isinstance(value, str) or _SHA256_PATTERN.fullmatch(value) is None:
            raise ValueError("SHA-256 must contain exactly 64 hexadecimal characters.")
        return value.lower()


@event.listens_for(DatasetReferenceAsset, "before_insert")
@event.listens_for(DatasetReferenceAsset, "before_update")
def _validate_dataset_reference_asset(mapper, connection, asset):
    status = asset.reference_search_status or PENDING_REFERENCE_REVIEW
    if status not in REFERENCE_SEARCH_STATUSES:
        raise ValueError("Unknown reference search status.")

    if asset.body_area is not None and asset.body_area not in REFERENCE_BODY_AREAS:
        raise ValueError("Body area must be a supported area.")

    if (
        not isinstance(asset.sha256, str)
        or _SHA256_PATTERN.fullmatch(asset.sha256) is None
    ):
        raise ValueError("SHA-256 must contain exactly 64 hexadecimal characters.")

    if status != REFERENCE_ELIGIBLE:
        return

    if not str(asset.source_name or "").strip():
        raise ValueError("Reference eligibility requires source attribution.")
    if not str(asset.source_url or "").strip():
        raise ValueError("Reference eligibility requires a source URL.")
    if not str(asset.source_identifier or "").strip():
        raise ValueError("Reference eligibility requires a source identifier.")
    if not str(asset.original_source_path or "").strip():
        raise ValueError("Reference eligibility requires the original source path.")
    if not str(asset.stored_image_path or "").strip():
        raise ValueError("Reference eligibility requires a stored image.")
    if asset.detected_format not in SUPPORTED_REFERENCE_IMAGE_FORMATS:
        raise ValueError("Reference eligibility requires a supported image format.")
    if not str(asset.provenance_json or "").strip():
        raise ValueError("Reference eligibility requires provenance metadata.")
    if not str(asset.licence or "").strip():
        raise ValueError("Reference eligibility requires a licence.")
    if not str(asset.rights_evidence_reference or "").strip():
        raise ValueError("Reference eligibility requires rights evidence.")
    if asset.body_area not in REFERENCE_BODY_AREAS:
        raise ValueError("Reference eligibility requires a valid body area.")
    if asset.reviewed_by_user_id is None or asset.reviewed_at is None:
        raise ValueError("Reference eligibility requires reviewer approval.")
    reviewer_role = connection.execute(
        User.__table__.select()
        .with_only_columns(User.role)
        .where(User.id == asset.reviewed_by_user_id)
    ).scalar_one_or_none()
    if reviewer_role != "admin":
        raise ValueError("Reference eligibility requires an admin reviewer.")

    for evidence_type in REFERENCE_EVIDENCE_TYPES:
        evidence_documents = connection.execute(
            DatasetReferenceEvidenceDocument.__table__.select()
            .where(
                DatasetReferenceEvidenceDocument.asset_id == asset.id,
                DatasetReferenceEvidenceDocument.evidence_type
                == evidence_type,
                DatasetReferenceEvidenceDocument.is_active.is_(True),
            )
            .order_by(DatasetReferenceEvidenceDocument.sha256.asc())
        ).mappings().all()
        review = connection.execute(
            DatasetReferenceEvidenceReview.__table__.select()
            .where(
                DatasetReferenceEvidenceReview.asset_id == asset.id,
                DatasetReferenceEvidenceReview.evidence_type == evidence_type,
            )
            .order_by(DatasetReferenceEvidenceReview.id.desc())
            .limit(1)
        ).mappings().first()
        if review is None or review["decision"] != "VERIFIED":
            raise ValueError(
                "Reference eligibility requires verified {} evidence.".format(
                    evidence_type.lower().replace("_", " ")
                )
            )

        current_snapshot = canonical_evidence_snapshot(
            asset,
            evidence_type,
            [
                document["sha256"]
                for document in evidence_documents
            ],
        )
        for document in evidence_documents:
            uploader_role = connection.execute(
                User.__table__.select()
                .with_only_columns(User.role)
                .where(
                    User.id == document["uploaded_by_user_id"],
                )
            ).scalar_one_or_none()
            if uploader_role != "admin":
                raise ValueError(
                    "Reference evidence documents require an admin uploader."
                )
        if (
            review["reviewer_user_id"] is None
            or review["reviewed_at"] is None
            or review["evidence_snapshot_json"] != current_snapshot
            or review["evidence_snapshot_sha256"]
            != evidence_snapshot_sha256(current_snapshot)
            or not evidence_material_is_reviewable(
                asset,
                evidence_type,
                [document["sha256"] for document in evidence_documents],
            )
            or not evidence_rationale_is_valid(
                evidence_type,
                review["decision"],
                review["rationale"],
            )
        ):
            raise ValueError(
                "Reference eligibility requires current, reviewable {} evidence."
                .format(evidence_type.lower().replace("_", " "))
            )

        evidence_reviewer_role = connection.execute(
            User.__table__.select()
            .with_only_columns(User.role)
            .where(User.id == review["reviewer_user_id"])
        ).scalar_one_or_none()
        if evidence_reviewer_role != "admin":
            raise ValueError(
                "Reference evidence reviews require an admin reviewer."
            )

class DatasetReferenceReview(db.Model):
    __tablename__ = "dataset_reference_review"

    id = db.Column(db.Integer, primary_key=True)
    asset_id = db.Column(
        db.Integer,
        db.ForeignKey("dataset_reference_asset.id"),
        nullable=False,
        index=True,
    )
    reviewer_user_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False,
    )
    previous_status = db.Column(db.String(40), nullable=False)
    new_status = db.Column(db.String(40), nullable=False)
    reason = db.Column(db.Text, nullable=False)
    body_area = db.Column(db.String(20))
    licence = db.Column(db.String(150))
    rights_evidence_reference = db.Column(db.String(500))
    reviewed_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )


class DatasetReferenceEvidenceReview(db.Model):
    __tablename__ = "dataset_reference_evidence_review"

    id = db.Column(db.Integer, primary_key=True)
    asset_id = db.Column(
        db.Integer,
        db.ForeignKey("dataset_reference_asset.id"),
        nullable=False,
        index=True,
    )
    evidence_type = db.Column(db.String(20), nullable=False)
    decision = db.Column(db.String(20), nullable=False)
    evidence_snapshot_json = db.Column(db.Text, nullable=False)
    evidence_snapshot_sha256 = db.Column(db.String(64), nullable=False)
    rationale = db.Column(db.Text, nullable=False)
    reviewer_user_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False,
    )
    reviewed_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    asset = db.relationship("DatasetReferenceAsset")
    reviewer = db.relationship("User")

    @validates("evidence_type")
    def validate_evidence_type(self, key, value):
        if value not in REFERENCE_EVIDENCE_TYPES:
            raise ValueError("Unknown reference evidence type.")
        return value

    @validates("decision")
    def validate_decision(self, key, value):
        if value not in REFERENCE_EVIDENCE_DECISIONS:
            raise ValueError("Unknown reference evidence decision.")
        return value


class DatasetReferenceEvidenceDocument(db.Model):
    __tablename__ = "dataset_reference_evidence_document"
    __table_args__ = (
        Index(
            "uq_reference_evidence_document_active_domain",
            "asset_id",
            "evidence_type",
            unique=True,
            sqlite_where=text("is_active = 1"),
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    asset_id = db.Column(
        db.Integer,
        db.ForeignKey("dataset_reference_asset.id"),
        nullable=False,
        index=True,
    )
    evidence_type = db.Column(db.String(20), nullable=False)
    original_filename = db.Column(db.String(255), nullable=False)
    stored_filename = db.Column(db.String(80), nullable=False, unique=True)
    storage_key = db.Column(db.String(500), nullable=False)
    detected_content_type = db.Column(db.String(100), nullable=False)
    file_size = db.Column(db.Integer, nullable=False)
    sha256 = db.Column(db.String(64), nullable=False)
    uploaded_by_user_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
        nullable=False,
    )
    uploaded_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )
    is_active = db.Column(
        db.Boolean,
        nullable=False,
        default=True,
        server_default=db.true(),
    )
    deactivated_at = db.Column(db.DateTime(timezone=True))
    deactivated_by_user_id = db.Column(
        db.Integer,
        db.ForeignKey("user.id"),
    )
    deactivation_reason = db.Column(db.String(20))

    asset = db.relationship("DatasetReferenceAsset")
    uploader = db.relationship("User", foreign_keys=[uploaded_by_user_id])
    deactivated_by = db.relationship(
        "User",
        foreign_keys=[deactivated_by_user_id],
    )

    @validates("evidence_type")
    def validate_evidence_type(self, key, value):
        if value not in REFERENCE_EVIDENCE_TYPES:
            raise ValueError("Unknown reference evidence type.")
        return value


@event.listens_for(DatasetReferenceEvidenceDocument, "before_insert")
def _validate_reference_evidence_document(mapper, connection, document):
    if document.evidence_type not in REFERENCE_EVIDENCE_TYPES:
        raise ValueError("Unknown reference evidence type.")
    if (
        not isinstance(document.sha256, str)
        or _SHA256_PATTERN.fullmatch(document.sha256) is None
    ):
        raise ValueError("Evidence document SHA-256 is invalid.")
    if (
        not isinstance(document.file_size, int)
        or document.file_size <= 0
        or document.file_size > MAX_REFERENCE_EVIDENCE_DOCUMENT_BYTES
    ):
        raise ValueError("Evidence document size is invalid.")
    if document.detected_content_type not in REFERENCE_EVIDENCE_DOCUMENT_FORMATS:
        raise ValueError("Evidence document content type is unsupported.")
    if (
        not isinstance(document.original_filename, str)
        or not document.original_filename.strip()
        or len(document.original_filename) > 255
        or not isinstance(document.stored_filename, str)
        or not document.stored_filename.strip()
        or not isinstance(document.storage_key, str)
        or not document.storage_key.strip()
        or document.is_active is not True
    ):
        raise ValueError("Evidence document metadata is invalid.")

    uploader_role = connection.execute(
        User.__table__.select()
        .with_only_columns(User.role)
        .where(User.id == document.uploaded_by_user_id)
    ).scalar_one_or_none()
    if uploader_role != "admin":
        raise ValueError("Evidence documents require an admin uploader.")

    active_document_id = connection.execute(
        DatasetReferenceEvidenceDocument.__table__.select()
        .with_only_columns(DatasetReferenceEvidenceDocument.id)
        .where(
            DatasetReferenceEvidenceDocument.asset_id == document.asset_id,
            DatasetReferenceEvidenceDocument.evidence_type
            == document.evidence_type,
            DatasetReferenceEvidenceDocument.is_active.is_(True),
        )
        .limit(1)
    ).scalar_one_or_none()
    if active_document_id is not None:
        raise ValueError(
            "Only one active evidence document is allowed per domain."
        )


@event.listens_for(DatasetReferenceEvidenceDocument, "before_update")
def _deactivate_reference_evidence_document(mapper, connection, document):
    state = sa_inspect(document)
    changed = {
        attribute.key
        for attribute in state.attrs
        if attribute.history.has_changes()
    }
    allowed_changes = {
        "is_active",
        "deactivated_at",
        "deactivated_by_user_id",
        "deactivation_reason",
    }
    if (
        document.is_active is not False
        or changed != allowed_changes
        or document.deactivated_at is None
        or document.deactivated_by_user_id is None
        or document.deactivation_reason not in {"REPLACED", "DELETED"}
    ):
        raise ValueError(
            "Evidence document metadata is immutable; deactivate it instead."
        )


@event.listens_for(DatasetReferenceEvidenceDocument, "before_delete")
def _prevent_reference_evidence_document_deletion(
    mapper,
    connection,
    document,
):
    raise ValueError("Evidence document history cannot be deleted.")


@event.listens_for(DatasetReferenceEvidenceReview, "before_insert")
def _validate_reference_evidence_review(mapper, connection, review):
    if review.evidence_type not in REFERENCE_EVIDENCE_TYPES:
        raise ValueError("Unknown reference evidence type.")
    if review.decision not in REFERENCE_EVIDENCE_DECISIONS:
        raise ValueError("Unknown reference evidence decision.")
    if review.reviewed_at is None:
        raise ValueError("Reference evidence review timestamp is required.")
    if not isinstance(review.evidence_snapshot_json, str):
        raise ValueError("Reference evidence snapshot is required.")

    try:
        snapshot = json.loads(review.evidence_snapshot_json)
    except (json.JSONDecodeError, TypeError) as error:
        raise ValueError("Reference evidence snapshot must be valid JSON.") from error
    canonical_snapshot = json.dumps(
        snapshot,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    if canonical_snapshot != review.evidence_snapshot_json:
        raise ValueError("Reference evidence snapshot must be canonical JSON.")
    if (
        not isinstance(review.evidence_snapshot_sha256, str)
        or review.evidence_snapshot_sha256
        != evidence_snapshot_sha256(canonical_snapshot)
    ):
        raise ValueError("Reference evidence snapshot hash is invalid.")
    if review.decision == "VERIFIED" and not evidence_snapshot_is_reviewable(
        review.evidence_type,
        snapshot,
    ):
        raise ValueError(
            "Placeholder or incomplete evidence cannot be verified."
        )
    if not evidence_rationale_is_valid(
        review.evidence_type,
        review.decision,
        review.rationale,
    ):
        raise ValueError("Reference evidence review rationale is invalid.")

    reviewer_role = connection.execute(
        User.__table__.select()
        .with_only_columns(User.role)
        .where(User.id == review.reviewer_user_id)
    ).scalar_one_or_none()
    if reviewer_role != "admin":
        raise ValueError("Reference evidence reviews require an admin reviewer.")


@event.listens_for(DatasetReferenceEvidenceReview, "before_delete")
@event.listens_for(DatasetReferenceEvidenceReview, "before_update")
def _prevent_reference_evidence_review_mutation(mapper, connection, review):
    raise ValueError("Reference evidence review history is append-only.")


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