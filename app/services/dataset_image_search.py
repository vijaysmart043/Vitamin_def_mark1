"""Local, review-gated image matching for research references."""

import hashlib
import json
import math
import re
from functools import lru_cache
from pathlib import Path

from flask import current_app
from PIL import Image

from app.models import (
    DatasetRecord,
    DatasetReferenceAsset,
    DatasetReferenceEvidenceDocument,
    DatasetReferenceEvidenceReview,
    REFERENCE_EVIDENCE_TYPES,
    REFERENCE_ELIGIBLE,
    SUPPORTED_REFERENCE_IMAGE_FORMATS,
)
from app.services.image_preprocessing import (
    MAX_IMAGE_BYTES,
    decode_validated_image,
)
from reference_image_validation import decode_reference_image
from reference_evidence_validation import (
    canonical_evidence_snapshot,
    evidence_material_is_reviewable,
    evidence_rationale_is_valid,
    evidence_snapshot_sha256,
)
from app.services.reference_evidence_documents import (
    verify_evidence_document_integrity,
)


PROJECT_ROOT = Path(__file__).resolve().parents[2]
_SHA256_PATTERN = re.compile(r"[0-9a-f]{64}\Z")
REFERENCE_STATUSES = frozenset({
    "REVIEW_CHECKS_PASSED",
    "APPROVED_FOR_TRAINING",
})
AREA_TERMS = {
    "skin": {"skin"},
    "eyes": {"eye", "eyes"},
    "tongue": {"tongue"},
    "lips": {"lip", "lips"},
    "nails": {"nail", "nails"},
}
DEFAULT_SIMILARITY_THRESHOLD = 0.875
DEFAULT_MAX_RESULTS = 20


def _metadata(record):
    try:
        value = json.loads(record.research_metadata_json or "{}")
    except (json.JSONDecodeError, TypeError):
        return {}
    return value if isinstance(value, dict) else {}


def _safe_reference_path(record):
    raw_path = str(record.image_path or "").strip()
    relative_path = Path(raw_path)
    if (
        not raw_path
        or relative_path.is_absolute()
        or relative_path.drive
        or relative_path.root
        or ".." in relative_path.parts
    ):
        raise ValueError("Reference image path is not a safe project-relative path.")

    project_root = PROJECT_ROOT.resolve(strict=True)
    resolved_path = (project_root / relative_path).resolve(strict=True)
    try:
        resolved_path.relative_to(project_root)
    except ValueError as exc:
        raise ValueError("Reference image path leaves the project root.") from exc

    if not resolved_path.is_file():
        raise ValueError("Reference image is not a regular file.")
    return resolved_path


def _safe_reference_asset_path(asset):
    raw_path = str(asset.stored_image_path or "").strip()
    relative_path = Path(raw_path)
    if (
        not raw_path
        or relative_path.is_absolute()
        or relative_path.drive
        or relative_path.root
        or ".." in relative_path.parts
    ):
        raise ValueError("Reference asset path is not a safe relative path.")

    project_root = PROJECT_ROOT.resolve(strict=True)
    candidate_path = project_root / relative_path
    storage_root = Path(
        current_app.config.get("REFERENCE_ASSET_FOLDER", "")
    ).resolve(strict=True)
    try:
        if storage_root == project_root:
            raise ValueError("Reference asset storage root is not private.")
        storage_root.relative_to(project_root)
        candidate_path.relative_to(storage_root)
        for parent in (candidate_path, *candidate_path.parents):
            if parent == storage_root.parent:
                break
            if parent.is_symlink():
                raise ValueError(
                    "Symbolic-link reference assets are not served."
                )
            if parent == storage_root:
                break
        resolved_path = candidate_path.resolve(strict=True)
        resolved_path.relative_to(storage_root)
    except ValueError as exc:
        raise ValueError(
            "Reference asset path leaves its private storage root."
        ) from exc

    if not resolved_path.is_file():
        raise ValueError("Reference asset is not a regular file.")
    return resolved_path


