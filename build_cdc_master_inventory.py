
from pathlib import Path
import pandas as pd
import re

old_file = Path(
    "research/metrics/cdc_verified_collection/"
    "cdc_source_verification.csv"
)

new_file = Path(
    "research/metrics/cdc_candidate_collection/"
    "cdc_candidate_source_details.csv"
)

output_dir = Path("research/metrics/modality_audit")
output_dir.mkdir(parents=True, exist_ok=True)


def classify_modality(text):
    text = str(text).lower()

    microscopy_terms = [
        "photomicrograph",
        "histopatholog",
        "bone marrow",
        "blood sample",
        "blood smear",
        "erythrocyte",
        "spinal cord",
        "muscle fibers",
        "microscopic",
        "microscopy",
        "tissue sample",
        "intestinal epithelial",
    ]

    if any(term in text for term in microscopy_terms):
        return "Microscopy / Histopathology"

    clinical_terms = [
        "photograph",
        "frontal view",
        "face",
        "skin",
        "tongue",
        "lips",
        "gums",
        "neck and chest",
        "patient",
        "child",
        "eye",
    ]

    if any(term in text for term in clinical_terms):
        return "Clinical Photograph"

    return "Unclassified / Manual Review"


records = []

# Earlier CDC collection
if old_file.exists():
    old = pd.read_csv(old_file)

    for _, row in old.iterrows():
        label = str(row.get("verified_label", ""))
        image_type = str(row.get("image_type", ""))
        patient_group = str(row.get("patient_group", ""))

        modality = (
            image_type
            if image_type.strip()
            else classify_modality(label)
        )

        records.append({
            "phil_id": row.get("phil_id", ""),
            "collection": "Earlier CDC collection",
            "source_label": label,
            "label_type": row.get("label_type", ""),
            "modality_candidate": modality,
            "patient_group": patient_group,
            "source_description": "",
            "copyright_status": row.get("copyright_status", ""),
            "attribution": row.get("attribution", ""),
            "training_decision": row.get("training_decision", ""),
            "training_approved": row.get("training_approved", "No"),
            "manual_review_required": "Yes"
        })
else:
    print("MISSING:", old_file)


# Newer CDC candidate collection
if new_file.exists():
    new = pd.read_csv(new_file)

    for _, row in new.iterrows():
        description = str(row.get("page_text", ""))

        caption_match = re.search(
            r"Caption:\s*(.*?)(?=High Resolution:|Content Provider\(s\):|Creation Date:|Photo Credit:|Links:|Categories:|Copyright Restrictions:)",
            description,
            flags=re.IGNORECASE
        )

        caption = (
            caption_match.group(1).strip()
            if caption_match else description[:1500]
        )

        copyright_match = re.search(
            r"Copyright Restrictions:\s*(.*?)(?=Add to My Pictures|PHIL Home|Skip Navigation)",
            description,
            flags=re.IGNORECASE
        )

        copyright_text = (
            copyright_match.group(1).strip()
            if copyright_match else "Not extracted; verify page"
        )

        records.append({
            "phil_id": row.get("phil_id", ""),
            "collection": "New CDC candidate collection",
            "source_label": "Requires manual label verification",
            "label_type": "Caption-based candidate",
            "modality_candidate": classify_modality(caption),
            "patient_group": "Unknown - investigate",
            "source_description": caption,
            "copyright_status": copyright_text,
            "attribution": "CDC; check individual photographer credit",
            "training_decision": "Candidate - pending review",
            "training_approved": "No",
            "manual_review_required": "Yes"
        })
else:
    print("MISSING:", new_file)


df = pd.DataFrame(records)

if df.empty:
    print("No records found.")
    raise SystemExit(1)

df["phil_id"] = df["phil_id"].astype(str)

df.to_csv(
    output_dir / "cdc_master_modality_inventory.csv",
    index=False
)

print("\nTOTAL RECORDS:", len(df))
print("\nMODALITY COUNTS:")
print(df["modality_candidate"].value_counts().to_string())

print("\nCOLLECTION COUNTS:")
print(df["collection"].value_counts().to_string())

print("\nRECORDS BY MODALITY:")
for modality, group in df.groupby("modality_candidate"):
    print("\n", modality)
    print("PHIL IDs:", ", ".join(group["phil_id"].tolist()))

print("\nTRAINING APPROVED:")
print(df["training_approved"].value_counts().to_string())

print(
    "\nOUTPUT:",
    output_dir / "cdc_master_modality_inventory.csv"
)
