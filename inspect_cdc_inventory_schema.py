
import pandas as pd

files = {
    "cdc": "research/metrics/cdc_consolidated_inventory_v2.csv",
    "master": "research/metrics/cross_source_master_inventory.csv",
    "split": "research/metrics/patient_level_split_register_v2.csv",
    "final": "research/metrics/final_record_adjudication_register.csv",
}

for name, filename in files.items():
    df = pd.read_csv(filename, dtype=str).fillna("")

    print("\n" + "=" * 75)
    print("REGISTER:", name)
    print("ROWS:", len(df))
    print("COLUMNS:")
    print(df.columns.tolist())

    if name == "cdc":
        print("\nEXAMPLE RECORDS:")
        available = [
            c for c in [
                "phil_id", "target_class", "modality",
                "local_path", "image_path", "training_approved"
            ]
            if c in df.columns
        ]
        print(df[available].head(3).to_string(index=False))

print("\nNo files modified.")
