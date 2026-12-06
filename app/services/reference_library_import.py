"""Controlled, provenance-first import for reference-only image assets."""

import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
from urllib.parse import urlsplit
import zipfile

from flask import current_app, has_app_context
from sqlalchemy import inspect

from app.extensions import db
from app.models import (
    DatasetReferenceAsset,
    REFERENCE_BODY_AREAS,
)
from reference_image_validation import (
    MAX_REFERENCE_IMAGE_BYTES,
    validate_reference_image,
)
from reference_evidence_validation import contains_placeholder_marker


PROJECT_ROOT = Path(__file__).resolve().parents[2]
_SHA256_PATTERN = re.compile(r"[0-9a-fA-F]{64}\Z")
_DRIVE_PREFIX = re.compile(r"^[A-Za-z]:")
_FORMAT_EXTENSIONS = {
    "JPEG": ".jpg",
    "PNG": ".png",
    "WEBP": ".webp",
}
_REQUIRED_TEXT_FIELDS = (
    "source_name",
    "source_url",
    "source_identifier",
    "original_source_path",
    "licence",
    "rights_evidence_reference",
)


def _safe_relative_path(raw_path):
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise ValueError("Source path is required.")
    if "\\" in raw_path:
        raise ValueError("Source paths must use forward slashes.")
    path = PurePosixPath(raw_path)
    if (
        path.is_absolute()
        or _DRIVE_PREFIX.match(raw_path)
        or ".." in path.parts
        or not path.parts
    ):
        raise ValueError("Source path must remain inside its source root.")
    return path


def _valid_source_url(value):
    try:
        parsed = urlsplit(value)
        valid = (
            parsed.scheme.lower() in {"http", "https"}
            and bool(parsed.hostname)
            and parsed.username is None
            and parsed.password is None
        )
        parsed.port
        return valid
    except ValueError:
        return False


def _read_source_bytes(
    source_type,
    source_path,
    zip_path,
    extracted_root,
):
    relative = _safe_relative_path(source_path)
    if source_type == "KAGGLE_ZIP":
        with zipfile.ZipFile(zip_path, "r") as archive:
            member_name = relative.as_posix()
            info = archive.getinfo(member_name)
            mode = info.external_attr >> 16
            if (
                info.is_dir()
                or stat.S_ISLNK(mode)
                or info.file_size > MAX_REFERENCE_IMAGE_BYTES
            ):
                raise ValueError("ZIP member is unsafe or exceeds the size limit.")
            with archive.open(info, "r") as member:
                data = member.read(MAX_REFERENCE_IMAGE_BYTES + 1)
            if len(data) != info.file_size:
                raise ValueError("ZIP member size does not match its directory entry.")
            return data

    if source_type != "KAGGLE_EXTRACTED":
        raise ValueError("Source type must be KAGGLE_ZIP or KAGGLE_EXTRACTED.")

    root = Path(extracted_root).resolve(strict=True)
    candidate = root.joinpath(*relative.parts)
    for parent in (candidate, *candidate.parents):
        if parent == root.parent:
            break
        if parent.is_symlink():
            raise ValueError("Symbolic-link source paths are not accepted.")
        if parent == root:
            break

    resolved = candidate.resolve(strict=True)
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise ValueError("Source path leaves the extracted dataset root.") from exc
    if not resolved.is_file():
        raise ValueError("Source path is not a regular file.")
    if resolved.stat().st_size > MAX_REFERENCE_IMAGE_BYTES:
        raise ValueError("Source image exceeds the 10 MB limit.")
    with resolved.open("rb") as source_file:
        data = source_file.read(MAX_REFERENCE_IMAGE_BYTES + 1)
    if len(data) > MAX_REFERENCE_IMAGE_BYTES:
        raise ValueError("Source image exceeds the 10 MB limit.")
    return data