def _reference_asset_is_eligible(asset, body_area):
    if (
        asset.reference_search_status != REFERENCE_ELIGIBLE
        or asset.body_area != body_area
        or asset.detected_format not in SUPPORTED_REFERENCE_IMAGE_FORMATS
        or not str(asset.source_name or "").strip()
        or not str(asset.source_url or "").strip()
        or not str(asset.source_identifier or "").strip()
        or not str(asset.original_source_path or "").strip()
        or not str(asset.licence or "").strip()
        or not str(asset.rights_evidence_reference or "").strip()
        or not str(asset.provenance_json or "").strip()
        or _SHA256_PATTERN.fullmatch(str(asset.sha256 or "")) is None
        or asset.reviewed_by_user_id is None
        or asset.reviewed_at is None
    ):
        return False
    try:
        provenance = json.loads(asset.provenance_json)
    except (json.JSONDecodeError, TypeError):
        return False
    if not isinstance(provenance, dict):
        return False
    for evidence_type in REFERENCE_EVIDENCE_TYPES:
        evidence_document = DatasetReferenceEvidenceDocument.query.filter_by(
            asset_id=asset.id,
            evidence_type=evidence_type,
            is_active=True,
        ).first()
        review = DatasetReferenceEvidenceReview.query.filter_by(
            asset_id=asset.id,
            evidence_type=evidence_type,
        ).order_by(
            DatasetReferenceEvidenceReview.id.desc(),
        ).first()
        if (
            evidence_document is None
            or review is None
            or review.decision != "VERIFIED"
            or evidence_document.uploader is None
            or evidence_document.uploader.role != "admin"
            or review.reviewer_user_id is None
            or review.reviewer is None
            or review.reviewer.role != "admin"
            or review.reviewed_at is None
            or not evidence_rationale_is_valid(
                evidence_type,
                review.decision,
                review.rationale,
            )
            or not evidence_material_is_reviewable(
                asset,
                evidence_type,
                [evidence_document.sha256],
            )
        ):
            return False

        try:
            verify_evidence_document_integrity(evidence_document)
        except (OSError, RuntimeError, ValueError):
            return False

        current_snapshot = canonical_evidence_snapshot(
            asset,
            evidence_type,
            [evidence_document.sha256],
        )
        if (
            review.evidence_snapshot_json != current_snapshot
            or review.evidence_snapshot_sha256
            != evidence_snapshot_sha256(current_snapshot)
        ):
            return False
    return True


@lru_cache(maxsize=2048)
def _reference_asset_fingerprints_for_file(
    path_string,
    size,
    modified_ns,
    changed_ns,
):
    path = Path(path_string)
    with path.open("rb") as image_file:
        image_bytes = image_file.read(MAX_IMAGE_BYTES + 1)
    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise ValueError("Reference image exceeds the supported size.")
    detected_format, decoded = decode_reference_image(image_bytes)
    return (
        hashlib.sha256(image_bytes).hexdigest(),
        _difference_hash(decoded),
        detected_format,
    )


def _uncached_reference_asset_fingerprints(path):
    with Path(path).open("rb") as image_file:
        image_bytes = image_file.read(MAX_IMAGE_BYTES + 1)
    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise ValueError("Reference image exceeds the supported size.")
    detected_format, decoded = decode_reference_image(image_bytes)
    return (
        hashlib.sha256(image_bytes).hexdigest(),
        _difference_hash(decoded),
        detected_format,
    )


def resolve_eligible_reference_path(record, body_area):
    """Resolve a reviewed reference only after policy and hash verification."""
    if body_area not in AREA_TERMS:
        raise ValueError("Unsupported body area.")

    metadata = _metadata(record)
    if (
        not _reference_review(record, metadata)
        or not _area_matches(record, metadata, body_area)
    ):
        raise ValueError("Dataset record is not an eligible reference.")

    path = _safe_reference_path(record)
    stat = path.stat()
    candidate_sha256, _ = _fingerprints_for_file(
        str(path),
        stat.st_size,
        stat.st_mtime_ns,
        stat.st_ctime_ns,
    )
    expected_sha256 = str(
        metadata.get("expected_sha256") or metadata.get("sha256") or ""
    ).strip().lower()
    if not expected_sha256 or candidate_sha256.lower() != expected_sha256:
        raise ValueError("Reference image hash verification failed.")
    return path


def resolve_eligible_reference_asset_path(asset, body_area):
    """Resolve a private reference asset after status, path, and hash checks."""
    if body_area not in AREA_TERMS:
        raise ValueError("Unsupported body area.")
    if not _reference_asset_is_eligible(asset, body_area):
        raise ValueError("Reference asset is not eligible for visual search.")

    return verify_reference_asset_integrity(asset)


def verify_reference_asset_integrity(asset):
    """Verify a stored reference asset's private path, SHA-256, and format."""
    path = _safe_reference_asset_path(asset)
    digest, _, detected_format = _uncached_reference_asset_fingerprints(path)
    if digest.lower() != str(asset.sha256 or "").lower():
        raise ValueError("Reference asset SHA-256 verification failed.")
    if detected_format != asset.detected_format:
        raise ValueError("Reference asset format does not match its registration.")
    return path


