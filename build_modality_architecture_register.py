
import pandas as pd

SOURCE = "research/metrics/cross_source_master_inventory.csv"
OUTPUT = "research/metrics/modality_architecture_register.csv"

df = pd.read_csv(SOURCE, dtype=str).fillna("")

def get_value(row, columns):
    for col in columns:
        value = row.get(col, "").strip()
        if value and value.lower() not in ["nan", "none", "unknown"]:
            return value
    return ""

def classify_modality(row):
    record = row.get("source_record_id", "")

    # Explicit record-specific classification
    if record in ["6903", "6904", "6898", "6899"]:
        return "GROUP_PHOTOGRAPH", "EXCLUDE_SINGLE_PATIENT"

    if record in ["19455", "19452"]:
        return "BONE_OR_TISSUE_HISTOPATHOLOGY", "SEPARATE_REVIEW"

    if record in ["19458", "21255"]:
        return "SPINAL_CORD_HISTOPATHOLOGY", "SEPARATE_REVIEW"

    if record == "21277":
        return "MUSCLE_HISTOPATHOLOGY", "SEPARATE_REVIEW"

    if record in ["21271", "21272", "21273", "21275", "21276"]:
        return "BONE_HISTOPATHOLOGY", "SEPARATE_REVIEW"

    if record == "21274":
        return "RADIOGRAPH", "SEPARATE_REVIEW"

    if record == "21239":
        return "BLOOD_MICROSCOPY", "SEPARATE_REVIEW"

    if record == "2656":
        return "BONE_MARROW_MICROSCOPY", "SEPARATE_REVIEW"

    if record == "28700":
        return "GROSS_PATHOLOGY", "SEPARATE_REVIEW"

    if record == "19461":
        return "MICROSCOPY_HISTOPATHOLOGY", "EXCLUDE_LABEL"

    if record in ["16212", "16213"]:
        return "BLOOD_MICROSCOPY", "LABEL_REVIEW_REQUIRED"

    if record in ["PMC7260157_FIG1",
                  "PMC3519260_FIG1",
                  "PMC3519260_FIG2",
                  "PMC11979562_FIG1",
                  "PMC11979562_FIG2"]:
        return "CLINICAL_PHOTOGRAPH", "LICENCE_AND_LABEL_REVIEW"

    if record == "14662":
        return "CLINICAL_PHOTOGRAPH", "EXCLUDE_SINGLE_LABEL_MULTILABEL"

    if record == "4001" or record == "21257":
        return "UNKNOWN_OR_UNRESOLVED", "EXCLUDE_LABEL"

    if record == "6180":
        return "CLINICAL_PHOTOGRAPH", "EXCLUDE_SINGLE_LABEL_COMBINED"

    if record in ["6188", "6901", "6899"]:
        return "CLINICAL_PHOTOGRAPH", "REFERENCE_OR_LINKED_IMAGE"

    if record in ["1701", "2435", "3750", "3751", "3757",
                  "3990", "5788", "21252", "21259", "21260",
                  "21280", "21282", "21284", "28716",
                  "20259", "23680", "23681", "23682", "23683",
                  "1699", "19448", "6902"]:
        return "CLINICAL_PHOTOGRAPH", "CLINICAL_REVIEW_REQUIRED"

    # Fallback to existing source metadata
    modality = get_value(
        row,
        ["clinical_modality", "source_modality",
         "modality_source", "modality"]
    )

    text = modality.lower()

    if "clinical" in text or "photograph" in text:
        return "CLINICAL_PHOTOGRAPH", "REVIEW_REQUIRED"

    if "microscopy" in text or "blood" in text:
        return "MICROSCOPY", "REVIEW_REQUIRED"

    if "histopathology" in text or "pathology" in text:
        return "HISTOPATHOLOGY", "REVIEW_REQUIRED"

    return "UNKNOWN_OR_UNRESOLVED", "MANUAL_MODALITY_REVIEW"

results = []

for _, row in df.iterrows():
    modality, decision = classify_modality(row)

    results.append({
        "source_family": row.get("source_family", ""),
        "source_record_id": row.get("source_record_id", ""),
        "source_patient_group": row.get("source_patient_group", ""),
        "source_label": row.get("source_label", ""),
        "clinical_target": row.get("clinical_proposed_target_class", ""),
        "adjudication_target": row.get("adjudication_proposed_target", ""),
        "zinc_target": row.get("target_class", ""),
        "assigned_modality_group": modality,
        "modality_decision": decision,
        "image_download_status": row.get("image_download_status", ""),
        "training_approved": "No"
    })

out = pd.DataFrame(results)
out.to_csv(OUTPUT, index=False)

print("\n========== MODALITY ARCHITECTURE AUDIT ==========")
print("Total source records:", len(out))

print("\nMODALITY DISTRIBUTION:")
print(out["assigned_modality_group"].value_counts().to_string())

print("\nDECISION DISTRIBUTION:")
print(out["modality_decision"].value_counts().to_string())

print("\nSOURCE RECORDS BY MODALITY:")
print(
    out.groupby("assigned_modality_group")["source_record_id"]
    .apply(lambda x: "; ".join(x))
    .to_string()
)

print("\nTRAINING APPROVAL:")
print(out["training_approved"].value_counts().to_string())

print("\nOUTPUT:", OUTPUT)
print("Original inventory unchanged.")
print("========== AUDIT COMPLETE ==========")
