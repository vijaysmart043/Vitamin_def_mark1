
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent
M = ROOT / "research" / "metrics"

manifest_path = M / "consolidated_training_candidate_manifest.csv"
zinc_path = M / "zinc_expansion" / "zinc_adjudication_register.csv"

manifest = pd.read_csv(manifest_path, dtype=str).fillna("")
zinc = pd.read_csv(zinc_path, dtype=str).fillna("")

required = {
    "source_id", "target_class", "patient_group",
    "modality", "label_evidence", "training_approval"
}

missing = required - set(zinc.columns)
if missing:
    raise ValueError(f"Missing zinc columns: {sorted(missing)}")

if zinc["source_id"].duplicated().any():
    raise ValueError("Duplicate source IDs in zinc register.")

if manifest["source_record_id"].duplicated().any():
    raise ValueError("Duplicate IDs in consolidated manifest.")

if len(manifest) != 50:
    raise ValueError(f"Expected 50 manifest rows, found {len(manifest)}")

updated_ids = []

for _, z in zinc.iterrows():
    source_id = z["source_id"].strip()
    match = manifest["source_record_id"].str.strip() == source_id

    if int(match.sum()) != 1:
        raise ValueError(
            f"{source_id}: expected one manifest row, "
            f"found {int(match.sum())}"
        )

    idx = manifest.index[match][0]

    if manifest.at[idx, "target_class"].strip() != z["target_class"].strip():
        raise ValueError(f"{source_id}: target mismatch.")

    manifest.at[idx, "source_patient_group"] = z["patient_group"]
    manifest.at[idx, "modality"] = z["modality"]
    manifest.at[idx, "clinical_evidence_category"] = z["label_evidence"]
    manifest.at[idx, "figure_credit_review"] = z["figure_credit_review"]
    manifest.at[idx, "rights_decision"] = z["review_decision"]
    manifest.at[idx, "training_approval_final"] = z["training_approval"]

    # Store Boolean-like values as strings because this CSV is loaded as text.
    manifest.at[idx, "training_approved"] = (
        "True" if z["training_approval"].strip().lower() == "yes"
        else "False"
    )

    updated_ids.append(source_id)

# Keep review status explicitly closed for every record.
manifest["clinical_and_rights_reviewed"] = "False"

# Verify the changes before writing.
if len(updated_ids) != 5:
    raise ValueError(f"Expected 5 zinc updates, got {len(updated_ids)}")

zinc_rows = manifest[
    manifest["source_record_id"].isin(updated_ids)
]

if len(zinc_rows) != 5:
    raise ValueError("Zinc records missing after update.")

if not zinc_rows["training_approval_final"].str.lower().eq("no").all():
    raise ValueError("Unexpected zinc training approval value.")

# Preserve existing image verification values and paths.
manifest.to_csv(manifest_path, index=False, encoding="utf-8-sig")

print("=" * 65)
print("ZINC LABEL MAPPING COMPLETE")
print("Zinc records updated:", len(updated_ids))
print("Total manifest records:", len(manifest))
print(
    "Verified images:",
    int(manifest["image_verified"].str.lower().eq("true").sum())
)
print(
    "Training-approved records:",
    int(manifest["training_approved"].str.lower().eq("true").sum())
)

print("\nZINC RECORDS:")
print(
    zinc_rows[
        ["source_record_id", "target_class", "source_patient_group",
         "modality", "training_approval_final"]
    ].to_string(index=False)
)

print("\nThree missing CDC images remain unresolved.")
print("No training approvals granted.")
print("Existing image paths and verification results preserved.")
