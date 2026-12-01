
import pandas as pd
import hashlib
from pathlib import Path

CDC_FILE = Path(
    "research/metrics/cdc_consolidated_inventory_v2.csv"
)
ZINC_FILE = Path(
    "research/metrics/zinc_expansion/zinc_adjudication_register.csv"
)
MANIFEST_FILE = Path(
    "research/metrics/zinc_expansion/zinc_downloaded_figure_manifest.csv"
)
OUTPUT = Path(
    "research/metrics/cross_source_master_inventory.csv"
)

for path in [CDC_FILE, ZINC_FILE, MANIFEST_FILE]:
    if not path.exists():
        raise FileNotFoundError(path)

cdc = pd.read_csv(CDC_FILE, dtype=str).fillna("")
zinc = pd.read_csv(ZINC_FILE, dtype=str).fillna("")
manifest = pd.read_csv(MANIFEST_FILE, dtype=str).fillna("")

# Extract the original filename from the prefixed register filename.
zinc["manifest_filename"] = zinc["filename"].str.replace(
    r"^PMC\d+_",
    "",
    regex=True
)

# Join using both PMCID and original filename.
merged_zinc = zinc.merge(
    manifest,
    left_on=["pmcid", "manifest_filename"],
    right_on=["pmcid", "filename"],
    how="left",
    suffixes=("", "_manifest"),
    validate="one_to_one"
)

if len(merged_zinc) != 5:
    raise ValueError("Unexpected zinc merge record count")

if merged_zinc["download_status"].ne("SUCCESS").any():
    raise ValueError("Zinc download status validation failed")

if merged_zinc["sha256"].eq("").any():
    raise ValueError("Missing zinc SHA-256")

if merged_zinc["local_path"].eq("").any():
    raise ValueError("Missing zinc image paths")

# Verify the actual image files and their hashes.
for _, row in merged_zinc.iterrows():
    image_path = Path(row["local_path"])

    if not image_path.exists():
        raise FileNotFoundError(image_path)

    actual_hash = hashlib.sha256(
        image_path.read_bytes()
    ).hexdigest()

    if actual_hash != row["sha256"]:
        raise ValueError(f"SHA-256 mismatch: {image_path}")

# Standardize CDC records.
cdc["source_family"] = "CDC PHIL"

id_column = next(
    (c for c in ["phil_id", "PHIL_ID", "id", "source_id"]
     if c in cdc.columns),
    None
)

if id_column is None:
    raise ValueError("CDC PHIL ID column not found")

cdc["source_record_id"] = cdc[id_column].astype(str)

if "modality" in cdc.columns:
    cdc["source_modality"] = cdc["modality"]
else:
    cdc["source_modality"] = ""

if "patient_group" in cdc.columns:
    cdc["source_patient_group"] = cdc["patient_group"]
else:
    cdc["source_patient_group"] = ""

if "training_approval_final" not in cdc.columns:
    cdc["training_approval_final"] = "No"

# Standardize zinc records.
zinc_out = merged_zinc.copy()
zinc_out["source_family"] = "Europe PMC"
zinc_out["source_record_id"] = zinc_out["source_id"]
zinc_out["source_modality"] = zinc_out["modality"]
zinc_out["source_patient_group"] = zinc_out["patient_group"]
zinc_out["image_path"] = zinc_out["local_path"]
zinc_out["training_approval_final"] = "No"

# Retain all original source columns.
combined = pd.concat(
    [cdc, zinc_out],
    ignore_index=True,
    sort=False
).fillna("")

combined["training_approval_final"] = (
    combined["training_approval_final"]
    .replace("", "No")
)

if combined["source_record_id"].eq("").any():
    raise ValueError("Missing source record ID")

if combined["source_record_id"].duplicated().any():
    raise ValueError("Duplicate source record IDs")

OUTPUT.parent.mkdir(parents=True, exist_ok=True)
combined.to_csv(OUTPUT, index=False)

print("========== CROSS-SOURCE INVENTORY ==========")
print("CDC source records:", len(cdc))
print("Zinc figure records:", len(zinc_out))
print("Total source records:", len(combined))
print("Unique source record IDs:", combined["source_record_id"].nunique())

print("\nSOURCE FAMILIES:")
print(combined["source_family"].value_counts())

print("\nZINC PATIENT GROUPS:")
print(zinc_out.groupby("source_patient_group").size())

print("\nZINC VERIFIED IMAGE HASHES:", len(merged_zinc))
print("TRAINING APPROVAL:")
print(combined["training_approval_final"].value_counts())

print("\nOUTPUT:", OUTPUT)
