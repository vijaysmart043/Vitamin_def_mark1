
import pandas as pd
from pathlib import Path

files = {
    "master": "research/metrics/patient_level_split_register_v2.csv",
    "eligibility": "research/metrics/source_eligibility_register.csv",
    "modality": "research/metrics/modality_architecture_register.csv",
    "patient": "research/metrics/patient_group_confidence_register.csv",
    "class_matrix": "research/metrics/14_class_feasibility_matrix.csv"
}

for name, file in files.items():
    path = Path(file)

    print(f"\n========== {name.upper()} ==========")

    if not path.exists():
        print("FILE NOT FOUND:", path)
        continue

    df = pd.read_csv(path, dtype=str).fillna("")

    print("Rows:", len(df))
    print("Columns:")
    print(", ".join(df.columns))

print("\nFIELD INSPECTION COMPLETE")
