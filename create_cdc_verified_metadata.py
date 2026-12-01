import csv
from pathlib import Path

records = [
    {
        "phil_id": 1701,
        "verified_label": "Vitamin A deficiency",
        "label_type": "Single documented deficiency",
        "patient_group": "PHIL_1701",
        "image_type": "Clinical photograph",
        "copyright_status": "Public domain - CDC record",
        "attribution": "CDC; photographer not identified",
        "training_decision": "Candidate - pending visual review"
    },
    {
        "phil_id": 6180,
        "verified_label": "Vitamin B deficiency; Protein deficiency",
        "label_type": "Multi-label",
        "patient_group": "PHIL_6180_AND_6188",
        "image_type": "Clinical photograph",
        "copyright_status": "Public domain - CDC record",
        "attribution": "CDC; photographer not identified",
        "training_decision": "Exclude from single-label training"
    },
    {
        "phil_id": 2435,
        "verified_label": "Vitamin D deficiency",
        "label_type": "Single documented deficiency",
        "patient_group": "PHIL_2435",
        "image_type": "Clinical photograph",
        "copyright_status": "Public domain - CDC record",
        "attribution": "CDC; photographer not identified",
        "training_decision": "Candidate - pending visual review"
    },
    {
        "phil_id": 21260,
        "verified_label": "Protein deficiency - Kwashiorkor",
        "label_type": "Documented condition",
        "patient_group": "KWASHIORKOR_CLINICAL_SERIES_21259_21260",
        "image_type": "Clinical photograph",
        "copyright_status": "Public domain - CDC record",
        "attribution": "CDC; photographer not identified",
        "training_decision": "Candidate - patient-level grouping required"
    },
    {
        "phil_id": 21259,
        "verified_label": "Protein deficiency - Kwashiorkor",
        "label_type": "Documented condition",
        "patient_group": "KWASHIORKOR_CLINICAL_SERIES_21259_21260",
        "image_type": "Clinical photograph",
        "copyright_status": "Public domain - CDC record",
        "attribution": "CDC; photographer not identified",
        "training_decision": "Candidate - patient-level grouping required"
    },
    {
        "phil_id": 6902,
        "verified_label": "Protein deficiency - Kwashiorkor",
        "label_type": "Documented condition",
        "patient_group": "KWASHIORKOR_PATIENT_6901_6902",
        "image_type": "Clinical photograph",
        "copyright_status": "Public domain - CDC record",
        "attribution": "CDC; Dr. Lyle Conrad",
        "training_decision": "Candidate - linked patient record"
    },
    {
        "phil_id": 6904,
        "verified_label": "Protein deficiency - Kwashiorkor",
        "label_type": "Group photograph",
        "patient_group": "MULTIPLE_PATIENTS_6904",
        "image_type": "Group photograph",
        "copyright_status": "Public domain - CDC record",
        "attribution": "CDC; Dr. Lyle Conrad",
        "training_decision": "Exclude from ordinary single-patient classification"
    },
    {
        "phil_id": 6898,
        "verified_label": "Protein deficiency - Kwashiorkor",
        "label_type": "Group photograph",
        "patient_group": "MULTIPLE_PATIENTS_6898",
        "image_type": "Group photograph",
        "copyright_status": "Public domain - CDC record",
        "attribution": "CDC; Dr. Lyle Conrad",
        "training_decision": "Exclude from ordinary single-patient classification"
    }
]

output = Path("research/metrics/cdc_verified_collection")
output.mkdir(parents=True, exist_ok=True)

file_path = output / "cdc_source_verification.csv"

with file_path.open("w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=records[0].keys())
    writer.writeheader()
    writer.writerows(records)

print("CDC SOURCE VERIFICATION MANIFEST CREATED")
print("Records:", len(records))
print("Output:", file_path)
print("\nTraining approval remains pending for every image.")
