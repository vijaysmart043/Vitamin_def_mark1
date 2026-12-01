
import csv
from pathlib import Path

BASE = Path("research/metrics/protein_expansion")

SOURCE_FILE = BASE / "cdc_protein_expansion_candidates.csv"
INTEGRITY_FILE = BASE / "cdc_protein_image_integrity_audit.csv"
DUPLICATE_FILE = BASE / "cdc_protein_cross_duplicate_audit.csv"

OUTPUT_FILE = BASE / "cdc_protein_expansion_master_manifest.csv"


def read_csv(path):
    with open(path, "r", encoding="utf-8-sig") as file:
        return list(csv.DictReader(file))


sources = read_csv(SOURCE_FILE)
integrity = read_csv(INTEGRITY_FILE)
duplicates = read_csv(DUPLICATE_FILE)

integrity_by_id = {
    row["phil_id"]: row for row in integrity
}

# Exact duplicate PHIL 23681 is an older copy of the same source image.
exact_duplicate_ids = set()

for row in duplicates:
    if row["exact_sha256_match"].lower() == "true":
        new_name = Path(row["new_image"]).name
        old_name = Path(row["comparison_image"]).name

        if new_name == old_name:
            exact_duplicate_ids.add(new_name)

results = []

for source in sources:
    phil_id = source["phil_id"]
    audit = integrity_by_id.get(phil_id, {})

    if phil_id == "20259":
        patient_group = "PATIENT_20259"
        patient_evidence = (
            "Separate CDC record; no link to PHIL 23680-23683 "
            "identified in this review"
        )
    else:
        patient_group = (
            "PATIENT_GROUP_23680_23681_23682_23683"
        )
        patient_evidence = (
            "CDC captions explicitly identify PHIL 23680-23683 "
            "as additional views of the same 15-month-old patient"
        )

    duplicate_status = (
        "Exact duplicate of existing PHIL 23681 file"
        if phil_id == "23681"
        else "No exact duplicate found in this audit"
    )

    results.append({
        "phil_id": phil_id,
        "source_url": source["source_url"],
        "caption": source["caption"],
        "content_provider": source["content_provider"],
        "copyright_text": source["copyright_text"],
        "patient_group": patient_group,
        "patient_relationship_evidence": patient_evidence,
        "download_status": audit.get("download_status", ""),
        "file_path": audit.get("file_path", ""),
        "file_size_bytes": audit.get("file_size_bytes", ""),
        "image_format": audit.get("format", ""),
        "width": audit.get("width", ""),
        "height": audit.get("height", ""),
        "sha256": audit.get("sha256", ""),
        "duplicate_status": duplicate_status,
        "training_approval": "No",
        "manual_review_required": "Yes"
    })

fields = list(results[0].keys()) if results else []

with open(OUTPUT_FILE, "w", newline="", encoding="utf-8-sig") as file:
    writer = csv.DictWriter(file, fieldnames=fields)
    writer.writeheader()
    writer.writerows(results)

print("\n========== PROTEIN MASTER MANIFEST ==========")
print("Source records:", len(sources))
print("Manifest records:", len(results))
print(
    "Successful image downloads:",
    sum(r["download_status"] == "SUCCESS" for r in results)
)
print(
    "Patient groups:",
    len(set(r["patient_group"] for r in results))
)
print(
    "Records with duplicate copies:",
    sum("Exact duplicate" in r["duplicate_status"] for r in results)
)
print("Training approved:", sum(
    r["training_approval"] == "Yes" for r in results
))
print("Saved:", OUTPUT_FILE)
