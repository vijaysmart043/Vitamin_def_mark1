
from pathlib import Path
import pandas as pd

source = Path(
    "research/metrics/modality_audit/"
    "cdc_master_modality_inventory.csv"
)

output_dir = Path("research/metrics/modality_audit")
output_dir.mkdir(parents=True, exist_ok=True)

df = pd.read_csv(source)

updates = {
    "1701": ("PATIENT_1701", "Single documented case"),
    "6180": ("PATIENT_GROUP_6180_6188", "Same infant - confirmed"),
    "2435": ("PATIENT_2435", "Single documented case"),
    "21260": ("POSSIBLE_CASE_21259_21260", "Possible link - unconfirmed"),
    "21259": ("POSSIBLE_CASE_21259_21260", "Possible link - unconfirmed"),
    "6902": ("PATIENT_GROUP_6901_6902", "Same child - confirmed"),
    "6904": ("MULTIPLE_CHILDREN_6904", "Group photograph - exclude"),
    "6898": ("TWO_CHILDREN_6898", "Multiple children - exclude"),
}

for pid in [
    "21280", "21282", "21284", "5788", "3990",
    "3750", "3751", "3757", "21252",
    "19448", "1699", "21277", "28716",
    "19455", "19458", "16212", "16213",
    "2656", "21239", "19461"
]:
    updates[pid] = ("UNKNOWN_" + pid, "Patient identity unverified")

df["phil_id"] = (
    df["phil_id"].astype(str).str.replace(r"\.0$", "", regex=True)
)

df["patient_group"] = df["phil_id"].map(
    lambda pid: updates.get(pid, ("UNKNOWN_" + pid, "Review required"))[0]
)

df["patient_review"] = df["phil_id"].map(
    lambda pid: updates.get(pid, ("", "Review required"))[1]
)

df["training_approved"] = "No"

output = output_dir / "cdc_master_patient_review.csv"
df.to_csv(output, index=False)

print("RECORDS:", len(df))
print("\nPATIENT GROUPS:")
for group, records in df.groupby("patient_group"):
    print(group, ":", ", ".join(records["phil_id"].tolist()))

print("\nTRAINING APPROVED:")
print(df["training_approved"].value_counts().to_string())

print("\nOUTPUT:", output)
