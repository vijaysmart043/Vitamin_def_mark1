
import pandas as pd

files = {
    "MASTER INVENTORY":
        "research/metrics/cross_source_master_inventory.csv",
    "MODALITY REGISTER":
        "research/metrics/modality_architecture_register.csv",
    "PATIENT CONFIDENCE":
        "research/metrics/patient_group_confidence_register.csv",
}

fields_to_inspect = [
    "source_family",
    "source_record_id",
    "phil_id",
    "pmcid",
    "filename",
    "source_patient_group",
    "patient_independence",
    "patient_relationship_evidence",
    "assigned_modality_group",
    "modality_decision",
    "image_download_status",
    "download_status",
    "local_path",
    "image_path",
    "licence",
    "copyright_status",
    "commercial_use",
    "adaptation",
    "figure_credit_review",
    "training_approval",
    "training_approval_final",
    "training_approved",
]

for name, path in files.items():
    df = pd.read_csv(path, dtype=str).fillna("")

    print("\n" + "=" * 65)
    print(name)
    print("=" * 65)
    print("Rows:", len(df))

    available = [c for c in fields_to_inspect if c in df.columns]
    missing = [c for c in fields_to_inspect if c not in df.columns]

    print("\nAVAILABLE FIELDS:")
    print(", ".join(available))

    print("\nFIELDS NOT PRESENT:")
    print(", ".join(missing) if missing else "None")

    for field in available:
        values = df[field].astype(str).str.strip()
        nonempty = values[values != ""]

        print(f"\n--- {field} ---")
        print("Non-empty:", len(nonempty), "/", len(df))

        if field in [
            "image_download_status",
            "download_status",
            "licence",
            "copyright_status",
            "commercial_use",
            "adaptation",
            "figure_credit_review",
            "training_approval",
            "training_approval_final",
            "training_approved",
            "patient_independence",
            "assigned_modality_group",
            "modality_decision",
        ]:
            print(nonempty.value_counts().head(20).to_string())

print("\nFIELD INSPECTION COMPLETE")
