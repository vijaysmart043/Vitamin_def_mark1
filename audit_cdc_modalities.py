
from pathlib import Path
import pandas as pd
import re

source_files = [
    "research/metrics/cdc_candidate_collection/cdc_candidate_source_details.csv",
    "research/metrics/cdc_verified_collection/cdc_source_verification.csv",
]

output_dir = Path("research/metrics/modality_audit")
output_dir.mkdir(parents=True, exist_ok=True)

records = []

def classify_modality(text):
    text = str(text).lower()

    if any(x in text for x in [
        "photomicrograph", "bone marrow", "blood smear",
        "erythrocyte", "spinal cord", "histopathologic",
        "muscle fibers", "microscopy"
    ]):
        return "Microscopy / Histopathology"

    if any(x in text for x in [
        "frontal view", "face", "skin", "tongue",
        "lips", "gums", "neck and chest", "patient's face"
    ]):
        return "Clinical Photograph"

    return "Unclassified / Review Required"

for file in source_files:
    path = Path(file)

    if not path.exists():
        print("MISSING:", file)
        continue

    df = pd.read_csv(path)

    for _, row in df.iterrows():
        text = " ".join(
            str(row.get(col, ""))
            for col in ["page_text", "caption", "description", "title"]
        )

        records.append({
            "source_file": file,
            "phil_id": row.get("phil_id", row.get("PHIL_ID", "")),
            "source_text": text[:1500],
            "modality_candidate": classify_modality(text),
            "manual_review_required": "Yes"
        })

result = pd.DataFrame(records)

if not result.empty:
    result.to_csv(
        output_dir / "cdc_modality_inventory.csv",
        index=False
    )

    print("\nTOTAL RECORDS:", len(result))
    print("\nMODALITY CANDIDATE COUNTS:")
    print(result["modality_candidate"].value_counts().to_string())
    print("\nOUTPUT:")
    print(output_dir / "cdc_modality_inventory.csv")
else:
    print("No records processed. Check source file paths.")
