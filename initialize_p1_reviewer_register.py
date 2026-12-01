
from pathlib import Path
import pandas as pd

SOURCE = Path(
    "research/metrics/p1_evidence_review_packet.csv"
)

OUTPUT = Path(
    "research/metrics/p1_manual_reviewer_register.csv"
)

if not SOURCE.exists():
    raise FileNotFoundError(
        f"Source packet not found: {SOURCE}"
    )

df = pd.read_csv(SOURCE, dtype=str).fillna("")


def get_value(row, *columns):
    for column in columns:
        value = str(row.get(column, "")).strip()
        if value:
            return value
    return ""


records = []

for _, row in df.iterrows():

    record_id = get_value(
        row, "source_record_id"
    )

    target = get_value(
        row,
        "effective_target_class",
        "clinical_proposed_target_class_priority",
        "target_class_priority"
    )

    record = {
        "source_record_id": record_id,
        "target_class": target,

        "patient_group": get_value(
            row,
            "source_patient_group_priority",
            "source_patient_group_source"
        ),

        "patient_confidence": get_value(
            row,
            "patient_group_confidence_priority",
            "patient_group_confidence_source"
        ),

        "modality": get_value(
            row,
            "assigned_modality_group_priority",
            "assigned_modality_group_source"
        ),

        "image_status": get_value(
            row,
            "final_image_status_priority",
            "final_image_status_source"
        ),

        "clinical_evidence": get_value(
            row,
            "clinical_evidence_category_priority",
            "label_evidence_priority"
        ),

        "clinical_review_reason": get_value(
            row,
            "clinical_clinical_review_reason_priority",
            "clinical_context_priority"
        ),

        "licence": get_value(
            row,
            "licence_x_priority",
            "licence_y_priority",
            "copyright_status_priority"
        ),

        "figure_credit_status": get_value(
            row,
            "figure_credit_review_priority"
        ),

        "sha256": get_value(
            row,
            "sha256_priority",
            "sha256_source"
        ),

        # Manual reviewer fields: intentionally blank
        "reviewer_caption_verified": "",
        "reviewer_diagnosis_verified": "",
        "reviewer_licence_verified": "",
        "reviewer_figure_credit_verified": "",
        "reviewer_patient_identity_verified": "",
        "reviewer_modality_suitable": "",
        "reviewer_final_decision": "HOLD",
        "reviewer_notes": "",

        # No image is automatically approved
        "training_approval": "NO",
        "review_status": "PENDING"
    }

    records.append(record)


result = pd.DataFrame(records)

if result["source_record_id"].duplicated().any():
    raise ValueError("Duplicate source record IDs detected.")

if len(result) != 8:
    raise ValueError(
        f"Expected 8 P1 records, found {len(result)}"
    )

OUTPUT.parent.mkdir(
    parents=True,
    exist_ok=True
)

result.to_csv(
    OUTPUT,
    index=False,
    encoding="utf-8-sig"
)

print("\n========== P1 REVIEWER REGISTER ==========")
print("Records:", len(result))
print("Unique source IDs:", result["source_record_id"].nunique())

print("\nTARGET CLASS COUNTS:")
print(result["target_class"].value_counts().to_string())

print("\nINITIAL REVIEW DECISIONS:")
print(result["reviewer_final_decision"].value_counts().to_string())

print("\nTRAINING APPROVAL:")
print(result["training_approval"].value_counts().to_string())

print("\nOUTPUT:")
print(OUTPUT)

print("\nREGISTER CREATED SUCCESSFULLY")