def _manifest_entry_result(index, entry, zip_path, extracted_root):
    entry = entry if isinstance(entry, dict) else {}
    result = {
        "index": index,
        "source_type": entry.get("source_type"),
        "source_path": entry.get("source_path"),
        "source_label_unverified": entry.get("source_label_unverified", ""),
        "sha256": "",
        "filename_extension": "",
        "detected_format": "",
        "body_area": entry.get("body_area"),
        "status": "BLOCKED",
        "reason": "",
        "reference_search_status": "PENDING_REFERENCE_REVIEW",
    }

    try:
        if not isinstance(entry, dict):
            raise ValueError("Each manifest asset must be an object.")
        source_type = entry.get("source_type")
        if source_type not in {"KAGGLE_ZIP", "KAGGLE_EXTRACTED"}:
            raise ValueError("Unsupported source type.")

        source_path = entry.get("source_path")
        normalized_path = _safe_relative_path(source_path).as_posix()
        original_path = entry.get("original_source_path")
        if original_path != normalized_path:
            raise ValueError(
                "Original source path must exactly match the scanned source path."
            )

        for field in _REQUIRED_TEXT_FIELDS:
            value = entry.get(field)
            if not isinstance(value, str) or not value.strip():
                raise ValueError("{} is required.".format(field))
        field_limits = {
            "source_name": 200,
            "source_url": 500,
            "source_identifier": 200,
            "original_source_path": 1000,
            "licence": 150,
            "rights_evidence_reference": 500,
        }
        oversized = [
            field
            for field, limit in field_limits.items()
            if len(entry[field]) > limit
        ]
        if oversized:
            raise ValueError(
                "Manifest fields exceed their limits: {}".format(
                    ", ".join(oversized)
                )
            )
        if not _valid_source_url(entry["source_url"].strip()):
            raise ValueError("Source URL must be a valid HTTP or HTTPS URL.")

        label = entry.get("source_label_unverified", "")
        if not isinstance(label, str) or len(label) > 200:
            raise ValueError("Unverified source label must be at most 200 characters.")
        body_area = entry.get("body_area")
        if not isinstance(body_area, str) or body_area.strip().lower() not in REFERENCE_BODY_AREAS:
            raise ValueError(
                "An explicit supported body area is required; folder names are not used."
            )

        expected_sha256 = entry.get("sha256")
        if (
            not isinstance(expected_sha256, str)
            or _SHA256_PATTERN.fullmatch(expected_sha256) is None
        ):
            raise ValueError("Manifest SHA-256 must contain 64 hexadecimal characters.")

        provenance = entry.get("provenance")
        if not isinstance(provenance, dict) or not provenance:
            raise ValueError(
                "A non-empty provenance object is required for review."
            )
        if contains_placeholder_marker(provenance):
            raise ValueError(
                "Placeholder or unverified provenance cannot be imported."
            )

        image_bytes = _read_source_bytes(
            source_type,
            normalized_path,
            zip_path,
            extracted_root,
        )
        detected_format, _, _, integrity_status, integrity_detail = (
            validate_reference_image(image_bytes)
        )
        if integrity_status != "VALID":
            raise ValueError(
                "Image validation failed ({}): {}".format(
                    integrity_status,
                    integrity_detail,
                )
            )

        actual_sha256 = hashlib.sha256(image_bytes).hexdigest()
        if actual_sha256 != expected_sha256.lower():
            raise ValueError("Manifest SHA-256 does not match the source image.")

        result.update({
            "sha256": actual_sha256,
            "filename_extension": PurePosixPath(normalized_path).suffix.lower(),
            "detected_format": detected_format,
            "body_area": body_area.strip().lower(),
            "status": "READY_TO_IMPORT_PENDING_REVIEW",
        })
        result["_entry"] = entry
        result["_image_bytes"] = image_bytes
        result["_provenance"] = provenance
    except (OSError, RuntimeError, ValueError, KeyError, zipfile.BadZipFile) as exc:
        result["reason"] = str(exc)
    return result


def _storage_root():
    raw_root = current_app.config.get("REFERENCE_ASSET_FOLDER")
    if not raw_root:
        raise RuntimeError("Reference asset storage is not configured.")
    root = Path(raw_root).resolve()
    project_root = PROJECT_ROOT.resolve()
    try:
        root.relative_to(project_root)
    except ValueError as exc:
        raise RuntimeError(
            "Reference asset storage must be inside the project root."
        ) from exc
    return project_root, root


def _has_unique_sha256_index():
    inspector = inspect(db.engine)
    index_name = "uq_dataset_reference_asset_sha256"
    indexes = {
        index["name"]
        for index in inspector.get_indexes("dataset_reference_asset")
        if index.get("unique")
    }
    constraints = {
        constraint.get("name")
        for constraint in inspector.get_unique_constraints(
            "dataset_reference_asset"
        )
    }
    return index_name in indexes or index_name in constraints


