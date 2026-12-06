"""Private storage and validation for reference-evidence attachments."""

import hashlib
import os
from pathlib import Path, PurePosixPath
import re
import secrets

from flask import current_app

from reference_evidence_validation import (
    MAX_REFERENCE_EVIDENCE_DOCUMENT_BYTES,
    REFERENCE_EVIDENCE_DOCUMENT_FORMATS,
    REFERENCE_EVIDENCE_TYPES,
)
from reference_image_validation import validate_reference_image


_PDF_HEADER = re.compile(rb"%PDF-(?:1\.[0-7]|2\.0)(?:\r|\n)")
_PDF_START_XREF = re.compile(
    rb"startxref\s+(\d+)\s+%%EOF[\x00\x09\x0a\x0c\x0d\x20]*$"
)
_PDF_XREF_OBJECT = re.compile(rb"\d+\s+\d+\s+obj(?:\s|<)")
_RANDOM_FILENAME = re.compile(
    r"[0-9a-f]{48}\.(?:pdf|jpg|jpeg|png)\Z"
)
_EXTENSION_CONTENT_TYPES = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
}
_IMAGE_FORMAT_CONTENT_TYPES = {
    "JPEG": "image/jpeg",
    "PNG": "image/png",
}


def _validate_pdf(data):
    if not _PDF_HEADER.match(data[:16]):
        raise ValueError("Evidence document is not a supported PDF.")

    tail = data[-4096:]
    match = _PDF_START_XREF.search(tail)
    if match is None:
        raise ValueError("PDF is truncated or missing its end-of-file marker.")

    xref_offset = int(match.group(1))
    if xref_offset >= len(data):
        raise ValueError("PDF cross-reference offset is outside the file.")
    xref_section = data[xref_offset:xref_offset + 64].lstrip()
    if (
        not xref_section.startswith(b"xref")
        and _PDF_XREF_OBJECT.match(xref_section) is None
    ):
        raise ValueError("PDF cross-reference section is invalid.")


