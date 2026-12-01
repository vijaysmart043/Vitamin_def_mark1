
import pandas as pd
from pathlib import Path

source = Path(
    "research/metrics/modality_audit/"
    "cdc_expanded_patient_review.csv"
)

output = Path(
    "research/metrics/modality_audit/"
    "cdc_expanded_patient_review.csv"
)

df = pd.read_csv(source)

df["phil_id"] = pd.to_numeric(
    df["phil_id"], errors="raise"
).astype(int)

# Fill missing patient groups conservatively.
for index, row in df.iterrows():
    pid = row["phil_id"]

    if pd.isna(row["patient_group"]) or not str(
        row["patient_group"]
    ).strip():
        df.at[index, "patient_group"] = f"UNKNOWN_{pid}"

    if pd.isna(row["patient_relationship_evidence"]) or not str(
        row["patient_relationship_evidence"]
    ).strip():
        df.at[index, "patient_relationship_evidence"] = (
            "No verified patient relationship; identity unknown"
        )

# Explicitly preserve group-photo exclusions.
group_notes = {
    6903: "Group photograph; individual identities unknown",
    6904: "Group photograph; individual identities not established"
}

for pid, note in group_notes.items():
    mask = df["phil_id"] == pid
    df.loc[mask, "patient_group"] = f"GROUP_PHOTO_{pid}"
    df.loc[mask, "patient_relationship_evidence"] = note

# No records are approved for training at this stage.
df["training_approval"] = "No"

df = df.drop_duplicates(subset=["phil_id"])
df = df.sort_values("phil_id").reset_index(drop=True)

df.to_csv(output, index=False)

print("========== REPAIRED PATIENT REVIEW ==========")
print("Unique records:", df["phil_id"].nunique())
print("Missing patient groups:", df["patient_group"].isna().sum())
print(
    "Missing relationship evidence:",
    df["patient_relationship_evidence"].isna().sum()
)
print("\nPATIENT GROUP COUNTS:")
print(df["patient_group"].value_counts().to_string())
print("\nTRAINING APPROVAL:")
print(df["training_approval"].value_counts().to_string())
print("\nSAVED:", output)
