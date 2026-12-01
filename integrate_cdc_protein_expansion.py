
import pandas as pd
from pathlib import Path

BASE = Path("research/metrics")

MASTER_FILE = BASE / "cdc_consolidated_inventory.csv"

PROTEIN_FILE = (
    BASE / "protein_expansion/"
    "cdc_protein_expansion_master_manifest.csv"
)

OUTPUT_FILE = BASE / "cdc_consolidated_inventory_v2.csv"

master = pd.read_csv(MASTER_FILE, dtype={"phil_id": str})
protein = pd.read_csv(PROTEIN_FILE, dtype={"phil_id": str})

# Preserve original inventory and its original fields.
# Add protein records only when their PHIL ID is not already present.
existing_ids = set(master["phil_id"].astype(str))

new_records = protein[
    ~protein["phil_id"].astype(str).isin(existing_ids)
].copy()

# Map new source information into the existing inventory schema.
new_records["source_label"] = "Protein deficiency"
new_records["label_type"] = "CDC caption: kwashiorkor / marasmic kwashiorkor"
new_records["modality_candidate"] = "Clinical photograph"
new_records["source_description"] = new_records["caption"]
new_records["copyright_status"] = "CDC public domain; attribution required"
new_records["attribution"] = new_records["content_provider"]
new_records["training_decision"] = "Manual review required"
new_records["training_approved"] = "No"
new_records["manual_review_required"] = "Yes"
new_records["patient_review"] = "Provisional patient-group review"
new_records["patient_relationship_evidence"] = (
    new_records["patient_relationship_evidence"]
)

new_records["clinical_source_label"] = "Protein deficiency"
new_records["clinical_proposed_target_class"] = "Protein deficiency"
new_records["clinical_evidence_category"] = (
    "CDC caption: diagnosed kwashiorkor / marasmic kwashiorkor"
)
new_records["clinical_modality"] = "Clinical photograph"
new_records["clinical_review_decision"] = "Review required"
new_records["clinical_clinical_review_reason"] = (
    "Source caption supports the diagnosis; patient independence, "
    "clinical interpretation and image suitability require review."
)
new_records["clinical_cdc_caption_excerpt"] = new_records["caption"]
new_records["clinical_patient_group"] = new_records["patient_group"]
new_records["clinical_source_url"] = new_records["source_url"]
new_records["clinical_training_approved"] = "No"

new_records["record_status"] = "Downloaded; integrity verified"
new_records["image_download_status"] = new_records["download_status"]
new_records["training_approval_final"] = "No"
new_records["patient_independence"] = "Not established"

# Add only columns already present in the original master inventory.
for column in master.columns:
    if column not in new_records.columns:
        new_records[column] = pd.NA

new_records = new_records[master.columns]

combined = pd.concat(
    [master, new_records],
    ignore_index=True
)

# Check unique PHIL records and training approval.
combined["phil_id"] = combined["phil_id"].astype(str)

if combined["phil_id"].duplicated().any():
    raise ValueError("Duplicate PHIL IDs detected in integrated inventory.")

if len(combined) != len(master) + len(new_records):
    raise ValueError("Unexpected record count after integration.")

combined.to_csv(OUTPUT_FILE, index=False, encoding="utf-8-sig")

print("\n========== CDC INVENTORY V2 ==========")
print("Original records:", len(master))
print("New protein records:", len(new_records))
print("Total records:", len(combined))
print("Unique PHIL IDs:", combined["phil_id"].nunique())
print("Training approvals:", (
    combined["training_approval_final"]
    .fillna("No")
    .astype(str)
    .str.strip()
    .str.lower()
    .eq("yes")
    .sum()
))
print("Saved:", OUTPUT_FILE)

