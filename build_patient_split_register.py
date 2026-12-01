
import pandas as pd
from pathlib import Path

BASE = Path("research/metrics")

PATIENT_FILE = BASE / "patient_group_confidence_register.csv"
ELIGIBILITY_FILE = BASE / "source_eligibility_register.csv"
MODALITY_FILE = BASE / "modality_architecture_register.csv"

OUTPUT = BASE / "patient_level_split_register.csv"

patient = pd.read_csv(PATIENT_FILE, dtype=str).fillna("")
eligibility = pd.read_csv(ELIGIBILITY_FILE, dtype=str).fillna("")
modality = pd.read_csv(MODALITY_FILE, dtype=str).fillna("")

keys = ["source_family", "source_record_id"]

for name, frame in [
    ("Patient register", patient),
    ("Eligibility register", eligibility),
    ("Modality register", modality)
]:
    if frame.duplicated(keys).any():
        raise ValueError(f"Duplicate source keys in {name}.")

# Start from the patient-confidence register.
df = patient.merge(
    eligibility[
        keys + [
            "eligibility_status",
            "eligibility_reason",
            "image_download_status",
            "download_status",
            "local_path",
            "image_path",
            "licence",
            "copyright_status",
            "training_approval_final"
        ]
    ],
    on=keys,
    how="left",
    validate="one_to_one",
    suffixes=("_patient", "_eligibility"),
    indicator="eligibility_match"
)

if (df["eligibility_match"] != "both").any():
    raise ValueError("Some records are missing eligibility information.")

df = df.drop(columns=["eligibility_match"])

df = df.merge(
    modality[
        keys + [
            "assigned_modality_group",
            "modality_decision"
        ]
    ],
    on=keys,
    how="left",
    validate="one_to_one",
    indicator="modality_match"
)

if (df["modality_match"] != "both").any():
    raise ValueError("Some records are missing modality information.")

df = df.drop(columns=["modality_match"])

# Reconcile Europe PMC download status.

def resolve_download(row):
    # Use the eligibility register's download status first.
    status = row.get(
        "image_download_status_eligibility", ""
    ).strip()

    # Fallback to patient-confidence register.
    if not status:
        status = row.get(
            "image_download_status_patient", ""
        ).strip()

    download = row.get(
        "download_status", ""
    ).strip().upper()

    local_path = row.get("local_path", "").strip()

    if status.lower().startswith("downloaded"):
        return "DOWNLOADED"

    if status.upper() == "SUCCESS":
        return "DOWNLOADED"

    if download == "SUCCESS" and local_path:
        return "DOWNLOADED"

    if status.lower() == "not downloaded":
        return "NOT_DOWNLOADED"

    return "STATUS_UNVERIFIED"

df["effective_download_status"] = df.apply(
    resolve_download, axis=1
)

# Derive conservative patient split decisions.
def assess_split(row):
    confidence = row.get(
        "patient_group_confidence", ""
    ).strip()

    eligibility = row.get(
        "single_patient_classifier_eligibility", ""
    ).strip()

    modality = row.get(
        "assigned_modality_group", ""
    ).strip()

    group = row.get("source_patient_group", "").strip()

    if modality == "GROUP_PHOTOGRAPH":
        return (
            "EXCLUDE_GROUP_PHOTOGRAPH",
            "NOT_ASSIGNABLE",
            "Group image is unsuitable for ordinary single-patient classification."
        )

    if confidence == "GROUP_PHOTOGRAPH_IDENTITIES_UNKNOWN":
        return (
            "EXCLUDE_GROUP_PHOTOGRAPH",
            "NOT_ASSIGNABLE",
            "Multiple patient identities are unknown."
        )

    if confidence == "CONFIRMED_RELATIONSHIP_GROUP_PHOTOGRAPH":
        return (
            "EXCLUDE_GROUP_PHOTOGRAPH",
            "NOT_ASSIGNABLE",
            "Confirmed related group-photograph records; exclude from ordinary classifier."
        )

    if confidence == "POSSIBLE_LINK_CONSERVATIVE_GROUP":
        return (
            "HOLD_POSSIBLE_PATIENT_LINK",
            group,
            "Keep linked records together until patient relationship is resolved."
        )

    if confidence == "UNKNOWN_PATIENT_IDENTITY":
        return (
            "HOLD_UNKNOWN_PATIENT_IDENTITY",
            "NOT_ASSIGNABLE",
            "Separate source IDs do not establish independent patients."
        )

    if confidence == "SINGLE_CASE_RECORDED_INDEPENDENCE_UNPROVEN":
        return (
            "HOLD_INDEPENDENCE_UNPROVEN",
            group,
            "Recorded case exists, but independence from other source records is unproven."
        )

    if confidence == "CONFIRMED_SAME_PATIENT_RELATIONSHIP":
        return (
            "GROUPED_PATIENT_SPLIT_REQUIRED",
            group,
            "All images in this confirmed patient group must stay in one partition."
        )

    return (
        "HOLD_MANUAL_PATIENT_REVIEW",
        "NOT_ASSIGNABLE",
        "Patient confidence category requires manual review."
    )

split_results = df.apply(
    assess_split, axis=1, result_type="expand"
)

df["split_eligibility"] = split_results[0]
df["split_group_id"] = split_results[1]
df["split_reason"] = split_results[2]

# No partition is assigned at this stage.
df["dataset_partition"] = "NOT_ASSIGNED"

# Preserve the no-training status.
df["training_approval_final"] = "No"
df["final_training_decision"] = (
    "NOT_APPROVED_PENDING_RESEARCH_REVIEW"
)

df.to_csv(OUTPUT, index=False)

print("\n========== PATIENT-LEVEL SPLIT AUDIT ==========")
print("Total records:", len(df))

print("\nPATIENT CONFIDENCE:")
print(df["patient_group_confidence"].value_counts().to_string())

print("\nSPLIT ELIGIBILITY:")
print(df["split_eligibility"].value_counts().to_string())

print("\nEFFECTIVE DOWNLOAD STATUS:")
print(df["effective_download_status"].value_counts().to_string())

print("\nPATIENT GROUPS WITH MULTIPLE RECORDS:")
group_counts = (
    df[df["split_group_id"] != "NOT_ASSIGNABLE"]
    .groupby("split_group_id")
    .size()
)
print(group_counts[group_counts > 1].to_string())

print("\nDATASET PARTITION:")
print(df["dataset_partition"].value_counts().to_string())

print("\nTRAINING APPROVAL:")
print(df["training_approval_final"].value_counts().to_string())

print("\nOUTPUT:", OUTPUT)
print("No train/validation/test partition has been assigned.")
print("Original research registers were not modified.")
print("========== AUDIT COMPLETE ==========")
