
import pandas as pd
from pathlib import Path

files = {
    "cdc": "research/metrics/cdc_consolidated_inventory_v2.csv",
    "master": "research/metrics/cross_source_master_inventory.csv",
    "split": "research/metrics/patient_level_split_register_v2.csv",
    "adjudication": "research/metrics/final_record_adjudication_register.csv",
}

for name, filename in files.items():
    path = Path(filename)
    df = pd.read_csv(path, dtype=str).fillna("")

    print("\n" + "=" * 80)
    print("REGISTER:", name, "| ROWS:", len(df))

    if name in ("cdc", "master"):
        id_col = "phil_id"
    else:
        id_col = "phil_id_y" if "phil_id_y" in df.columns else "phil_id_x"

    print("ID COLUMN:", id_col)

    if id_col not in df.columns:
        print("ID COLUMN NOT FOUND")
        continue

    examples = ["1701", "2435", "21260"]
    for phil_id in examples:
        selected = df[df[id_col].astype(str).str.strip() == phil_id]
        if selected.empty:
            print(f"\nPHIL {phil_id}: NOT FOUND")
            continue

        print(f"\nPHIL {phil_id}:")
        row = selected.iloc[0]

        for column in df.columns:
            value = row[column]
            if value != "":
                print(f"{column}: {value}")

print("\nNo files modified.")