def _difference_hash(image):
    resampling = getattr(Image, "Resampling", Image).BILINEAR
    pixels = image.convert("L").resize((9, 8), resample=resampling)
    result = 0
    for row in range(8):
        for column in range(8):
            result = (result << 1) | int(
                pixels.getpixel((column, row))
                > pixels.getpixel((column + 1, row))
            )
    return result


def _fingerprints(image_bytes):
    decoded = decode_validated_image(image_bytes)
    return hashlib.sha256(image_bytes).hexdigest(), _difference_hash(decoded)


@lru_cache(maxsize=2048)
def _fingerprints_for_file(path_string, size, modified_ns, changed_ns):
    path = Path(path_string)
    with path.open("rb") as image_file:
        image_bytes = image_file.read(MAX_IMAGE_BYTES + 1)
    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise ValueError("Reference image exceeds the supported size.")
    return _fingerprints(image_bytes)


def _area_matches(record, metadata, body_area):
    fields = [
        record.modality or "",
        metadata.get("body_area", ""),
        metadata.get("modality", ""),
    ]
    words = set()
    for value in fields:
        if isinstance(value, str):
            words.update(re.findall(r"[a-z]+", value.lower()))
    return bool(words.intersection(AREA_TERMS[body_area]))


def _reference_review(record, metadata):
    status = str(record.review_status or "").upper()
    if status in {"REJECTED", "TEST_ONLY"}:
        return False
    if status not in REFERENCE_STATUSES:
        return False

    review = metadata.get("admin_review")
    if not isinstance(review, dict):
        return False
    if (
        review.get("clinical_decision") != "ACCEPTED"
        or review.get("rights_decision") != "ACCEPTED"
        or not str(review.get("verified_licence") or "").strip()
        or not str(review.get("rights_evidence_reference") or "").strip()
    ):
        return False
    return True


def _similarity_threshold(value):
    if value is None:
        value = current_app.config.get(
            "DATASET_IMAGE_SEARCH_SIMILARITY_THRESHOLD",
            DEFAULT_SIMILARITY_THRESHOLD,
        )
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("Image similarity threshold must be between 0 and 1.")
    try:
        normalized = float(value)
    except (OverflowError, TypeError, ValueError) as exc:
        raise ValueError(
            "Image similarity threshold must be between 0 and 1."
        ) from exc
    if not math.isfinite(normalized) or not 0 <= normalized <= 1:
        raise ValueError("Image similarity threshold must be between 0 and 1.")
    return normalized


def _reference_result(record, metadata, match_type, similarity, distance):
    review = metadata.get("admin_review", {})
    return {
        "reference_kind": "DATASET_RECORD",
        "record_id": record.id,
        "image_id": record.image_id,
        "source_identifier": record.image_id,
        "source_name": record.source_name or "Source not recorded",
        "source_url": record.source_url or "",
        "filename_extension": Path(record.image_path or "").suffix.lower(),
        "image_format": str(
            metadata.get("detected_format")
            or metadata.get("image_format")
            or ""
        ).upper(),
        "source_label_unverified": str(
            metadata.get("source_label_unverified") or ""
        ),
        "licence": (
            review.get("verified_licence")
            or record.licence
            or "Licence not recorded"
        ),
        "verification_status": record.review_status,
        "training_approval_status": (
            "APPROVED" if record.training_approved else "NOT APPROVED"
        ),
        "match_type": match_type,
        "perceptual_similarity": similarity,
        "hamming_distance": distance,
    }


def _reference_asset_result(asset, match_type, similarity, distance):
    return {
        "reference_kind": "REFERENCE_ASSET",
        "record_id": asset.id,
        "asset_id": asset.id,
        "image_id": "reference-asset-{}".format(asset.id),
        "source_identifier": asset.source_identifier,
        "source_name": asset.source_name,
        "source_url": asset.source_url,
        "source_label_unverified": asset.source_label_unverified or "",
        "filename_extension": asset.filename_extension or "",
        "image_format": asset.detected_format,
        "licence": asset.licence,
        "verification_status": asset.reference_search_status,
        "training_approval_status": None,
        "match_type": match_type,
        "perceptual_similarity": similarity,
        "hamming_distance": distance,
    }