def import_reference_manifest(
    manifest_path,
    zip_path,
    extracted_root,
    execute=False,
):
    """Validate an explicit manifest; write only when execute=True."""
    manifest_path = Path(manifest_path)
    manifest_bytes = manifest_path.read_bytes()
    manifest = json.loads(manifest_bytes.decode("utf-8"))
    if not isinstance(manifest, dict) or not isinstance(manifest.get("assets"), list):
        raise ValueError("Manifest must contain an assets array.")
    if not manifest["assets"]:
        raise ValueError("Manifest contains no selected reference assets.")
    if len(manifest["assets"]) > 100:
        raise ValueError("A reference import is limited to 100 assets.")

    entries = [
        _manifest_entry_result(index, entry, zip_path, extracted_root)
        for index, entry in enumerate(manifest["assets"], start=1)
    ]
    hashes = {}
    for result in entries:
        if not result["sha256"]:
            continue
        hashes.setdefault(result["sha256"], []).append(result)
    for duplicate_rows in hashes.values():
        if len(duplicate_rows) > 1:
            labels = {
                row["source_label_unverified"].strip().casefold()
                for row in duplicate_rows
                if row["source_label_unverified"].strip()
            }
            reason = (
                "Duplicate SHA-256 has conflicting unverified folder labels."
                if len(labels) > 1
                else "Duplicate SHA-256 occurs more than once in the manifest."
            )
            for result in duplicate_rows:
                result["status"] = "DUPLICATE_IN_MANIFEST"
                result["reason"] = reason

    app_context_available = has_app_context()
    if app_context_available:
        for result in entries:
            if result["status"] != "READY_TO_IMPORT_PENDING_REVIEW":
                continue
            if DatasetReferenceAsset.query.filter_by(
                sha256=result["sha256"]
            ).first():
                result["status"] = "DUPLICATE_ALREADY_REGISTERED"
                result["reason"] = (
                    "A reference asset with this SHA-256 already exists."
                )

    blocked = any(
        result["status"] != "READY_TO_IMPORT_PENDING_REVIEW"
        for result in entries
    )
    report = {
        "report_type": "REFERENCE_LIBRARY_IMPORT",
        "dry_run": not execute,
        "execution_status": "DRY_RUN" if not execute else "BLOCKED_NO_WRITES",
        "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
        "database_duplicate_check": (
            "COMPLETED" if app_context_available else "NOT_PERFORMED"
        ),
        "database_writes": 0,
        "reference_approvals": 0,
        "training_approvals": 0,
        "summary": {
            "assets_requested": len(entries),
            "ready_pending_review": sum(
                result["status"] == "READY_TO_IMPORT_PENDING_REVIEW"
                for result in entries
            ),
            "blocked": sum(result["status"] != "READY_TO_IMPORT_PENDING_REVIEW" for result in entries),
        },
        "records": [
            {key: value for key, value in result.items() if not key.startswith("_")}
            for result in entries
        ],
    }
    if not execute or blocked:
        return report
    if not app_context_available:
        raise RuntimeError("Execution requires an initialized Flask app context.")
    if not _has_unique_sha256_index():
        raise RuntimeError(
            "Reference SHA-256 uniqueness is unavailable; resolve existing "
            "duplicate hashes before importing."
        )

    project_root, storage_root = _storage_root()
    created_files = []
    try:
        for result in entries:
            entry = result["_entry"]
            image_bytes = result["_image_bytes"]
            digest = result["sha256"]
            extension = _FORMAT_EXTENSIONS[result["detected_format"]]
            destination = storage_root / (digest + extension)
            storage_root.mkdir(parents=True, exist_ok=True)

            if destination.exists():
                if destination.is_symlink():
                    raise RuntimeError(
                        "A symbolic link occupies the reference storage path."
                    )
                existing_digest = hashlib.sha256(
                    destination.read_bytes()
                ).hexdigest()
                if existing_digest != digest:
                    raise RuntimeError(
                        "A reference storage path exists with different content."
                    )
            else:
                descriptor = os.open(
                    str(destination),
                    os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                    0o600,
                )
                created_files.append(destination)
                with os.fdopen(descriptor, "wb") as target:
                    target.write(image_bytes)
                    target.flush()
                    os.fsync(target.fileno())

            stored_path = destination.relative_to(project_root).as_posix()
            provenance = {
                "manifest_sha256": report["manifest_sha256"],
                "source_type": entry["source_type"],
                "source_path": entry["source_path"],
                "manifest_provenance": result["_provenance"],
            }
            asset = DatasetReferenceAsset(
                source_name=entry["source_name"].strip(),
                source_url=entry["source_url"].strip(),
                source_identifier=entry["source_identifier"].strip(),
                original_source_path=entry["original_source_path"],
                source_label_unverified=(
                    entry.get("source_label_unverified", "").strip()
                ),
                stored_image_path=stored_path,
                filename_extension=result["filename_extension"],
                detected_format=result["detected_format"],
                provenance_json=json.dumps(
                    provenance,
                    ensure_ascii=False,
                    sort_keys=True,
                ),
                sha256=digest,
                body_area=result["body_area"],
                licence=entry["licence"].strip(),
                rights_evidence_reference=(
                    entry["rights_evidence_reference"].strip()
                ),
            )
            db.session.add(asset)
        db.session.commit()
    except Exception:
        db.session.rollback()
        for created_path in created_files:
            try:
                created_path.unlink()
            except FileNotFoundError:
                pass
        current_app.logger.exception("Reference asset import failed.")
        raise

    report["dry_run"] = False
    report["execution_status"] = "IMPORTED_PENDING_REFERENCE_REVIEW"
    report["database_writes"] = len(entries)
    report["summary"]["imported_pending_review"] = len(entries)
    for result in report["records"]:
        result["status"] = "IMPORTED_PENDING_REFERENCE_REVIEW"
    return report
