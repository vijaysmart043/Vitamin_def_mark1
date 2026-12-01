import csv
import hashlib
from pathlib import Path
from PIL import Image

image_dir = Path("dataset/external_sources/cdc_verified_collection")
original_manifest = Path("research/metrics/cdc_verified_collection/verified_source_manifest.csv")
repair_manifest = Path("research/metrics/cdc_verified_collection/repaired_download_manifest.csv")
output_file = Path("research/metrics/cdc_verified_collection/cdc_image_integrity_audit.csv")

with original_manifest.open(newline="", encoding="utf-8-sig") as f:
    original_rows = list(csv.DictReader(f))

with repair_manifest.open(newline="", encoding="utf-8-sig") as f:
    repaired_rows = list(csv.DictReader(f))

repair_lookup = {row["phil_id"]: row for row in repaired_rows}

results = []

for row in original_rows:
    pid = row["phil_id"]

    if pid in repair_lookup:
        repaired = repair_lookup[pid]
        row["source_url"] = repaired["image_url"]
        row["download_status"] = repaired["download_status"]
        row["local_path"] = repaired["local_path"]
        row["image_bytes"] = repaired["image_bytes"]

    path = Path(row["local_path"]) if row.get("local_path") else None

    result = {
        "phil_id": pid,
        "documented_subject": row.get("documented_subject", ""),
        "target_class": row.get("target_class", ""),
        "patient_group": row.get("patient_group", "Unknown"),
        "source_url": row.get("source_url", ""),
        "local_path": str(path) if path else "",
        "integrity_status": "MISSING",
        "width": "",
        "height": "",
        "format": "",
        "sha256": "",
        "training_approved": "No"
    }

    if path and path.exists():
        try:
            with Image.open(path) as img:
                img.verify()

            with Image.open(path) as img:
                result["width"], result["height"] = img.size
                result["format"] = img.format

            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            result["sha256"] = digest
            result["integrity_status"] = "VALID"

        except Exception as error:
            result["integrity_status"] = f"INVALID: {error}"

    results.append(result)

hash_groups = {}
for row in results:
    if row["sha256"]:
        hash_groups.setdefault(row["sha256"], []).append(row["phil_id"])

for row in results:
    row["duplicate_group"] = ";".join(hash_groups[row["sha256"]]) if row["sha256"] else ""

output_file.parent.mkdir(parents=True, exist_ok=True)

with output_file.open("w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=results[0].keys())
    writer.writeheader()
    writer.writerows(results)

print("\nCDC IMAGE INTEGRITY AUDIT")
print("Records:", len(results))
print("Valid images:", sum(r["integrity_status"] == "VALID" for r in results))
print("Missing/invalid:", sum(r["integrity_status"] != "VALID" for r in results))
print("Unique SHA-256 hashes:", len(set(r["sha256"] for r in results if r["sha256"])))
print("\nIMAGE DETAILS")

for row in results:
    print(
        f'PHIL {row["phil_id"]}: {row["integrity_status"]} | '
        f'{row["width"]}x{row["height"]} | '
        f'{row["format"]} | SHA256: {row["sha256"][:16]}'
    )

print("\nDUPLICATE GROUPS")
for digest, ids in hash_groups.items():
    if len(ids) > 1:
        print("Same image:", ", ".join(ids))

print("\nAudit saved:", output_file)
