import hashlib
import shutil
from datetime import datetime
from pathlib import Path

import pandas as pd

ROOT = Path(".").resolve()

SOURCE = ROOT / "research/metrics/final_record_adjudication_register_reconciled_v1.csv"
INTEGRITY = ROOT / "research/metrics/final_source_image_integrity_audit.csv"
MANIFEST = ROOT / "research/metrics/zinc_expansion/zinc_downloaded_figure_manifest.csv"

OUTPUT = ROOT / "research/metrics/final_record_adjudication_register_reconciled_v2.csv"
SCRIPT = ROOT / "training/src/reconcile_hash_metadata_v2.py"

ALLOWED_CHANGES = {
    "sha256",
    "expected_sha256",
    "actual_sha256",
    "sha256_matches",
}

CDC_TARGETS = ["6180", "14662", "19461"]

ZINC_TARGETS = {
    "PMC7260157_FIG1": ("PMC7260157", "JGF2-21-82-g001.jpg"),
    "PMC3519260_FIG1": ("PMC3519260", "IJD-57-492-g001.jpg"),
    "PMC3519260_FIG2": ("PMC3519260", "IJD-57-492-g002.jpg"),
    "PMC11979562_FIG1": ("PMC11979562", "DDG-23-509-g002.jpg"),
    "PMC11979562_FIG2": ("PMC11979562", "DDG-23-509-g001.jpg"),
}


