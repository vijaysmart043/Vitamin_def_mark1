
import pandas as pd
from pathlib import Path

BASE = Path("research/metrics")

FILES = {
    "modality": BASE / "modality_audit/cdc_master_modality_inventory.csv",
    "clinical": BASE / "clinical_label_audit/cdc_clinical_label_evidence_audit.csv",
    "expansion": BASE / "cdc_expansion/cdc_expansion_source_details.csv",
    "adjudication": BASE / "cdc_expansion/cdc_expansion_adjudication.csv",
    "patients": BASE / "modality_audit/cdc_expanded_patient_review.csv",
}

OUTPUT = BASE / "cdc_consolidated_inventory.csv"

# Original downloaded CDC records.
original_downloaded = {
    1701, 6180, 2435, 21260, 21259, 6902, 6904, 6898,
    21280, 21282, 21284, 5788, 3990,
    3750, 3751, 3757, 21252,
    19448, 1699, 21277, 28716,
    19455, 19458, 16212, 16213,
    2656, 21239, 19461
}

# Six newly investigated records; image downloads not yet performed.
expansion_candidates = {
    14662, 21255, 19452, 28700, 21257, 4001
}

# Related CDC records used for patient/case investigation.
related_reference_records = {
    6188, 6901, 6899, 6903
}

def load_file(name, path):
    if not path.exists():
        raise FileNotFoundError(
            f"Required source file missing: {path}"
        )

    df = pd.read_csv(path)

    if "phil_id" not in df.columns:
        raise ValueError(
            f"'phil_id' column missing in {name}: {path}"
        )

    df["phil_id"] = pd.to_numeric(
        df["phil_id"], errors="coerce"
    )

    df = df.dropna(subset=["phil_id"])
    df["phil_id"] = df["phil_id"].astype(int)

    # Preserve multiple entries for an ID only if they are meaningful.
    return df

# Patient review is the master record list.
patients = load_file("patients", FILES["patients"])

master = patients.drop_duplicates(
    subset=["phil_id"]
).copy()

# Merge supporting evidence while retaining source-specific columns.
for name in ["modality", "clinical", "expansion", "adjudication"]:
    source = load_file(name, FILES[name])

    source = source.drop_duplicates(
        subset=["phil_id"]
    )

    # Prefix fields to preserve their source and avoid ambiguous columns.
    rename = {
        col: f"{name}_{col}"
        for col in source.columns
        if col != "phil_id"
    }

    source = source.rename(columns=rename)

    master = master.merge(
        source,
        on="phil_id",
        how="left"
    )

def classify_record(pid):
    if pid in original_downloaded:
        return "Original downloaded candidate"

    if pid in expansion_candidates:
        return "Expansion candidate - not downloaded"

    if pid in related_reference_records:
        return "Related reference - not downloaded"

    return "Unclassified - manual review"

master["record_status"] = master["phil_id"].apply(
    classify_record
)

master["image_download_status"] = master["phil_id"].apply(
    lambda pid: (
        "Downloaded - original collection"
        if pid in original_downloaded
        else "Not downloaded"
    )
)

master["training_approval_final"] = "No"

master["patient_independence"] = (
    "Not established; patient-level verification required"
)

master = master.sort_values(
    "phil_id"
).reset_index(drop=True)

master.to_csv(OUTPUT, index=False)

print("\n========== CDC CONSOLIDATED INVENTORY ==========")
print("Unique PHIL IDs:", master["phil_id"].nunique())

print("\nRECORD STATUS:")
print(master["record_status"].value_counts().to_string())

print("\nIMAGE DOWNLOAD STATUS:")
print(master["image_download_status"].value_counts().to_string())

print("\nPATIENT GROUPS:")
print(master["patient_group"].nunique())

print("\nTRAINING APPROVAL:")
print(master["training_approval_final"].value_counts().to_string())

print("\nMISSING PATIENT GROUPS:")
print(master["patient_group"].isna().sum())

print("\nOUTPUT:")
print(OUTPUT)

print(
    "\nIMPORTANT: This is a consolidated evidence inventory, "
    "not a training-ready dataset."
)