def validate_evidence_document(original_filename, data):
    """Validate extension, detected content, size, structure, and hash."""
    if (
        not isinstance(original_filename, str)
        or not original_filename
        or len(original_filename) > 255
        or "/" in original_filename
        or "\\" in original_filename
        or "\x00" in original_filename
        or any(ord(character) < 32 for character in original_filename)
    ):
        raise ValueError("Evidence filename is invalid.")
    if not isinstance(data, bytes) or not data:
        raise ValueError("Evidence document is empty.")
    if len(data) > MAX_REFERENCE_EVIDENCE_DOCUMENT_BYTES:
        raise ValueError("Evidence document exceeds the 5 MB limit.")

    extension = Path(original_filename).suffix.lower()
    expected_content_type = _EXTENSION_CONTENT_TYPES.get(extension)
    if expected_content_type not in REFERENCE_EVIDENCE_DOCUMENT_FORMATS:
        raise ValueError(
            "Supported evidence files are PDF, JPEG, and PNG."
        )

    if expected_content_type == "application/pdf":
        _validate_pdf(data)
        detected_content_type = "application/pdf"
    else:
        detected_format, _, _, status, detail = validate_reference_image(data)
        if status != "VALID" or detected_format not in _IMAGE_FORMAT_CONTENT_TYPES:
            raise ValueError(
                "Evidence image is invalid or unsupported: {}.".format(detail)
            )
        detected_content_type = _IMAGE_FORMAT_CONTENT_TYPES[detected_format]

    if detected_content_type != expected_content_type:
        raise ValueError(
            "Evidence filename extension does not match detected content."
        )

    return {
        "extension": extension,
        "detected_content_type": detected_content_type,
        "file_size": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def _private_storage_root():
    raw_root = current_app.config.get("REFERENCE_EVIDENCE_FOLDER")
    if not raw_root:
        raise RuntimeError("Reference evidence storage is not configured.")

    configured_root = Path(raw_root).expanduser()
    if configured_root.is_symlink():
        raise ValueError("Reference evidence storage cannot be a symbolic link.")
    root = configured_root.resolve()
    static_root = Path(current_app.static_folder).resolve(strict=True)
    try:
        root.relative_to(static_root)
    except ValueError:
        pass
    else:
        raise ValueError("Reference evidence must be stored outside public static.")
    if root == static_root:
        raise ValueError("Reference evidence storage cannot be the static directory.")
    return root


def _resolve_storage_key(storage_key, stored_filename, asset_id, evidence_type):
    if (
        not isinstance(storage_key, str)
        or "\\" in storage_key
        or not isinstance(stored_filename, str)
        or _RANDOM_FILENAME.fullmatch(stored_filename) is None
        or evidence_type not in REFERENCE_EVIDENCE_TYPES
    ):
        raise ValueError("Reference evidence storage key is invalid.")

    relative = PurePosixPath(storage_key)
    expected_prefix = (str(asset_id), evidence_type.lower())
    if (
        relative.is_absolute()
        or ".." in relative.parts
        or len(relative.parts) != 3
        or relative.parts[:2] != expected_prefix
        or relative.name != stored_filename
    ):
        raise ValueError("Reference evidence storage key is unsafe.")

    root = _private_storage_root()
    candidate = root.joinpath(*relative.parts)
    for parent in (candidate, *candidate.parents):
        if parent == root.parent:
            break
        if parent.is_symlink():
            raise ValueError("Symbolic-link evidence files are not accepted.")
        if parent == root:
            break

    resolved = candidate.resolve(strict=True)
    try:
        resolved.relative_to(root)
    except ValueError as error:
        raise ValueError(
            "Evidence document path leaves private storage."
        ) from error
    if not resolved.is_file():
        raise ValueError("Evidence document is not a regular file.")
    return resolved


def store_evidence_document(asset_id, evidence_type, extension, data):
    """Write validated bytes under a randomized private server-side name."""
    if evidence_type not in REFERENCE_EVIDENCE_TYPES:
        raise ValueError("Unknown reference evidence type.")
    if extension not in _EXTENSION_CONTENT_TYPES:
        raise ValueError("Unsupported evidence filename extension.")

    root = _private_storage_root()
    domain_directory = root / str(asset_id) / evidence_type.lower()
    domain_directory.mkdir(parents=True, exist_ok=True)
    for parent in (domain_directory, *domain_directory.parents):
        if parent == root.parent:
            break
        if parent.is_symlink():
            raise ValueError("Symbolic-link evidence storage is not accepted.")
        if parent == root:
            break

    stored_filename = secrets.token_hex(24) + extension
    destination = domain_directory / stored_filename
    descriptor = os.open(
        str(destination),
        os.O_CREAT | os.O_EXCL | os.O_WRONLY,
        0o600,
    )
    try:
        with os.fdopen(descriptor, "wb") as target:
            target.write(data)
            target.flush()
            os.fsync(target.fileno())
    except Exception:
        try:
            destination.unlink()
        except FileNotFoundError:
            pass
        raise

    storage_key = destination.relative_to(root).as_posix()
    return stored_filename, storage_key, destination


def verify_evidence_document_integrity(document):
    """Revalidate stored content against its recorded type, size, and hash."""
    path = resolve_evidence_document_path(document)
    with path.open("rb") as evidence_file:
        data = evidence_file.read(MAX_REFERENCE_EVIDENCE_DOCUMENT_BYTES + 1)
    if len(data) > MAX_REFERENCE_EVIDENCE_DOCUMENT_BYTES:
        raise ValueError("Evidence document exceeds the 5 MB limit.")

    detected = validate_evidence_document(document.original_filename, data)
    if (
        detected["sha256"] != document.sha256
        or detected["file_size"] != document.file_size
        or detected["detected_content_type"]
        != document.detected_content_type
        or Path(document.stored_filename).suffix.lower()
        != detected["extension"]
    ):
        raise ValueError("Evidence document integrity metadata does not match.")
    return path


def resolve_evidence_document_path(document):
    """Resolve a document path without treating it as trusted content."""
    return _resolve_storage_key(
        document.storage_key,
        document.stored_filename,
        document.asset_id,
        document.evidence_type,
    )
