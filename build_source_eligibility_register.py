
import pandas as pd
from pathlib import Path

BASE = Path("research/metrics")

MASTER = BASE / "cross_source_master_inventory.csv"
MODALITY = BASE / "modality_architecture_register.csv"

OUTPUT = BASE / "source_eligibility_register.csv"

master = pd.read_csv(MASTER, dtype=str).fillna("")
modality = pd.read_csv(MODALITY, dtype=str).fillna("")

# Ensure each source record has one matching modality record.
key = ["source_family", "source_record_id"]

if master.duplicated(key).any():
    raise ValueError("Duplicate source keys in master inventory.")

if modality.duplicated(key).any():
    raise ValueError("Duplicate source keys in modality register.")

df = master.merge(
    modality[
        key + ["assigned_modality_group", "modality_decision"]
    ],
    on=key,
    how="left",
    validate="one_to_one",
    indicator=True
)

if (df["_merge"] != "both").any():
    missing = df.loc[
        df["_merge"] != "both", key
    ]
    raise ValueError(
        "Missing modality records:\n" + missing.to_string(index=False)
    )

df.drop(columns=["_merge"], inplace=True)

def assess(row):
    reasons = []

    download = (
        row.get("image_download_status", "").strip().lower()
    )

    downloaded = (
        download.startswith("downloaded")
        or download == "success"
    )

    modality_group = row.get(
        "assigned_modality_group", ""
    ).strip()

    decision = row.get("modality_decision", "").strip()

    licence = row.get("licence", "").strip()
    copyright_status = row.get(
        "copyright_status", ""
    ).strip()

    licence_documented = bool(licence or copyright_status)

    label = row.get(
        "clinical_proposed_target_class", ""
    ).strip()

    source_label = row.get("source_label", "").strip()

    # Exclusion rules
    if "EXCLUDE" in decision.upper():
        return (
            "EXCLUDE",
            "Modality or clinical review explicitly excludes this record."
        )

    if modality_group == "GROUP_PHOTOGRAPH":
        return (
            "EXCLUDE",
            "Group photograph unsuitable for ordinary single-patient classification."
        )

    if not downloaded:
        return (
            "HOLD",
            "Image has not been downloaded and verified locally."
        )

    if modality_group in [
        "",
        "UNKNOWN_OR_UNRESOLVED"
    ]:
        return (
            "HOLD",
            "Image modality is unresolved."
        )

    if not licence_documented:
        return (
            "HOLD",
            "Licence or copyright information is missing."
        )

    if not label and not source_label:
        return (
            "HOLD",
            "No source or proposed clinical target label is recorded."
        )

    if "unresolved" in label.lower():
        return (
            "HOLD",
            "Target deficiency is unresolved."
        )

    if "not established" in label.lower():
        return (
            "EXCLUDE",
            "Source review did not establish a target deficiency."
        )

    if "REFERENCE_OR_LINKED_IMAGE" in decision:
        return (
            "HOLD",
            "Reference or linked image; patient relationship must be handled."
        )

    reasons.append(
        "Image downloaded; source label and licence information recorded."
    )

    if row.get("patient_independence", "").strip():
        reasons.append(
            "Patient independence is not yet established."
        )
    else:
        reasons.append(
            "Patient identity evidence requires review."
        )

    if row.get("figure_credit_review", "").strip():
        reasons.append(
            "Figure-credit verification remains pending."
        )

    return (
        "ELIGIBLE_FOR_FURTHER_REVIEW",
        " ".join(reasons)
    )

results = df.apply(assess, axis=1, result_type="expand")

df["eligibility_status"] = results[0]
df["eligibility_reason"] = results[1]

# Preserve the original approval decisions.
df["training_approval_final"] = "No"

df["patient_split_review_required"] = "Yes"

df["final_training_decision"] = (
    "NOT_APPROVED_PENDING_RESEARCH_REVIEW"
)

df.to_csv(OUTPUT, index=False)

print("\n========== SOURCE ELIGIBILITY AUDIT ==========")

print("Total records:", len(df))

print("\nELIGIBILITY DISTRIBUTION:")
print(
    df["eligibility_status"]
    .value_counts()
    .to_string()
)

print("\nELIGIBILITY BY SOURCE:")
print(
    pd.crosstab(
        df["source_family"],
        df["eligibility_status"]
    ).to_string()
)

print("\nDOWNLOAD STATUS:")
print(
    df["image_download_status"]
    .replace("", "MISSING")
    .value_counts()
    .to_string()
)

print("\nLICENCE INFORMATION:")
licence_present = (
    df["licence"].str.strip().ne("")
    | df["copyright_status"].str.strip().ne("")
)
print(licence_present.value_counts().to_string())

print("\nTRAINING APPROVAL:")
print(
    df["training_approval_final"]
    .value_counts()
    .to_string()
)

print("\nOUTPUT:", OUTPUT)
print("Original source inventories were not modified.")
print("No record was automatically approved for training.")

print("\n========== AUDIT COMPLETE ==========")
