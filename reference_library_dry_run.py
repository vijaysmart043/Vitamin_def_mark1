"""Report-only image inventory for the local Kaggle dataset sources."""

import argparse
import csv
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import zipfile
from collections import Counter, defaultdict

from reference_image_validation import (
    MAX_REFERENCE_IMAGE_BYTES,
    MAX_REFERENCE_IMAGE_PIXELS,
    SUPPORTED_REFERENCE_FORMATS,
    validate_reference_image,
)


PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_ZIP_PATH = PROJECT_ROOT / "dataset" / "vitamin_deficiency_dataset.zip"
DEFAULT_EXTRACTED_ROOT = (
    PROJECT_ROOT / "dataset" / "raw_kaggle" / "dataset"
)
DEFAULT_REPORT_ROOT = PROJECT_ROOT / "research" / "metrics"

MAX_IMAGE_BYTES = MAX_REFERENCE_IMAGE_BYTES
MAX_IMAGE_PIXELS = MAX_REFERENCE_IMAGE_PIXELS
MAX_AUDIT_BYTES = 100 * 1024 * 1024
IMAGE_INTEGRITY_STATUSES = frozenset({"VALID", "UNSUPPORTED_FORMAT"})
IMAGE_EXTENSIONS = frozenset({
    ".bmp",
    ".gif",
    ".jpeg",
    ".jpg",
    ".png",
    ".tif",
    ".tiff",
    ".webp",
})
DRIVE_PREFIX = re.compile(r"^[A-Za-z]:")
CSV_FIELDS = (
    "source_type",
    "source_path",
    "filename_extension",
    "source_label_unverified",
    "file_size_bytes",
    "sha256",
    "detected_format",
    "width",
    "height",
    "integrity_status",
    "integrity_detail",
    "duplicate_group_size",
    "duplicate_source_paths",
    "duplicate_source_labels_unverified",
    "cross_folder_label_conflict",
)


@dataclass
class ImageAuditRecord:
    source_type: str
    source_path: str
    filename_extension: str
    source_label_unverified: str
    file_size_bytes: int
    sha256: str = ""
    detected_format: str = ""
    width: int = 0
    height: int = 0
    integrity_status: str = ""
    integrity_detail: str = ""
    duplicate_group_size: int = 0
    duplicate_source_paths: str = ""
    duplicate_source_labels_unverified: str = ""
    cross_folder_label_conflict: bool = False


def _read_bounded(stream, limit):
    chunks = []
    total = 0
    while True:
        chunk = stream.read(min(64 * 1024, limit - total + 1))
        if not chunk:
            return b"".join(chunks)
        total += len(chunk)
        if total > limit:
            return None
        chunks.append(chunk)


def _validate_image(image_bytes):
    return validate_reference_image(image_bytes)


def _record_from_bytes(source_type, source_path, source_label, image_bytes):
    digest = hashlib.sha256(image_bytes).hexdigest()
    image_format, width, height, status, detail = _validate_image(image_bytes)
    return ImageAuditRecord(
        source_type=source_type,
        source_path=source_path,
        filename_extension=PurePosixPath(source_path).suffix.lower(),
        source_label_unverified=source_label,
        file_size_bytes=len(image_bytes),
        sha256=digest,
        detected_format=image_format,
        width=width,
        height=height,
        integrity_status=status,
        integrity_detail=detail,
    )


def _empty_record(
    source_type,
    source_path,
    source_label,
    file_size,
    status,
    detail,
):
    return ImageAuditRecord(
        source_type=source_type,
        source_path=source_path,
        filename_extension=PurePosixPath(source_path).suffix.lower(),
        source_label_unverified=source_label,
        file_size_bytes=file_size,
        integrity_status=status,
        integrity_detail=detail,
    )


def _zip_member_is_safe(info):
    raw_name = info.filename
    normalized = raw_name.replace("\\", "/")
    member_path = PurePosixPath(normalized)
    mode = info.external_attr >> 16
    if (
        not raw_name
        or "\\" in raw_name
        or member_path.is_absolute()
        or DRIVE_PREFIX.match(normalized)
        or ".." in member_path.parts
        or stat.S_ISLNK(mode)
    ):
        return False
    return True


def _zip_source_label(member_path):
    parts = PurePosixPath(member_path).parts
    if len(parts) >= 3 and parts[0].casefold() == "dataset":
        return parts[1]
    if len(parts) >= 2:
        return parts[0]
    return ""


