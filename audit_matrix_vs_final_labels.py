
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent
M = ROOT / "research" / "metrics"

matrix = pd.read_csv(
    M / "14_class_feasibility_matrix_corrected_single_label.csv",
    dtype=str
).fillna("")

final = pd.read_csv(
    M / "final_record_adjudication_register.csv",
    dtype=str
).fillna("")

rows = []

for _, item in matrix.iterrows():
    target = item["target_class"].strip()

    for record_id in item["record_ids"].split(";"):
        record_id = record_id.strip()
        if not record_id:
            continue

        match = final[
            final["source_record_id"].str.strip() == record_id
        ]

        if match.empty:
            rows.append({
                "record_id": record_id,
                "matrix_target": target,
                "final_clinical_target": "",
                "final_adjudication_target": "",
                "clinical_decision": "",
                "image_verified": "",
                "status": "MISSING_FINAL_RECORD",
            })
            continue

        r = match.iloc[0]

        clinical = r.get("clinical_proposed_target_class", "").strip()
        adjudicated = r.get("adjudication_proposed_target", "").strip()
        decision = r.get("clinical_review_decision", "").strip()
        verified = r.get("physical_file_verified", "").strip()

        if not clinical and not adjudicated:
            status = "NO_FINAL_CLINICAL_TARGET"
        elif target.lower() not in clinical.lower() and target.lower() not in adjudicated.lower():
            status = "TARGET_MISMATCH_REVIEW"
        else:
            status = "TARGET_PRESENT_REVIEW_STILL_REQUIRED"

        rows.append({
            "record_id": record_id,
            "matrix_target": target,
            "final_clinical_target": clinical,
            "final_adjudication_target": adjudicated,
            "clinical_decision": decision,
            "image_verified": verified,
            "status": status,
        })

result = pd.DataFrame(rows)

output = M / "matrix_vs_final_label_consistency_audit.csv"
result.to_csv(output, index=False, encoding="utf-8-sig")

print("=" * 70)
print("MATRIX VS FINAL LABEL CONSISTENCY")
print("Records checked:", len(result))
print("\nSTATUS COUNTS:")
print(result["status"].value_counts().to_string())

print("\nRECORDS REQUIRING REVIEW:")
issues = result[result["status"] != "TARGET_PRESENT_REVIEW_STILL_REQUIRED"]

if issues.empty:
    print("None")
else:
    print(issues.to_string(index=False))

print("\nSaved:", output)
print("No source register or approval status modified.")

