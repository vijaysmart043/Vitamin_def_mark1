
from pathlib import Path
import pandas as pd

patient_path = Path(
    "research/metrics/patient_level_split_register.csv"
)

canonical_path = Path(
    "research/metrics/cdc_canonical_image_register.csv"
)

patient = pd.read_csv(patient_path, dtype=str).fillna("")
canonical = pd.read_csv(canonical_path, dtype=str).fillna("")

# Keep the original register intact.
merged = patient.merge(
    canonical,
    left_on="source_record_id",
    right_on="phil_id",
    how="left",
    validate="many_to_one"
)

# Use the canonical CDC path for CDC records.
merged["verified_local_image_path"] = ""

cdc_mask = merged["source_family"] == "CDC PHIL"
merged.loc[cdc_mask, "verified_local_image_path"] = (
    merged.loc[cdc_mask, "canonical_path"].fillna("")
)

# Retain Europe PMC paths already verified in the patient register.
europe_mask = merged["source_family"] == "Europe PMC"

for index in merged[europe_mask].index:
    existing = str(merged.at[index, "local_path"]).strip()

    if existing and Path(existing).is_file():
        merged.at[index, "verified_local_image_path"] = existing

# Verify every populated path physically exists.
merged["physical_file_verified"] = merged[
    "verified_local_image_path"
].apply(
    lambda value: (
        "Yes" if value and Path(value).is_file() else "No"
    )
)

# Do not alter any training approval or split decisions.
output = Path(
    "research/metrics/patient_level_split_register_v2.csv"
)
merged.to_csv(output, index=False)

print("\n========== CANONICAL PATH INTEGRATION ==========")
print("Total records:", len(merged))

print("\nSOURCE FAMILY:")
print(merged["source_family"].value_counts().to_string())

print("\nPHYSICAL FILE VERIFICATION:")
print(
    merged["physical_file_verified"].value_counts().to_string()
)

print("\nBY SOURCE:")
print(
    pd.crosstab(
        merged["source_family"],
        merged["physical_file_verified"]
    ).to_string()
)

print("\nCDC WITHOUT VERIFIED FILE:")
print(
    merged[
        (merged["source_family"] == "CDC PHIL")
        & (merged["physical_file_verified"] != "Yes")
    ]["source_record_id"].to_list()
)

print("\nTRAINING APPROVAL:")
print(
    merged["training_approval_final"]
    .value_counts(dropna=False)
    .to_string()
)

print("\nOUTPUT:", output)
print("Original registers and image files were not modified.")