def _scan_zip(zip_path):
    if not zip_path.is_file():
        raise FileNotFoundError("Kaggle ZIP not found: {}".format(zip_path))

    records = []
    with zipfile.ZipFile(zip_path, "r") as archive:
        for info in archive.infolist():
            if info.is_dir():
                continue
            member_path = info.filename.replace("\\", "/")
            if PurePosixPath(member_path).suffix.lower() not in IMAGE_EXTENSIONS:
                continue

            source_label = _zip_source_label(member_path)
            if not _zip_member_is_safe(info):
                records.append(_empty_record(
                    "KAGGLE_ZIP",
                    member_path,
                    source_label,
                    info.file_size,
                    "UNSAFE_PATH",
                    "Archive member path or type is unsafe.",
                ))
                continue
            if info.file_size > MAX_AUDIT_BYTES:
                records.append(_empty_record(
                    "KAGGLE_ZIP",
                    member_path,
                    source_label,
                    info.file_size,
                    "TOO_LARGE_TO_AUDIT",
                    "Exceeds the 100 MB dry-run audit limit.",
                ))
                continue

            try:
                with archive.open(info, "r") as member:
                    image_bytes = _read_bounded(member, MAX_AUDIT_BYTES)
                if image_bytes is None:
                    records.append(_empty_record(
                        "KAGGLE_ZIP",
                        member_path,
                        source_label,
                        info.file_size,
                        "TOO_LARGE_TO_AUDIT",
                        "Expanded archive member exceeds the audit limit.",
                    ))
                    continue
                if len(image_bytes) != info.file_size:
                    records.append(_empty_record(
                        "KAGGLE_ZIP",
                        member_path,
                        source_label,
                        len(image_bytes),
                        "ARCHIVE_SIZE_MISMATCH",
                        "Expanded size differs from the ZIP directory entry.",
                    ))
                    continue
            except (
                OSError,
                RuntimeError,
                zipfile.BadZipFile,
                zipfile.LargeZipFile,
            ) as error:
                records.append(_empty_record(
                    "KAGGLE_ZIP",
                    member_path,
                    source_label,
                    info.file_size,
                    "READ_ERROR",
                    "Archive read failed ({})".format(type(error).__name__),
                ))
                continue

            records.append(_record_from_bytes(
                "KAGGLE_ZIP",
                member_path,
                source_label,
                image_bytes,
            ))
    return records


def _scan_extracted_directory(extracted_root):
    if not extracted_root.is_dir():
        raise FileNotFoundError(
            "Extracted Kaggle directory not found: {}".format(extracted_root)
        )

    resolved_root = extracted_root.resolve(strict=True)
    records = []

    def raise_walk_error(error):
        raise error

    for current, directories, filenames in os.walk(
        resolved_root,
        followlinks=False,
        onerror=raise_walk_error,
    ):
        directories[:] = sorted(
            name for name in directories
            if not (Path(current) / name).is_symlink()
        )
        for filename in sorted(filenames):
            candidate = Path(current) / filename
            if candidate.suffix.lower() not in IMAGE_EXTENSIONS:
                continue

            relative_path = candidate.relative_to(resolved_root)
            source_path = relative_path.as_posix()
            source_label = (
                relative_path.parts[0]
                if len(relative_path.parts) >= 2
                else ""
            )
            if candidate.is_symlink():
                records.append(_empty_record(
                    "KAGGLE_EXTRACTED",
                    source_path,
                    source_label,
                    0,
                    "UNSAFE_PATH",
                    "Symbolic-link image files are not followed.",
                ))
                continue

            try:
                resolved_path = candidate.resolve(strict=True)
                resolved_path.relative_to(resolved_root)
                file_size = resolved_path.stat().st_size
                if file_size > MAX_AUDIT_BYTES:
                    records.append(_empty_record(
                        "KAGGLE_EXTRACTED",
                        source_path,
                        source_label,
                        file_size,
                        "TOO_LARGE_TO_AUDIT",
                        "Exceeds the 100 MB dry-run audit limit.",
                    ))
                    continue
                with resolved_path.open("rb") as image_file:
                    image_bytes = _read_bounded(image_file, MAX_AUDIT_BYTES)
                if image_bytes is None:
                    records.append(_empty_record(
                        "KAGGLE_EXTRACTED",
                        source_path,
                        source_label,
                        file_size,
                        "TOO_LARGE_TO_AUDIT",
                        "File exceeds the audit limit while being read.",
                    ))
                    continue
                if len(image_bytes) != file_size:
                    records.append(_empty_record(
                        "KAGGLE_EXTRACTED",
                        source_path,
                        source_label,
                        len(image_bytes),
                        "SOURCE_CHANGED_DURING_SCAN",
                        "File size changed while being read.",
                    ))
                    continue
            except (OSError, RuntimeError, ValueError) as error:
                records.append(_empty_record(
                    "KAGGLE_EXTRACTED",
                    source_path,
                    source_label,
                    0,
                    "READ_ERROR",
                    "File read failed ({})".format(type(error).__name__),
                ))
                continue

            records.append(_record_from_bytes(
                "KAGGLE_EXTRACTED",
                source_path,
                source_label,
                image_bytes,
            ))
    return records


