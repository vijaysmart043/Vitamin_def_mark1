
from pathlib import Path
import hashlib
import pandas as pd
from PIL import Image

source = Path(
    "research/metrics/patient_level_split_register_v2.csv"
)

df = pd.read_csv(source, dtype=str).fillna("")

results = []

for _, row in df.iterrows():
    path_text = row.get("verified_local_image_path", "").strip()

    if not path_text:
        continue

    path = Path(path_text)

    record = {
        "source_record_id": row.get("source_record_id", ""),
        "source_family": row.get("source_family", ""),
        "path": str(path),
        "valid_image": False,
        "sha256": "",
        "width": 0,
        "height": 0,
        "error": ""
    }

    try:
        with Image.open(path) as img:
            img.verify()

        with Image.open(path) as img:
            record["width"], record["height"] = img.size
            record["valid_image"] = True

        record["sha256"] = hashlib.sha256(
            path.read_bytes()
        ).hexdigest()

    except Exception as exc:
        record["error"] = str(exc)

    results.append(record)

audit = pd.DataFrame(results)

output = Path(
    "research/metrics/final_source_image_integrity_audit.csv"
)
audit.to_csv(output, index=False)

print("\n========== FINAL IMAGE INTEGRITY AUDIT ==========")
print("Inventory records:", len(df))
print("Files inspected:", len(audit))
print("Valid images:", audit["valid_image"].sum())
print("Invalid images:", (~audit["valid_image"]).sum())

print("\nSOURCE COUNTS:")
print(audit.groupby("source_family")["valid_image"].agg(
    ["count", "sum"]
).to_string())

print("\nDUPLICATE HASH GROUPS:")
duplicates = audit[
    audit.duplicated("sha256", keep=False)
].sort_values("sha256")

if duplicates.empty:
    print("No exact duplicate hashes.")
else:
    print(
        duplicates[
            ["source_record_id", "source_family", "sha256"]
        ].to_string(index=False)
    )

print("\nTRAINING APPROVAL:")
print(df["training_approval_final"].value_counts().to_string())

print("\nOUTPUT:", output)
