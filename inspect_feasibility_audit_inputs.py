
from pathlib import Path
import ast
import pandas as pd

root = Path("research/metrics")

files = [
    root / "14_class_record_evidence_review.csv",
    root / "14_class_feasibility_matrix.csv",
    root / "final_14_class_feasibility_audit.csv",
    root / "new_cdc_candidate_leads.csv",
    root / "new_cdc_candidate_relationship_adjudication.csv",
]

print("\n========== FEASIBILITY REGISTER INSPECTION ==========")

for path in files:
    print("\n" + "=" * 70)
    print("FILE:", path)

    if not path.exists():
        print("NOT FOUND")
        continue

    df = pd.read_csv(path, dtype=str).fillna("")

    print("Rows:", len(df))
    print("Columns:", df.columns.tolist())

    if "target_class" in df.columns:
        print("\nClass counts:")
        print(df["target_class"].value_counts().to_string())

    if "phil_id" in df.columns:
        print("\nPHIL IDs:")
        print(df["phil_id"].tolist())

print("\n========== AUDIT SCRIPT INPUTS ==========")

script = Path("final_14_class_feasibility_audit.py")

if not script.exists():
    print("Audit script not found.")
else:
    tree = ast.parse(script.read_text(encoding="utf-8"))

    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func

            if (
                isinstance(func, ast.Attribute)
                and func.attr == "read_csv"
            ):
                print(
                    "Line",
                    node.lineno,
                    ast.unparse(node)
                )

print("\nNo files modified.")