def sha256_file(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def main():
    print("===== HASH METADATA RECONCILIATION V2 =====")

    for path in [SOURCE, INTEGRITY, MANIFEST]:
        require(path.is_file(), f"Required source missing: {path}")

    require(not OUTPUT.exists(), f"Refusing to overwrite: {OUTPUT}")
    require(not SCRIPT.exists(), f"Refusing to overwrite: {SCRIPT}")

    df = pd.read_csv(SOURCE, dtype=str).fillna("")
    original = df.copy(deep=True)

    integrity = pd.read_csv(INTEGRITY, dtype=str).fillna("")
    manifest = pd.read_csv(MANIFEST, dtype=str).fillna("")

    required = {
        "source_record_id",
        "verified_local_image_path",
        "sha256",
        "expected_sha256",
        "actual_sha256",
        "sha256_matches",
    }
    require(required.issubset(df.columns),
            "Reconciled register is missing required columns.")

    require(df["source_record_id"].is_unique,
            "Duplicate source_record_id values detected.")

    require(
        {"source_record_id", "path", "sha256"}.issubset(integrity.columns),
        "Integrity audit is missing required columns."
    )

    require(
        {"pmcid", "filename", "sha256", "local_path"}.issubset(manifest.columns),
        "Zinc manifest is missing required columns."
    )

    integrity_map = integrity.set_index("source_record_id").to_dict("index")

    manifest_map = {}
    for _, row in manifest.iterrows():
        key = (row["pmcid"].strip(), row["filename"].strip())
        require(key not in manifest_map, f"Duplicate manifest key: {key}")
        manifest_map[key] = row.to_dict()

    indexed = df.set_index("source_record_id", drop=False)
    changed_records = []

    # CDC: reconcile actual hashes against the independent integrity audit.
    for record_id in CDC_TARGETS:
        require(record_id in indexed.index, f"CDC record missing: {record_id}")
        require(record_id in integrity_map,
                f"CDC record absent from integrity audit: {record_id}")

        row = indexed.loc[record_id]
        audit = integrity_map[record_id]

        image_path = ROOT / row["verified_local_image_path"]
        require(image_path.is_file(),
                f"CDC physical image missing: {image_path}")

        physical = sha256_file(image_path)
        audit_hash = audit["sha256"].strip().lower()
        registered = row["sha256"].strip().lower()

        require(physical == audit_hash,
                f"Physical hash disagrees with integrity audit: {record_id}")
        require(physical == registered,
                f"Physical hash disagrees with registered SHA: {record_id}")
        require(
            Path(audit["path"]).as_posix().lower()
            == Path(row["verified_local_image_path"]).as_posix().lower(),
            f"CDC audit path mismatch: {record_id}"
        )

        df.loc[df["source_record_id"] == record_id, "actual_sha256"] = physical
        df.loc[df["source_record_id"] == record_id, "sha256_matches"] = "Yes"

        changed_records.append((record_id, physical, "CDC audit + physical file"))

    # Zinc: reconcile hashes against both original download manifest and files.
    for record_id, (pmcid, filename) in ZINC_TARGETS.items():
        require(record_id in indexed.index, f"Zinc record missing: {record_id}")
        key = (pmcid, filename)
        require(key in manifest_map, f"Original manifest entry missing: {key}")

        row = indexed.loc[record_id]
        manifest_row = manifest_map[key]

        image_path_value = (
            row["verified_local_image_path"].strip()
            or row.get("local_path", "").strip()
            or row.get("image_path", "").strip()
        )
        require(image_path_value, f"No image path for {record_id}")

        image_path = ROOT / image_path_value
        require(image_path.is_file(),
                f"Zinc physical image missing: {image_path}")

        physical = sha256_file(image_path)
        manifest_hash = manifest_row["sha256"].strip().lower()

        require(physical == manifest_hash,
                f"Physical hash disagrees with original manifest: {record_id}")

        require(
            Path(manifest_row["local_path"]).name.lower()
            == filename.lower(),
            f"Manifest filename mismatch: {record_id}"
        )
        require(
            image_path.name.lower() == filename.lower(),
            f"Physical filename mismatch: {record_id}"
        )

        df.loc[df["source_record_id"] == record_id, "sha256"] = manifest_hash
        df.loc[df["source_record_id"] == record_id, "expected_sha256"] = manifest_hash
        df.loc[df["source_record_id"] == record_id, "actual_sha256"] = physical
        df.loc[df["source_record_id"] == record_id, "sha256_matches"] = "Yes"

        changed_records.append((record_id, physical, "Original Zinc manifest + physical file"))

    require(len(changed_records) == 8,
            "Expected exactly eight reconciled records.")

    # Ensure no non-hash field changed.
    unchanged_columns = [
        col for col in original.columns if col not in ALLOWED_CHANGES
    ]
    require(
        original[unchanged_columns].equals(df[unchanged_columns]),
        "A non-hash field changed. Aborting."
    )

    # Confirm only the intended records were modified.
    modified = []
    for record_id in df["source_record_id"]:
        before = original.loc[
            original["source_record_id"] == record_id
        ].iloc[0]
        after = df.loc[
            df["source_record_id"] == record_id
        ].iloc[0]

        if any(before[col] != after[col] for col in ALLOWED_CHANGES):
            modified.append(record_id)

    expected_ids = set(CDC_TARGETS) | set(ZINC_TARGETS)
    require(set(modified) == expected_ids,
            f"Unexpected modified record set: {modified}")

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup = ROOT / (
        f"backups/final_adjudication_before_hash_reconciliation_{timestamp}.csv"
    )
    report = ROOT / (
        f"research/metrics/hash_metadata_reconciliation_v2_report_{timestamp}.txt"
    )

    backup.parent.mkdir(parents=True, exist_ok=True)
    report.parent.mkdir(parents=True, exist_ok=True)

    require(not backup.exists(), f"Backup already exists: {backup}")
    require(not report.exists(), f"Report already exists: {report}")

    source_hash_before = sha256_file(SOURCE)

    shutil.copy2(SOURCE, backup)
    df.to_csv(OUTPUT, index=False)

    # Verify output and source preservation.
    check = pd.read_csv(OUTPUT, dtype=str).fillna("")
    require(len(check) == len(original), "Output row count changed.")
    require(check["source_record_id"].is_unique,
            "Output contains duplicate record IDs.")
    require(sha256_file(SOURCE) == source_hash_before,
            "Original source register changed unexpectedly.")

    for record_id in expected_ids:
        result = check.loc[
            check["source_record_id"] == record_id
        ].iloc[0]

        require(result["sha256_matches"] == "Yes",
                f"Hash match flag not confirmed: {record_id}")
        require(
            result["sha256"].strip()
            == result["actual_sha256"].strip(),
            f"Registered/actual hash mismatch remains: {record_id}"
        )

    lines = [
        "HASH METADATA RECONCILIATION V2",
        f"Generated: {datetime.now().isoformat(timespec='seconds')}",
        f"Source: {SOURCE.relative_to(ROOT)}",
        f"Backup: {backup.relative_to(ROOT)}",
        f"Output: {OUTPUT.relative_to(ROOT)}",
        "",
        f"Source rows: {len(original)}",
        f"Output rows: {len(check)}",
        f"Modified records: {len(modified)}",
        "",
        "MODIFIED RECORDS",
    ]

    for record_id, digest, evidence in changed_records:
        lines.append(f"{record_id} | {digest} | Evidence: {evidence}")

    lines += [
        "",
        "ONLY MODIFIED COLUMNS:",
        ", ".join(sorted(ALLOWED_CHANGES)),
        "",
        "Non-hash fields unchanged: PASS",
        "Physical hash verification: PASS",
        "Original manifest verification: PASS",
        "Independent CDC integrity audit verification: PASS",
        "Original source preserved: PASS",
        "Training approvals changed: NO",
        "Dataset partitions changed: NO",
        "Clinical decisions changed: NO",
        "Patient groups changed: NO",
        "Images modified or deleted: NO",
        "Training started: NO",
        "",
        "RECONCILIATION STATUS: PASS",
    ]

    report.write_text("\n".join(lines), encoding="utf-8")

    print("Records reconciled:", len(modified))
    print("Modified columns:", sorted(ALLOWED_CHANGES))
    print("Non-hash fields unchanged: PASS")
    print("Physical and source evidence checks: PASS")
    print("Original register preserved: PASS")
    print("Training approvals changed: NO")
    print("Partitions changed: NO")
    print("Output:", OUTPUT)
    print("Backup:", backup)
    print("Report:", report)
    print("RECONCILIATION STATUS: PASS")


if __name__ == "__main__":
    main()
