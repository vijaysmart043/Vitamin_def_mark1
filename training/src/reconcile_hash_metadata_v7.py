from pathlib import Path
from datetime import datetime
import hashlib
import shutil
import pandas as pd

ROOT = Path(".").resolve()

SOURCE = ROOT / "research/metrics/final_record_adjudication_register_reconciled_v1.csv"
INTEGRITY = ROOT / "research/metrics/final_source_image_integrity_audit.csv"
MANIFEST = ROOT / "research/metrics/zinc_expansion/zinc_downloaded_figure_manifest.csv"

OUTPUT = ROOT / "research/metrics/final_record_adjudication_register_reconciled_v6.csv"
SCRIPT = ROOT / "training/src/reconcile_hash_metadata_v7.py"

ALLOWED_CHANGES = {
    "sha256", "expected_sha256", "actual_sha256", "sha256_matches"
}

CDC_TARGETS = ["6180", "14662", "19461"]

ZINC_TARGETS = {
    "PMC7260157_FIG1": ("PMC7260157", "JGF2-21-82-g001.jpg"),
    "PMC3519260_FIG1": ("PMC3519260", "IJD-57-492-g001.jpg"),
    "PMC3519260_FIG2": ("PMC3519260", "IJD-57-492-g002.jpg"),
    "PMC11979562_FIG1": ("PMC11979562", "DDG-23-509-g002.jpg"),
    "PMC11979562_FIG2": ("PMC11979562", "DDG-23-509-g001.jpg"),
}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def sha256_file(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    print("===== HASH METADATA RECONCILIATION V7 =====")

    for path in [SOURCE, INTEGRITY, MANIFEST]:
        require(path.is_file(), f"Required source missing: {path}")

    require(not OUTPUT.exists(), f"Refusing to overwrite output: {OUTPUT}")

    df = pd.read_csv(SOURCE, dtype=str).fillna("")
    original = df.copy(deep=True)

    integrity = pd.read_csv(INTEGRITY, dtype=str).fillna("")
    manifest = pd.read_csv(MANIFEST, dtype=str).fillna("")

    required = {
        "source_record_id", "verified_local_image_path",
        "sha256", "expected_sha256", "actual_sha256", "sha256_matches"
    }
    require(required.issubset(df.columns), "Source register missing required columns.")
    require(df["source_record_id"].is_unique, "Duplicate source record IDs.")

    require(
        {"source_record_id", "path", "sha256"}.issubset(integrity.columns),
        "Integrity audit missing required columns."
    )
    require(
        {"pmcid", "filename", "sha256", "local_path"}.issubset(manifest.columns),
        "Original manifest missing required columns."
    )

    integrity_map = integrity.set_index("source_record_id").to_dict("index")
    manifest_map = {}

    for _, row in manifest.iterrows():
        key = (row["pmcid"].strip(), row["filename"].strip())
        require(key not in manifest_map, f"Duplicate manifest key: {key}")
        manifest_map[key] = row.to_dict()

    indexed = df.set_index("source_record_id", drop=False)
    changes = []

    # CDC records: physical file must match independent integrity audit
    # and existing registered hash.
    for record_id in CDC_TARGETS:
        require(record_id in indexed.index, f"CDC record missing: {record_id}")
        require(record_id in integrity_map, f"CDC integrity evidence missing: {record_id}")

        row = indexed.loc[record_id]
        audit = integrity_map[record_id]
        path_value = row["verified_local_image_path"].strip()
        require(path_value, f"CDC verified path missing: {record_id}")

        path = ROOT / path_value
        require(path.is_file(), f"CDC image missing: {path}")

        physical = sha256_file(path)
        audit_hash = audit["sha256"].strip().lower()
        registered = row["sha256"].strip().lower()

        require(physical == audit_hash, f"CDC integrity hash mismatch: {record_id}")
        require(physical == registered, f"CDC registered hash mismatch: {record_id}")
        require(
            Path(audit["path"]).as_posix().lower()
            == Path(path_value).as_posix().lower(),
            f"CDC integrity path mismatch: {record_id}"
        )

        df.loc[df["source_record_id"] == record_id, "expected_sha256"] = physical
        df.loc[df["source_record_id"] == record_id, "actual_sha256"] = physical
        df.loc[df["source_record_id"] == record_id, "sha256_matches"] = "Yes"
        changes.append((record_id, physical, "CDC physical file + integrity audit"))

    # Zinc records: physical file must match original download manifest
    # and independent integrity audit. Manifest key establishes figure mapping.
    for record_id, (pmcid, filename) in ZINC_TARGETS.items():
        require(record_id in indexed.index, f"Zinc record missing: {record_id}")
        require(record_id in integrity_map, f"Zinc integrity evidence missing: {record_id}")

        key = (pmcid, filename)
        require(key in manifest_map, f"Original manifest entry missing: {key}")

        row = indexed.loc[record_id]
        manifest_row = manifest_map[key]
        audit = integrity_map[record_id]

        path_value = (
            row["verified_local_image_path"].strip()
            or row.get("local_path", "").strip()
            or row.get("image_path", "").strip()
        )
        require(path_value, f"Zinc path missing: {record_id}")

        path = ROOT / path_value
        require(path.is_file(), f"Zinc image missing: {path}")
        manifest_local_name = Path(manifest_row["local_path"]).name
        require(
            manifest_local_name.lower().endswith(filename.lower()),
            f"Manifest local filename does not match article filename: {record_id}"
        )
        require(
            path.name.lower() == manifest_local_name.lower(),
            f"Physical filename disagrees with manifest local path: {record_id}"
        )
        require(
            Path(audit["path"]).as_posix().lower()
            == Path(path_value).as_posix().lower(),
            f"Zinc integrity path mismatch: {record_id}"
        )

        physical = sha256_file(path)
        manifest_hash = manifest_row["sha256"].strip().lower()
        audit_hash = audit["sha256"].strip().lower()

        require(physical == manifest_hash, f"Zinc manifest hash mismatch: {record_id}")
        require(physical == audit_hash, f"Zinc integrity hash mismatch: {record_id}")

        df.loc[df["source_record_id"] == record_id, "sha256"] = physical
        df.loc[df["source_record_id"] == record_id, "expected_sha256"] = physical
        df.loc[df["source_record_id"] == record_id, "actual_sha256"] = physical
        df.loc[df["source_record_id"] == record_id, "sha256_matches"] = "Yes"

        changes.append((record_id, physical, "Physical file + original manifest + integrity audit"))

    expected_ids = set(CDC_TARGETS) | set(ZINC_TARGETS)
    require(len(changes) == 8, "Expected exactly eight reconciled records.")

    # Ensure no fields outside the hash metadata set changed.
    other_columns = [c for c in original.columns if c not in ALLOWED_CHANGES]
    require(
        original[other_columns].equals(df[other_columns]),
        "A non-hash field changed. Aborting."
    )

    modified = []
    for record_id in df["source_record_id"]:
        before = original.loc[original["source_record_id"] == record_id].iloc[0]
        after = df.loc[df["source_record_id"] == record_id].iloc[0]
        if any(before[c] != after[c] for c in ALLOWED_CHANGES):
            modified.append(record_id)

    require(set(modified) == expected_ids, f"Unexpected modified records: {modified}")

    # Validate all reconciled hashes in memory before creating artifacts.
    for record_id in expected_ids:
        result = df.loc[df["source_record_id"] == record_id].iloc[0]
        require(result["sha256_matches"] == "Yes", f"In-memory hash flag not confirmed: {record_id}")
        require(
            result["sha256"].strip() == result["actual_sha256"].strip(),
            f"In-memory registered/actual hash mismatch: {record_id}"
        )
        require(
            result["expected_sha256"].strip() == result["actual_sha256"].strip(),
            f"In-memory expected/actual hash mismatch: {record_id}"
        )

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup = ROOT / f"backups/final_adjudication_before_hash_reconciliation_v7_{timestamp}.csv"
    report = ROOT / f"research/metrics/hash_metadata_reconciliation_v7_report_{timestamp}.txt"

    backup.parent.mkdir(parents=True, exist_ok=True)
    report.parent.mkdir(parents=True, exist_ok=True)

    require(not backup.exists(), f"Backup collision: {backup}")
    require(not report.exists(), f"Report collision: {report}")

    source_hash = sha256_file(SOURCE)

    # Create output and backup only after all evidence checks pass.
    shutil.copy2(SOURCE, backup)
    df.to_csv(OUTPUT, index=False)

    check = pd.read_csv(OUTPUT, dtype=str).fillna("")
    require(len(check) == len(original), "Output row count changed.")
    require(check["source_record_id"].is_unique, "Output IDs are not unique.")
    require(sha256_file(SOURCE) == source_hash, "Original source changed.")

    lines = [
        "HASH METADATA RECONCILIATION V7",
        f"Generated: {datetime.now().isoformat(timespec='seconds')}",
        f"Source: {SOURCE.relative_to(ROOT)}",
        f"Backup: {backup.relative_to(ROOT)}",
        f"Output: {OUTPUT.relative_to(ROOT)}",
        "",
        f"Source records: {len(original)}",
        f"Output records: {len(check)}",
        f"Modified records: {len(modified)}",
        "",
        "RECONCILED RECORDS"
    ]

    for record_id, digest, evidence in changes:
        lines.append(f"{record_id} | {digest} | {evidence}")

    lines += [
        "",
        "Modified columns: " + ", ".join(sorted(ALLOWED_CHANGES)),
        "Non-hash fields unchanged: PASS",
        "Physical SHA256 verification: PASS",
        "Original integrity audit verification: PASS",
        "Original Zinc manifest verification: PASS",
        "Original source preserved: PASS",
        "Training approvals changed: NO",
        "Dataset partitions changed: NO",
        "Clinical decisions changed: NO",
        "Patient groups changed: NO",
        "Images modified or deleted: NO",
        "Training started: NO",
        "",
        "RECONCILIATION STATUS: PASS"
    ]

    report.write_text("\n".join(lines), encoding="utf-8")

    print("Records reconciled:", len(modified))
    print("Modified IDs:", sorted(modified))
    print("Only hash metadata changed: PASS")
    print("Physical + source evidence checks: PASS")
    print("Original register preserved: PASS")
    print("Approvals changed: NO")
    print("Partitions changed: NO")
    print("Output:", OUTPUT)
    print("Backup:", backup)
    print("Report:", report)
    print("RECONCILIATION STATUS: PASS")


if __name__ == "__main__":
    main()
