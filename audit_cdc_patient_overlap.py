
from pathlib import Path
import pandas as pd
import hashlib
from PIL import Image
from collections import defaultdict

inventory = Path(
    "research/metrics/modality_audit/"
    "cdc_master_modality_inventory.csv"
)

image_roots = [
    Path("dataset/external_sources/cdc_candidate_collection"),
    Path("dataset/external_sources/cdc_verified_collection"),
]

df = pd.read_csv(inventory)
hash_groups = defaultdict(list)
results = []

for _, row in df.iterrows():
    phil_id = str(row["phil_id"]).replace(".0", "")
    matches = []

    for root in image_roots:
        if root.exists():
            matches.extend(
                p for p in root.rglob("*")
                if p.is_file()
                and phil_id in p.stem
                and p.suffix.lower() in [".jpg", ".jpeg", ".png"]
            )

    if not matches:
        results.append({
            "phil_id": phil_id,
            "image_file": "NOT FOUND",
            "sha256": "",
            "dimensions": "",
            "patient_group": row.get("patient_group", ""),
            "modality": row.get("modality_candidate", "")
        })
        continue

    for path in matches:
        digest = hashlib.sha256(path.read_bytes()).hexdigest()

        try:
            with Image.open(path) as img:
                dimensions = f"{img.width}x{img.height}"
        except Exception:
            dimensions = "IMAGE ERROR"

        hash_groups[digest].append(phil_id)

        results.append({
            "phil_id": phil_id,
            "image_file": str(path),
            "sha256": digest,
            "dimensions": dimensions,
            "patient_group": row.get("patient_group", ""),
            "modality": row.get("modality_candidate", "")
        })

output = Path("research/metrics/modality_audit")
output.mkdir(parents=True, exist_ok=True)

result_df = pd.DataFrame(results)
result_df.to_csv(
    output / "cdc_patient_overlap_audit.csv",
    index=False
)

print("INVENTORY RECORDS:", len(df))
print("IMAGE FILE RECORDS:", len(result_df))
print("MISSING IMAGES:", (result_df["image_file"] == "NOT FOUND").sum())

print("\nEXACT DUPLICATE IMAGE GROUPS:")
duplicates = {
    digest: ids
    for digest, ids in hash_groups.items()
    if len(set(ids)) > 1
}

if duplicates:
    for digest, ids in duplicates.items():
        print("PHIL IDs:", ", ".join(sorted(set(ids))))
        print("SHA256:", digest)
else:
    print("No exact duplicate image hashes detected.")

print("\nPATIENT GROUP METADATA:")
for _, row in df.iterrows():
    print(
        "PHIL", row["phil_id"],
        "| Patient group:", row.get("patient_group", ""),
        "| Modality:", row.get("modality_candidate", "")
    )

print("\nOUTPUT:")
print(output / "cdc_patient_overlap_audit.csv")
