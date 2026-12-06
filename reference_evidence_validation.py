"""Validation helpers for human-reviewed reference-asset evidence."""

import hashlib
import json
import re


REFERENCE_BODY_AREAS = frozenset({
    "skin",
    "eyes",
    "tongue",
    "lips",
    "nails",
})
REFERENCE_EVIDENCE_TYPES = (
    "LICENCE",
    "RIGHTS",
    "PROVENANCE",
    "BODY_AREA",
)
REFERENCE_EVIDENCE_DECISIONS = frozenset({"VERIFIED", "REJECTED"})
REFERENCE_EVIDENCE_UNREVIEWED = "UNREVIEWED"
MAX_REFERENCE_EVIDENCE_DOCUMENT_BYTES = 5 * 1024 * 1024
REFERENCE_EVIDENCE_DOCUMENT_FORMATS = frozenset({
    "application/pdf",
    "image/jpeg",
    "image/png",
})

_PLACEHOLDER_PATTERNS = tuple(re.compile(pattern, re.IGNORECASE) for pattern in (
    r"\bplaceholder\b",
    r"\bfixture\b",
    r"\bunverified\b",
    r"\bnot\s+verified\b",
    r"\btest(?:[-_\s]+(?:only|fixture|source|data))\b",
    r"\bexample\b",
    r"\bdummy\b",
    r"\btodo\b",
    r"\btbd\b",
    r"\breplace[\s_-]+with\b",
    r"\bunknown\b",
    r"\bn/?a\b",
))

_SNAPSHOT_FIELDS = {
    "LICENCE": (
        "licence",
        "rights_evidence_reference",
        "source_url",
    ),
    "RIGHTS": (
        "licence",
        "rights_evidence_reference",
        "source_url",
        "source_identifier",
    ),
    "PROVENANCE": (
        "source_name",
        "source_url",
        "source_identifier",
        "original_source_path",
        "provenance",
    ),
    "BODY_AREA": (
        "body_area",
        "sha256",
        "detected_format",
    ),
}


def _contains_placeholder(value):
    if isinstance(value, dict):
        return any(_contains_placeholder(item) for item in value.values())
    if isinstance(value, (list, tuple)):
        return any(_contains_placeholder(item) for item in value)
    if not isinstance(value, str):
        return False
    return any(pattern.search(value) for pattern in _PLACEHOLDER_PATTERNS)


def contains_placeholder_marker(value):
    """Return whether text or nested metadata contains a known placeholder."""
    return _contains_placeholder(value)


def evidence_snapshot_values(
    asset,
    evidence_type,
    evidence_document_hashes=(),
):
    if evidence_type not in _SNAPSHOT_FIELDS:
        raise ValueError("Unknown reference evidence type.")

    values = {}
    for field in _SNAPSHOT_FIELDS[evidence_type]:
        if field == "provenance":
            raw_value = asset.provenance_json or ""
            try:
                values[field] = json.loads(raw_value)
            except (json.JSONDecodeError, TypeError):
                values[field] = raw_value
        else:
            values[field] = getattr(asset, field, None)
    values["evidence_document_hashes"] = sorted(evidence_document_hashes)
    return values


def canonical_evidence_snapshot(
    asset,
    evidence_type,
    evidence_document_hashes=(),
):
    return json.dumps(
        evidence_snapshot_values(
            asset,
            evidence_type,
            evidence_document_hashes,
        ),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def evidence_snapshot_sha256(snapshot_json):
    return hashlib.sha256(snapshot_json.encode("utf-8")).hexdigest()


def evidence_snapshot_is_reviewable(evidence_type, snapshot):
    required_fields = _SNAPSHOT_FIELDS.get(evidence_type)
    if required_fields is None or not isinstance(snapshot, dict):
        return False

    for field in required_fields:
        value = snapshot.get(field)
        if field == "provenance":
            if not isinstance(value, dict) or not value:
                return False
        elif not isinstance(value, str) or not value.strip():
            return False

    document_hashes = snapshot.get("evidence_document_hashes")
    if (
        not isinstance(document_hashes, list)
        or not document_hashes
        or any(
            not isinstance(digest, str)
            or re.fullmatch(r"[0-9a-f]{64}", digest) is None
            for digest in document_hashes
        )
    ):
        return False

    if _contains_placeholder(snapshot):
        return False

    if evidence_type == "BODY_AREA":
        return snapshot.get("body_area") in REFERENCE_BODY_AREAS
    return True


def evidence_material_is_reviewable(
    asset,
    evidence_type,
    evidence_document_hashes=(),
):
    return evidence_snapshot_is_reviewable(
        evidence_type,
        evidence_snapshot_values(
            asset,
            evidence_type,
            evidence_document_hashes,
        ),
    )


def evidence_rationale_is_valid(evidence_type, decision, rationale):
    if (
        evidence_type not in _SNAPSHOT_FIELDS
        or decision not in REFERENCE_EVIDENCE_DECISIONS
        or not isinstance(rationale, str)
        or len(rationale.strip()) < 20
        or len(rationale) > 1000
    ):
        return False

    normalized = rationale.casefold()
    if decision == "VERIFIED" and _contains_placeholder(rationale):
        return False

    if evidence_type == "LICENCE":
        return "licen" in normalized
    if evidence_type == "RIGHTS":
        return "right" in normalized or "permission" in normalized
    if evidence_type == "PROVENANCE":
        return "source" in normalized or "provenance" in normalized
    return (
        ("image" in normalized or "visual" in normalized)
        and any(term in normalized for term in ("inspect", "observ", "review"))
    )
