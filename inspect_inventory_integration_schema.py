
import pandas as pd
from pathlib import Path

files = [
    "research/metrics/cdc_consolidated_inventory_v2.csv",
    "research/metrics/cross_source_master_inventory.csv",
    "research/metrics/patient_level_split_register_v2.csv",
    "research/metrics/final_record_adjudication_register.csv",
    "research/metrics/final_class_evidence_summary.csv",
]

for filename in files:
    path = Path(filename)

    print("\n" + "=" * 75)
    print("FILE:", filename)

    if not path.exists():
        print("NOT FOUND")
        continue

    df = pd.read_csv(path, dtype=str).fillna("")

    print("Rows:", len(df))
    print("Columns:")
    for column in df.columns:
        print(" -", column)

    for possible_id in [
        "phil_id", "source_record_id", "source_id"
    ]:
        if possible_id in df.columns:
            print("PHIL-like IDs:", 
                  df[possible_id].astype(str).str.contains(
                      r"\d+", regex=True
                  ).sum())
            break

print("\nSchema inspection complete. No files modified.")