def _annotate_duplicate_groups(records):
    grouped = defaultdict(list)
    for record in records:
        if (
            record.sha256
            and record.integrity_status in IMAGE_INTEGRITY_STATUSES
        ):
            grouped[record.sha256].append(record)

    duplicate_groups = []
    conflict_groups = []
    for digest, group in sorted(grouped.items()):
        for record in group:
            record.duplicate_group_size = len(group)
        if len(group) < 2:
            continue

        labels = {}
        for record in group:
            label = record.source_label_unverified.strip()
            if label:
                labels.setdefault(label.casefold(), label)
        label_values = sorted(labels.values(), key=str.casefold)
        source_paths = sorted(
            "{}::{}".format(record.source_type, record.source_path)
            for record in group
        )
        has_conflict = len(labels) > 1
        group_result = {
            "sha256": digest,
            "occurrences": len(group),
            "source_paths": source_paths,
            "source_labels_unverified": label_values,
            "cross_folder_label_conflict": has_conflict,
        }
        duplicate_groups.append(group_result)
        if has_conflict:
            conflict_groups.append(group_result)

        for record in group:
            record.duplicate_source_paths = " | ".join(source_paths)
            record.duplicate_source_labels_unverified = " | ".join(label_values)
            record.cross_folder_label_conflict = has_conflict

    return duplicate_groups, conflict_groups


def build_audit_report(zip_path, extracted_root):
    zip_path = Path(zip_path)
    extracted_root = Path(extracted_root)
    records = _scan_zip(zip_path)
    records.extend(_scan_extracted_directory(extracted_root))
    records.sort(key=lambda item: (
        item.source_type,
        item.source_path.casefold(),
    ))
    duplicate_groups, conflict_groups = _annotate_duplicate_groups(records)
    status_counts = Counter(record.integrity_status for record in records)
    source_counts = Counter(record.source_type for record in records)
    image_digest_counts = Counter(
        item.sha256
        for item in records
        if (
            item.sha256
            and item.integrity_status in IMAGE_INTEGRITY_STATUSES
        )
    )

    report = {
        "report_type": "REFERENCE_LIBRARY_IMPORT_DRY_RUN",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "database_writes": 0,
        "reference_approvals": 0,
        "training_approvals": 0,
        "body_areas_assigned": 0,
        "sources": {
            "kaggle_zip": str(zip_path),
            "extracted_directory": str(extracted_root),
        },
        "limits": {
            "reference_max_image_bytes": MAX_IMAGE_BYTES,
            "reference_max_image_pixels": MAX_IMAGE_PIXELS,
            "dry_run_max_audit_bytes": MAX_AUDIT_BYTES,
            "reference_formats": sorted(SUPPORTED_REFERENCE_FORMATS),
        },
        "summary": {
            "image_occurrences": len(records),
            "source_occurrence_counts": dict(sorted(source_counts.items())),
            "hashed_occurrences": sum(image_digest_counts.values()),
            "hashed_file_occurrences": sum(
                bool(item.sha256) for item in records
            ),
            "unique_sha256": len(image_digest_counts),
            "singleton_hashes": sum(
                count == 1 for count in image_digest_counts.values()
            ),
            "duplicate_groups": len(duplicate_groups),
            "duplicate_occurrences": sum(
                group["occurrences"] for group in duplicate_groups
            ),
            "extra_duplicate_copies": sum(
                group["occurrences"] - 1 for group in duplicate_groups
            ),
            "cross_folder_label_conflict_groups": len(conflict_groups),
            "integrity_status_counts": dict(sorted(status_counts.items())),
            "classification_counts": {
                status: status_counts.get(status, 0)
                for status in (
                    "VALID",
                    "UNSUPPORTED_FORMAT",
                    "CORRUPT_IMAGE",
                    "TRUNCATED_IMAGE",
                    "NON_IMAGE",
                    "OVERSIZE",
                    "PIXEL_LIMIT_EXCEEDED",
                )
            },
        },
        "duplicate_groups": duplicate_groups,
        "cross_folder_label_conflicts": conflict_groups,
        "records": [asdict(record) for record in records],
    }
    return report


def write_audit_reports(report, output_dir):
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = output_dir / "reference_image_import_audit.csv"
    json_path = output_dir / "reference_image_import_audit.json"
    if csv_path.exists() or json_path.exists():
        raise FileExistsError(
            "Refusing to overwrite an existing audit report."
        )

    with csv_path.open("x", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(report["records"])

    with json_path.open("x", encoding="utf-8") as file:
        json.dump(report, file, ensure_ascii=False, indent=2)
        file.write("\n")
    return csv_path, json_path


def _default_output_dir():
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return DEFAULT_REPORT_ROOT / (
        "reference_library_dry_run_{}".format(timestamp)
    )


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=(
            "Scan Kaggle ZIP and extracted images and export audit reports. "
            "This command never writes to the database or approves records."
        )
    )
    parser.add_argument("--zip-path", type=Path, default=DEFAULT_ZIP_PATH)
    parser.add_argument(
        "--extracted-root",
        type=Path,
        default=DEFAULT_EXTRACTED_ROOT,
    )
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args(argv)

    report = build_audit_report(args.zip_path, args.extracted_root)
    output_dir = args.output_dir or _default_output_dir()
    csv_path, json_path = write_audit_reports(report, output_dir)
    print(json.dumps(report["summary"], indent=2))
    print("CSV audit:", csv_path)
    print("JSON audit:", json_path)
    print("Database writes: 0")
    print("Reference approvals: 0")
    print("Training approvals: 0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
