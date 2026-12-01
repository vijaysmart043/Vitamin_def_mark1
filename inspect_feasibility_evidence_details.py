
from pathlib import Path
import ast
import pandas as pd

root = Path("research/metrics")

print("\n========== AUDIT SCRIPT CONFIGURATION ==========")

script_path = Path("final_14_class_feasibility_audit.py")
source = script_path.read_text(encoding="utf-8")

for number, line in enumerate(source.splitlines(), 1):
    if any(term in line.lower() for term in [
        "matrix_path",
        "evidence_path",
        "discovery_path",
        "read_csv",
        "record_count",
        "target_class",
    ]):
        print(f"{number}: {line}")

tree = ast.parse(source)

print("\n========== CSV INPUT EXPRESSIONS ==========")

for node in ast.walk(tree):
    if isinstance(node, ast.Call):
        if isinstance(node.func, ast.Attribute):
            if node.func.attr == "read_csv":
                print(
                    f"Line {node.lineno}: "
                    f"{ast.unparse(node)}"
                )

# --------------------------------------------------------

evidence_path = root / "14_class_record_evidence_review.csv"
evidence = pd.read_csv(
    evidence_path,
    dtype=str
).fillna("")

print("\n========== EXISTING EVIDENCE REVIEW ==========")
print("Total rows:", len(evidence))

print("\nExisting Vitamin A / Vitamin D related records:")

for column in [
    "source_record_id",
    "source_label",
    "clinical_proposed_target_class",
    "adjudication_proposed_target",
    "target_class",
    "clinical_evidence_category",
    "clinical_modality",
    "review_decision",
    "training_approval_final",
]:
    if column in evidence.columns:
        print("\nCOLUMN:", column)
        print(
            evidence.loc[
                evidence[column].str.contains(
                    "Vitamin A|Vitamin D|rickets|xerophthalmia",
                    case=False,
                    regex=True,
                    na=False
                ),
                ["source_record_id", column]
            ].to_string(index=False)
        )

print("\n========== EXISTING DISCOVERY REGISTER ==========")

discovery_files = [
    root / "targeted_source_discovery_register.csv",
    root / "new_cdc_candidate_leads.csv",
]

for path in discovery_files:
    if not path.exists():
        continue

    df = pd.read_csv(path, dtype=str).fillna("")

    print("\nFILE:", path)
    print("Rows:", len(df))
    print("Columns:", df.columns.tolist())
    print(df.to_string(index=False))

print("\nNo files modified.")
