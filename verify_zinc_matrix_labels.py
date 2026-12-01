
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent
M = ROOT / "research" / "metrics"

matrix = pd.read_csv(
    M / "14_class_feasibility_matrix_corrected_single_label.csv",
    dtype=str
).fillna("")

zinc_path = M / "zinc_expansion" / "zinc_adjudication_register.csv"

zinc = pd.read_csv(zinc_path, dtype=str).fillna("")

print("=" * 70)
print("ZINC ADJUDICATION REGISTER")
print("Rows:", len(zinc))
print("Columns:", list(zinc.columns))

print("\nZINC REGISTER RECORDS:")
print(zinc.to_string(index=False))

zinc_matrix_ids = []

for _, row in matrix.iterrows():
    if row["target_class"].strip() == "Zinc deficiency":
        zinc_matrix_ids.extend(
            x.strip()
            for x in row["record_ids"].split(";")
            if x.strip()
        )

print("\n" + "=" * 70)
print("ZINC MATRIX IDS:", zinc_matrix_ids)
print("ZINC REGISTER ROWS:", len(zinc))

print("\nThis is a read-only comparison.")
print("No labels or training approvals changed.")
