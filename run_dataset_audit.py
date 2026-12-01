from pathlib import Path
from collections import defaultdict
from PIL import Image
import pandas as pd
import hashlib
import json
import time

# ==========================================
# PROJECT CONFIGURATION
# ==========================================

PROJECT = Path(".")
KAGGLE = PROJECT / "dataset/raw_kaggle/dataset"
CDC = PROJECT / "dataset/external_sources/cdc_phil_review"

REPORTS = PROJECT / "research/metrics"
REPORTS.mkdir(parents=True, exist_ok=True)

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}

start_time = time.time()

records = []
errors = []

print("=" * 65)
print("VITAMIN DEFICIENCY DATASET AUDIT")
print("=" * 65)


# ==========================================
# SHA256 FUNCTION
# ==========================================

def calculate_hash(path):
    digest = hashlib.sha256()

    with open(path, "rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)

    return digest.hexdigest()


# ==========================================
# LOAD CDC METADATA
# ==========================================

cdc_metadata = {}

metadata_path = REPORTS / "cdc_verified_metadata.csv"

if metadata_path.exists():
    metadata = pd.read_csv(metadata_path)

    for _, row in metadata.iterrows():
        cdc_metadata[int(row["phil_id"])] = row.to_dict()


# ==========================================
# SCAN IMAGE SOURCES
# ==========================================

sources = [
    ("Kaggle", KAGGLE),
    ("CDC", CDC)
]

for source_name, source_root in sources:

    print(f"\nScanning source: {source_name}")

    if not source_root.exists():
        print("WARNING: Source folder not found:", source_root)
        continue

    files = [
        p for p in source_root.rglob("*")
        if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
    ]

    print("Image files found:", len(files))

    for index, path in enumerate(files, start=1):

        try:
            # Read image dimensions
            with Image.open(path) as image:
                width, height = image.size
                image_format = image.format
                image.verify()

            # Determine original folder label
            if source_name == "Kaggle":
                label = path.relative_to(source_root).parts[0]
                modality = "Unverified image modality"
                approval = "Not approved"

            else:
                label = "CDC reference image"
                modality = "Requires manual review"
                approval = "Reference only"

                try:
                    phil_id = int(path.name.split("_")[1])
                    details = cdc_metadata.get(phil_id, {})

                    label = details.get(
                        "documented_association",
                        label
                    )

                    modality = details.get(
                        "modality",
                        modality
                    )

                except (ValueError, IndexError):
                    pass

            file_hash = calculate_hash(path)

            records.append({
                "source": source_name,
                "filename": path.name,
                "filepath": str(path.resolve()),
                "folder_label": label,
                "modality": modality,
                "width": width,
                "height": height,
                "format": image_format,
                "file_size_bytes": path.stat().st_size,
                "sha256": file_hash,
                "training_approval": approval
            })

        except Exception as error:
            errors.append({
                "source": source_name,
                "filepath": str(path.resolve()),
                "error": str(error)
            })

        if index % 1000 == 0:
            print(f"Processed {index}/{len(files)} images")


# ==========================================
# CREATE IMAGE INVENTORY
# ==========================================

df = pd.DataFrame(records)

if df.empty:
    raise RuntimeError("No valid images were found.")

inventory_path = REPORTS / "complete_image_inventory.csv"
df.to_csv(inventory_path, index=False)

print("\nValid images:", len(df))


# ==========================================
# CLASS COUNTS
# ==========================================

class_counts = (
    df[df["source"] == "Kaggle"]
    .groupby("folder_label")
    .size()
    .reset_index(name="image_count")
)

class_counts.to_csv(
    REPORTS / "audited_class_counts.csv",
    index=False
)


# ==========================================
# EXACT DUPLICATE ANALYSIS
# ==========================================

hash_groups = defaultdict(list)

for _, row in df.iterrows():
    hash_groups[row["sha256"]].append(row)

duplicate_records = []
conflict_records = []

for file_hash, group in hash_groups.items():

    if len(group) > 1:

        labels = sorted(set(
            str(item["folder_label"]) for item in group
        ))

        duplicate_records.append({
            "sha256": file_hash,
            "number_of_files": len(group),
            "labels": " | ".join(labels),
            "filepaths": " | ".join(
                item["filepath"] for item in group
            )
        })

        if len(labels) > 1:
            conflict_records.append({
                "sha256": file_hash,
                "number_of_files": len(group),
                "conflicting_labels": " | ".join(labels),
                "filepaths": " | ".join(
                    item["filepath"] for item in group
                )
            })

pd.DataFrame(duplicate_records).to_csv(
    REPORTS / "audited_exact_duplicates.csv",
    index=False
)

pd.DataFrame(conflict_records).to_csv(
    REPORTS / "audited_cross_class_conflicts.csv",
    index=False
)


# ==========================================
# SMALL IMAGE ANALYSIS
# ==========================================

small_images = df[
    (df["width"] < 100) |
    (df["height"] < 100)
]

small_images.to_csv(
    REPORTS / "audited_small_images.csv",
    index=False
)


# ==========================================
# CORRUPTED IMAGE REPORT
# ==========================================

pd.DataFrame(errors).to_csv(
    REPORTS / "audited_corrupted_images.csv",
    index=False
)


# ==========================================
# SOURCE INVENTORY STATUS
# ==========================================

source_inventory = REPORTS / "14_class_source_inventory.csv"

if source_inventory.exists():
    targets = pd.read_csv(source_inventory)

    targets["audited_kaggle_count"] = targets[
        "target_class"
    ].map(
        class_counts.set_index("folder_label")["image_count"]
    ).fillna(0).astype(int)

    targets.to_csv(
        REPORTS / "14_class_audit_status.csv",
        index=False
    )


# ==========================================
# SUMMARY
# ==========================================

summary = {
    "total_valid_images": len(df),
    "kaggle_images": int((df["source"] == "Kaggle").sum()),
    "cdc_reference_images": int((df["source"] == "CDC").sum()),
    "corrupted_images": len(errors),
    "exact_duplicate_groups": len(duplicate_records),
    "cross_class_duplicate_groups": len(conflict_records),
    "small_images": len(small_images),
    "kaggle_class_count": len(class_counts),
    "training_approved_by_this_audit": 0,
    "elapsed_seconds": round(time.time() - start_time, 2)
}

with open(REPORTS / "dataset_audit_summary.json", "w") as file:
    json.dump(summary, file, indent=4)


# ==========================================
# DISPLAY RESULTS
# ==========================================

print("\n" + "=" * 65)
print("DATASET AUDIT SUMMARY")
print("=" * 65)

for key, value in summary.items():
    print(f"{key}: {value}")

print("\nKAGGLE CLASS COUNTS:")
print(class_counts.to_string(index=False))

print("\nREPORTS SAVED IN:", REPORTS.resolve())
print("=" * 65)
print("AUDIT COMPLETED")