def search_dataset_images(
    image_bytes,
    body_area,
    similarity_threshold=None,
):
    """Return exact and visually similar eligible local references.

    Dataset target labels and filesystem paths are intentionally excluded from
    the result so a visual match cannot be presented as a diagnosis.
    """
    if body_area not in AREA_TERMS:
        raise ValueError("Unsupported body area.")

    threshold = _similarity_threshold(similarity_threshold)
    query_sha256, query_hash = _fingerprints(image_bytes)
    exact_matches = []
    similar_matches = []
    scanned = 0
    max_results = current_app.config.get(
        "DATASET_IMAGE_SEARCH_MAX_RESULTS",
        DEFAULT_MAX_RESULTS,
    )
    if (
        not isinstance(max_results, int)
        or isinstance(max_results, bool)
        or max_results < 1
    ):
        raise ValueError("Maximum image search results must be a positive integer.")

    records = DatasetRecord.query.order_by(DatasetRecord.id.asc()).all()
    for record in records:
        metadata = _metadata(record)
        if (
            not _reference_review(record, metadata)
            or not _area_matches(record, metadata, body_area)
        ):
            continue

        try:
            path = _safe_reference_path(record)
            stat = path.stat()
            candidate_sha256, candidate_hash = _fingerprints_for_file(
                str(path),
                stat.st_size,
                stat.st_mtime_ns,
                stat.st_ctime_ns,
            )
        except (OSError, RuntimeError, ValueError) as exc:
            current_app.logger.warning(
                "Skipping dataset reference %s (%s).",
                record.id,
                type(exc).__name__,
            )
            continue

        scanned += 1
        expected_sha256 = str(
            metadata.get("expected_sha256") or metadata.get("sha256") or ""
        ).strip().lower()
        if (
            not expected_sha256
            or candidate_sha256.lower() != expected_sha256
        ):
            current_app.logger.warning(
                "Skipping dataset reference %s with an unverified image hash.",
                record.id,
            )
            continue

        if candidate_sha256 == query_sha256:
            exact_matches.append(
                _reference_result(
                    record,
                    metadata,
                    "EXACT_MATCH",
                    1.0,
                    0,
                )
            )
            continue

        distance = bin(query_hash ^ candidate_hash).count("1")
        similarity = 1.0 - distance / 64.0
        if similarity >= threshold:
            similar_matches.append(
                _reference_result(
                    record,
                    metadata,
                    "VISUALLY_SIMILAR",
                    similarity,
                    distance,
                )
            )

    reference_assets = DatasetReferenceAsset.query.filter_by(
        reference_search_status=REFERENCE_ELIGIBLE,
        body_area=body_area,
    ).order_by(DatasetReferenceAsset.id.asc()).all()
    for asset in reference_assets:
        if not _reference_asset_is_eligible(asset, body_area):
            continue
        try:
            path = _safe_reference_asset_path(asset)
            stat = path.stat()
            candidate_sha256, candidate_hash, detected_format = (
                _reference_asset_fingerprints_for_file(
                    str(path),
                    stat.st_size,
                    stat.st_mtime_ns,
                    stat.st_ctime_ns,
                )
            )
        except (OSError, RuntimeError, ValueError) as exc:
            current_app.logger.warning(
                "Skipping reference asset %s (%s).",
                asset.id,
                type(exc).__name__,
            )
            continue

        if (
            candidate_sha256.lower() != str(asset.sha256 or "").lower()
            or detected_format != asset.detected_format
        ):
            current_app.logger.warning(
                "Skipping reference asset %s with mismatched integrity metadata.",
                asset.id,
            )
            continue

        scanned += 1
        if candidate_sha256 == query_sha256:
            exact_matches.append(
                _reference_asset_result(
                    asset,
                    "EXACT_MATCH",
                    1.0,
                    0,
                )
            )
            continue

        distance = bin(query_hash ^ candidate_hash).count("1")
        similarity = 1.0 - distance / 64.0
        if similarity >= threshold:
            similar_matches.append(
                _reference_asset_result(
                    asset,
                    "VISUALLY_SIMILAR",
                    similarity,
                    distance,
                )
            )

    similar_matches.sort(
        key=lambda item: (-item["perceptual_similarity"], item["record_id"])
    )
    return {
        "exact_matches": exact_matches[:max_results],
        "similar_matches": similar_matches[:max_results],
        "similarity_threshold": threshold,
        "references_scanned": scanned,
    }


def clear_dataset_image_search_cache():
    """Clear cached local reference fingerprints, primarily for tests."""
    _fingerprints_for_file.cache_clear()
    _reference_asset_fingerprints_for_file.cache_clear()
