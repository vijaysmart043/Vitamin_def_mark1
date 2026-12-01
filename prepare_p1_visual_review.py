
from pathlib import Path
import pandas as pd
from PIL import Image

REVIEW_FILE = Path(
    "research/metrics/p1_manual_reviewer_register.csv"
)

INTEGRITY_FILE = Path(
    "research/metrics/final_source_image_integrity_audit.csv"
)

OUTPUT_FILE = Path(
    "research/metrics/p1_visual_review_checklist.csv"
)

review = pd.read_csv(REVIEW_FILE, dtype=str).fillna("")
integrity = pd.read_csv(INTEGRITY_FILE, dtype=str).fillna("")

if "source_record_id" not in review.columns:
    raise ValueError("Reviewer register has no source_record_id.")

if "source_record_id" not in integrity.columns:
    raise ValueError("Integrity audit has no source_record_id.")

path_columns = [
    c for c in integrity.columns
    if any(word in c.lower() for word in ["path", "file"])
]

print("Available image path columns:", path_columns)

if not path_columns:
    raise ValueError("No image path column found in integrity audit.")

rows = []

for _, record in review.iterrows():
    source_id = record["source_record_id"]

    matches = integrity[
        integrity["source_record_id"].astype(str).str.strip()
        == source_id
    ]

    if len(matches) != 1:
        raise ValueError(
            f"{source_id}: expected one integrity record, "
            f"found {len(matches)}"
        )

    source = matches.iloc[0]

    image_path = ""

    for column in path_columns:
        value = str(source[column]).strip()

        if value and Path(value).is_file():
            image_path = value
            break

    width = ""
    height = ""
    image_valid = "NO"

    if image_path:
        try:
            with Image.open(image_path) as img:
                img.verify()

            with Image.open(image_path) as img:
                width, height = img.size

            image_valid = "YES"

        except Exception as error:
            image_valid = f"ERROR: {error}"

    rows.append({
        "source_record_id": source_id,
        "target_class": record.get("target_class", ""),
        "image_path": image_path,
        "image_file_exists": "YES" if image_path else "NO",
        "image_valid": image_valid,
        "width": width,
        "height": height,
        "visual_subject_count": "PENDING",
        "clinical_feature_visible": "PENDING",
        "image_quality": "PENDING",
        "modality_suitable": "PENDING",
        "reviewer_visual_decision": "HOLD",
        "reviewer_visual_notes": ""
    })

result = pd.DataFrame(rows)

result.to_csv(
    OUTPUT_FILE,
    index=False,
    encoding="utf-8-sig"
)

print("\n========== P1 VISUAL REVIEW CHECKLIST ==========")
print("Records:", len(result))
print("Existing image paths:",
      (result["image_file_exists"] == "YES").sum())
print("Valid images:",
      (result["image_valid"] == "YES").sum())

for _, row in result.iterrows():
    print("\n", row["source_record_id"])
    print("Class:", row["target_class"])
    print("Path:", row["image_path"] or "NOT FOUND")
    print("Dimensions:", row["width"], "x", row["height"])
    print("Valid:", row["image_valid"])

print("\nOUTPUT:", OUTPUT_FILE)
print("\nAll visual review decisions remain HOLD.")
    