
import pandas as pd
from pathlib import Path

source = Path(
    "research/metrics/modality_audit/"
    "cdc_master_patient_review.csv"
)

output = Path(
    "research/metrics/modality_audit/"
    "cdc_expanded_patient_review.csv"
)

df = pd.read_csv(source)

if "phil_id" not in df.columns:
    raise ValueError("phil_id column is missing")

df["phil_id"] = pd.to_numeric(
    df["phil_id"], errors="raise"
).astype(int)

# Add the six newly inspected CDC records.
new_ids = [14662, 21255, 19452, 28700, 21257, 4001]

for pid in new_ids:
    if pid not in df["phil_id"].values:
        df = pd.concat([
            df,
            pd.DataFrame([{"phil_id": pid}])
        ], ignore_index=True)

# Initialize or preserve patient group fields.
if "patient_group" not in df.columns:
    df["patient_group"] = ""

if "patient_relationship_evidence" not in df.columns:
    df["patient_relationship_evidence"] = ""

if "training_approval" not in df.columns:
    df["training_approval"] = "No"

groups = {
    6180: (
        "PATIENT_GROUP_6180_6188",
        "CDC caption confirms same infant as PHIL 6188"
    ),
    6902: (
        "PATIENT_GROUP_6901_6902",
        "CDC caption confirms same child as PHIL 6901"
    ),
    6898: (
        "PATIENT_GROUP_6898_6899",
        "CDC PHIL 6899 caption identifies closer view of same child"
    ),
    21259: (
        "POSSIBLE_CASE_21259_21260",
        "Possible relationship; not confirmed"
    ),
    21260: (
        "POSSIBLE_CASE_21259_21260",
        "Possible relationship; not confirmed"
    ),
    6904: (
        "GROUP_PHOTO_6904",
        "Group photograph; individual identities not established"
    ),
    6898: (
        "PATIENT_GROUP_6898_6899",
        "CDC PHIL 6899 caption identifies closer view of same child"
    )
}

# Apply known relationships.
for pid, (group, evidence) in groups.items():
    mask = df["phil_id"] == pid
    df.loc[mask, "patient_group"] = group
    df.loc[mask, "patient_relationship_evidence"] = evidence

# Add related records that are not downloaded in the collection.
related = [
    {
        "phil_id": 6188,
        "patient_group": "PATIENT_GROUP_6180_6188",
        "patient_relationship_evidence": "Confirmed follow-up of PHIL 6180"
    },
    {
        "phil_id": 6901,
        "patient_group": "PATIENT_GROUP_6901_6902",
        "patient_relationship_evidence": "Confirmed same child as PHIL 6902"
    },
    {
        "phil_id": 6899,
        "patient_group": "PATIENT_GROUP_6898_6899",
        "patient_relationship_evidence": "Closer view of child in PHIL 6898"
    },
    {
        "phil_id": 6903,
        "patient_group": "GROUP_PHOTO_6903",
        "patient_relationship_evidence": "Group photograph; individual identities unknown"
    }
]

for record in related:
    mask = df["phil_id"] == record["phil_id"]

    if mask.any():
        for column, value in record.items():
            if column != "phil_id":
                df.loc[mask, column] = value
    else:
        df = pd.concat([
            df,
            pd.DataFrame([record])
        ], ignore_index=True)

df["training_approval"] = "No"

df = df.sort_values("phil_id").reset_index(drop=True)

df.to_csv(output, index=False)

print("CDC EXPANDED PATIENT REVIEW")
print("Unique PHIL records:", df["phil_id"].nunique())
print("Confirmed patient groups:")
print(
    df[df["patient_group"].astype(str).str.startswith(
        "PATIENT_GROUP"
    )][["phil_id", "patient_group"]].to_string(index=False)
)
print("\nTRAINING APPROVAL:")
print(df["training_approval"].value_counts().to_string())
print("\nSAVED:", output)
