
from pathlib import Path
import hashlib
import re
import pandas as pd
from PIL import Image

ROOT = Path(__file__).resolve().parent
METRICS = ROOT / "research" / "metrics"

MATRIX_FILE = METRICS / "14_class_feasibility_matrix_corrected_single_label.csv"
FINAL_FILE = METRICS / "final_record_adjudication_register.csv"
CANONICAL_FILE = METRICS / "cdc_canonical_image_register.csv"
NEW_FILE = METRICS / "new_cdc_candidate_image_integrity_audit.csv"
ZINC_FILE = METRICS / "zinc_expansion" / "zinc_downloaded_figure_manifest.csv"

OUTPUT_FILE = METRICS / "consolidated_training_candidate_manifest.csv"
REPORT_FILE = METRICS / "consolidated_training_candidate_manifest_report.txt"


def read_csv(path):
    if not path.exists():
        raise FileNotFoundError(f"Required file missing: {path}")
    return pd.read_csv(path, dtype=str).fillna("")


def clean(value):
    return str(value).strip() if value is not None else ""


def resolve_path(value):
    value = clean(value)
    if not value:
        return None
    p = Path(value)
    if not p.is_absolute():
        p = ROOT / p
    return p


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def figure_number(value):
    match = re.search(r"(?:FIG|FIGURE|G)(\d+)", clean(value), re.I)
    if match:
        return int(match.group(1))
    match = re.search(r"(\d+)", clean(value))
    return int(match.group(1)) if match else None


# Load authoritative inputs.
matrix = read_csv(MATRIX_FILE)
final = read_csv(FINAL_FILE)
canonical = read_csv(CANONICAL_FILE)
new_images = read_csv(NEW_FILE)
zinc = read_csv(ZINC_FILE)

# Extract all candidate IDs from the corrected 14-class matrix.
class_by_id = {}
for _, row in matrix.iterrows():
    target = clean(row["target_class"])
    for record_id in clean(row["record_ids"]).split(";"):
        record_id = clean(record_id)
        if record_id:
            if record_id in class_by_id:
                raise ValueError(f"Duplicate matrix ID: {record_id}")
            class_by_id[record_id] = target

if len(class_by_id) != 50:
    raise ValueError(
        f"Expected 50 unique matrix IDs; found {len(class_by_id)}"
    )

# Ensure one final adjudication row per source ID.
if final["source_record_id"].duplicated().any():
    duplicates = final.loc[
        final["source_record_id"].duplicated(keep=False),
        "source_record_id"
    ].tolist()
    raise ValueError(f"Duplicate final adjudication IDs: {duplicates}")

final_by_id = {
    clean(row["source_record_id"]): row
    for _, row in final.iterrows()
}

canonical_by_id = {
    clean(row["phil_id"]): row
    for _, row in canonical.iterrows()
}

new_by_id = {
    clean(row["phil_id"]): row
    for _, row in new_images.iterrows()
}

# Index zinc figures by PMCID and figure number.
zinc_by_key = {}
for _, row in zinc.iterrows():
    pmcid = clean(row["pmcid"])
    fig = figure_number(row["filename"])
    if pmcid and fig is not None:
        zinc_by_key[(pmcid, fig)] = row

records = []

