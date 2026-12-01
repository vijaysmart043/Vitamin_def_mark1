import csv
from pathlib import Path

file_path = Path(
    "research/metrics/cdc_verified_collection/cdc_source_verification.csv"
)

with file_path.open(newline="", encoding="utf-8-sig") as f:
    rows = list(csv.DictReader(f))

corrections = {
    "1701": {
        "patient_group": "PHIL_1701",
        "training_decision": "Candidate - pending further review"
    },
    "6180": {
        "patient_group": "PHIL_6180; related follow-up PHIL_6188",
        "training_decision": "Exclude from single-label training; multi-label"
    },
    "2435": {
        "patient_group": "PHIL_2435",
        "training_decision": "Candidate - pending further review"
    },
    "21260": {
        "patient_group": "POSSIBLE_CASE_LINK_21259_21260_UNCONFIRMED",
        "training_decision": "Hold - patient relationship requires verification"
    },
    "21259": {
        "patient_group": "POSSIBLE_CASE_LINK_21259_21260_UNCONFIRMED",
        "training_decision": "Hold - patient relationship requires verification"
    },
    "6902": {
        "patient_group": "SAME_PATIENT_AS_PHIL_6901",
        "training_decision": "Hold - linked patient record"
    },
    "6904": {
        "patient_group": "MULTIPLE_CHILDREN_GROUP_PHOTOGRAPH",
        "training_decision": "Exclude from ordinary single-patient classification"
    },
    "6898": {
        "patient_group": "TWO_CHILDREN_GROUP_PHOTOGRAPH",
        "training_decision": "Exclude from ordinary single-patient classification"
    }
}

for row in rows:
    pid = row["phil_id"]
    if pid in corrections:
        row.update(corrections[pid])

    row["copyright_status"] = "CDC PHIL page states public domain"
    row["photo_credit_status"] = "Check individual page; blank where not supplied"
    row["training_approved"] = "No"

with file_path.open("w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=rows[0].keys())
    writer.writeheader()
    writer.writerows(rows)

print("METADATA CORRECTIONS SAVED")
print("Records:", len(rows))
print("Training-approved images:", 0)
print("File:", file_path)
