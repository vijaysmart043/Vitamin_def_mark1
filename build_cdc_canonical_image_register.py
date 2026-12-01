
from pathlib import Path
import hashlib
import pandas as pd

root = Path("dataset/external_sources")

audit_path = Path(
    "research/metrics/cdc_image_path_resolution_audit.csv"
)

ambiguous_path = Path(
    "research/metrics/cdc_consolidated_inventory_v2.csv"
)

audit = pd.read_csv(audit_path, dtype=str).fillna("")

# Source priority for canonical copies.
priority = [
    "cdc_verified_collection",
    "cdc_candidate_collection",
    "cdc_protein_expansion",
    "cdc_phil_review",
    "cdc_candidate_collection"
]

def file_hash(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

records = []

for _, row in audit.iterrows():
    phil_id = str(row["phil_id"]).strip()

    matches = [
        Path(p.strip())
        for p in row["matched_paths"].split("|")
        if p.strip()
    ]

    valid = [p for p in matches if p.exists() and p.is_file()]

    if not valid:
        records.append({
            "phil_id": phil_id,
            "canonical_path": "",
            "sha256": "",
            "duplicate_copy_count": 0,
            "path_status": "NO_LOCAL_FILE"
        })
        continue

    # Sort by preferred source folder, then stable path.
    def rank(path):
        parts = path.parts
        for i, folder in enumerate(priority):
            if folder in parts:
                return (i, str(path).lower())
        return (len(priority), str(path).lower())

    valid.sort(key=rank)
    canonical = valid[0]
    hashes = {file_hash(p) for p in valid}

    if len(hashes) == 1:
        status = (
            "UNIQUE_FILE"
            if len(valid) == 1
            else "EXACT_DUPLICATES_CANONICAL_SELECTED"
        )
    else:
        status = "CONFLICT_DIFFERENT_FILE_HASHES"

    records.append({
        "phil_id": phil_id,
        "canonical_path": str(canonical),
        "sha256": file_hash(canonical),
        "duplicate_copy_count": len(valid) - 1,
        "path_status": status
    })

out = pd.DataFrame(records)

output = Path(
    "research/metrics/cdc_canonical_image_register.csv"
)
output.parent.mkdir(parents=True, exist_ok=True)
out.to_csv(output, index=False)

print("\n========== CANONICAL IMAGE REGISTER ==========")
print("PHIL records:", len(out))
print("\nPATH STATUS:")
print(out["path_status"].value_counts().to_string())

print("\nDUPLICATE COPIES:", out["duplicate_copy_count"].sum())
print("CANONICAL FILES:", out["canonical_path"].ne("").sum())
print(
    "HASH CONFLICTS:",
    (out["path_status"] == "CONFLICT_DIFFERENT_FILE_HASHES").sum()
)
print("\nOUTPUT:", output)
print("Original images were not modified.")
