
import pandas as pd
from pathlib import Path

path = Path("research/metrics/new_cdc_candidate_leads.csv")
df = pd.read_csv(path, dtype=str).fillna("")

groups = {
    "21271": "RICKETS_CASE_SERIES_A",
    "21272": "RICKETS_CASE_SERIES_A",
    "21273": "RICKETS_CASE_SERIES_A",
    "21275": "RICKETS_CASE_SERIES_A",
    "21274": "RICKETS_SERIAL_XRAY_CASE",
    "21276": "ADULT_OSTEOMALACIA_CASE",
    "2436": "COMPARE_EXISTING_PHIL_2435",
    "6189": "VITAMIN_A_PATIENT_REVIEW",
    "18894": "VITAMIN_A_PATIENT_REVIEW",
    "21264": "VITAMIN_A_PATIENT_REVIEW",
    "3996": "VITAMIN_A_PATIENT_REVIEW",
}

for column in ["patient_group_candidate", "patient_review"]:
    if column not in df.columns:
        df[column] = ""

for phil_id, group in groups.items():
    mask = df["phil_id"].astype(str) == phil_id
    if not mask.any():
        print("WARNING: PHIL ID missing:", phil_id)
        continue
    df.loc[mask, "patient_group_candidate"] = group

    if group == "RICKETS_CASE_SERIES_A":
        df.loc[mask, "patient_review"] = (
            "SAME_EDUCATIONAL_CASE_SERIES; COUNT AS ONE "
            "PROVISIONAL PATIENT GROUP"
        )
    elif group == "RICKETS_SERIAL_XRAY_CASE":
        df.loc[mask, "patient_review"] = (
            "THREE SERIAL VIEWS; ONE PATIENT"
        )
    elif group == "ADULT_OSTEOMALACIA_CASE":
        df.loc[mask, "patient_review"] = (
            "ADULT CASE; SEPARATE FROM CHILDHOOD RICKETS"
        )
    elif group == "COMPARE_EXISTING_PHIL_2435":
        df.loc[mask, "patient_review"] = (
            "COMPARE WITH EXISTING PHIL 2435 BEFORE "
            "COUNTING INDEPENDENT CASES"
        )
    else:
        df.loc[mask, "patient_review"] = (
            "PATIENT IDENTITY AND DUPLICATE IMAGE CHECK REQUIRED"
        )

df["training_approved"] = "No"
df.to_csv(path, index=False, encoding="utf-8-sig")

print("PATIENT GROUP ANNOTATION COMPLETE")
print("Candidate records:", len(df))
print("Provisional groups:", df["patient_group_candidate"].nunique())
print("Training-approved:", (df["training_approved"] == "Yes").sum())
print()
print(df[
    ["phil_id", "target_class", "patient_group_candidate",
     "patient_review"]
].to_string(index=False))
print("\nSaved:", path)