for record_id, target_class in class_by_id.items():
    final_row = final_by_id.get(record_id)

    if final_row is None:
        raise ValueError(
            f"{record_id}: missing from final adjudication register"
        )

    source_family = clean(final_row.get("source_family", ""))
    path_value = ""
    expected_hash = ""
    image_origin = ""

    # CDC: canonical image register first, then new candidate audit.
    if source_family.upper().startswith("CDC"):
        if record_id in canonical_by_id:
            source = canonical_by_id[record_id]
            path_value = clean(source["canonical_path"])
            expected_hash = clean(source["sha256"])
            image_origin = "CDC_CANONICAL"

        elif record_id in new_by_id:
            source = new_by_id[record_id]
            path_value = clean(source["local_path"])
            expected_hash = clean(source["sha256"])
            image_origin = "CDC_NEW_CANDIDATE"

    # Europe PMC zinc figures: match PMCID and figure number.
    else:
        pmcid = clean(final_row.get("pmcid", ""))
        fig = figure_number(final_row.get("figure", ""))

        if not pmcid:
            match = re.search(r"PMC\d+", record_id, re.I)
            pmcid = match.group(0) if match else ""

        if fig is None:
            fig_match = re.search(r"FIG(\d+)", record_id, re.I)
            fig = int(fig_match.group(1)) if fig_match else None

        source = zinc_by_key.get((pmcid, fig))

        if source is not None:
            path_value = clean(source["local_path"])
            expected_hash = clean(source["sha256"])
            image_origin = "EUROPE_PMC_ZINC"

    path = resolve_path(path_value)

    file_exists = bool(path and path.is_file())
    image_valid = False
    actual_hash = ""
    image_error = ""

    if file_exists:
        try:
            with Image.open(path) as img:
                img.verify()
            actual_hash = sha256_file(path)
            image_valid = True
        except Exception as exc:
            image_error = str(exc)

    hash_matches = (
        bool(expected_hash)
        and bool(actual_hash)
        and expected_hash.lower() == actual_hash.lower()
    )

    approval = clean(final_row.get("training_approval_final", ""))
    final_decision = clean(final_row.get("final_training_decision", ""))

    records.append({
        "source_record_id": record_id,
        "source_family": source_family,
        "target_class": target_class,
        "source_patient_group": clean(
            final_row.get("source_patient_group", "")
        ),
        "patient_group_confidence": clean(
            final_row.get("patient_group_confidence", "")
        ),
        "modality": clean(
            final_row.get("assigned_modality_group", "")
        ),
        "clinical_evidence_category": clean(
            final_row.get("clinical_evidence_category", "")
        ),
        "clinical_review_decision": clean(
            final_row.get("clinical_review_decision", "")
        ),
        "figure_credit_review": clean(
            final_row.get("figure_credit_review", "")
        ),
        "rights_decision": clean(final_row.get("review_decision", "")),
        "training_approval_final": approval,
        "final_training_decision": final_decision,
        "image_origin": image_origin,
        "image_path": path_value,
        "file_exists": file_exists,
        "image_valid": image_valid,
        "expected_sha256": expected_hash,
        "actual_sha256": actual_hash,
        "sha256_matches": hash_matches,
        "image_error": image_error,
        "image_verified": bool(file_exists and image_valid and hash_matches),
        "clinical_and_rights_reviewed": False,
        "training_approved": approval.lower() == "yes",
    })

manifest = pd.DataFrame(records)

# Fail closed: every candidate must resolve to a valid file and matching hash.
unresolved = manifest.loc[~manifest["image_verified"]]

manifest.to_csv(OUTPUT_FILE, index=False, encoding="utf-8-sig")

lines = [
    "CONSOLIDATED TRAINING CANDIDATE MANIFEST",
    "=" * 65,
    f"Matrix candidate IDs: {len(class_by_id)}",
    f"Manifest records: {len(manifest)}",
    f"Image files existing: {int(manifest['file_exists'].sum())}",
    f"Valid images: {int(manifest['image_valid'].sum())}",
    f"Matching SHA-256: {int(manifest['sha256_matches'].sum())}",
    f"Fully image verified: {int(manifest['image_verified'].sum())}",
    f"Clinical and rights reviewed: "
    f"{int(manifest['clinical_and_rights_reviewed'].sum())}",
    f"Training approved: {int(manifest['training_approved'].sum())}",
    "",
    "IMAGE ORIGIN COUNTS",
    manifest["image_origin"].replace("", "UNRESOLVED").value_counts().to_string(),
    "",
    "TARGET CLASS COUNTS",
    manifest.groupby("target_class").size().to_string(),
    "",
    "IMAGE VERIFICATION FAILURES",
]

if unresolved.empty:
    lines.append("None")
else:
    lines.extend(
        unresolved[
            ["source_record_id", "image_origin", "image_path",
             "expected_sha256", "actual_sha256", "image_error"]
        ].to_string(index=False).splitlines()
    )

lines += [
    "",
    "TRAINING GATE",
    "CLOSED: no record has final training approval.",
    "This manifest does not grant clinical, licensing, or patient-level approval.",
]

REPORT_FILE.write_text("\n".join(lines), encoding="utf-8")

print("\n".join(lines))
print("\nSaved manifest:", OUTPUT_FILE)
print("Saved report:", REPORT_FILE)

if len(manifest) != 50:
    raise SystemExit("STOP: manifest does not contain exactly 50 records.")

if not unresolved.empty:
    raise SystemExit(
        f"STOP: {len(unresolved)} records failed image verification. "
        "Do not train."
    )

print("\nIMAGE MANIFEST VALIDATION: PASS")
print("TRAINING APPROVAL: STILL CLOSED")
