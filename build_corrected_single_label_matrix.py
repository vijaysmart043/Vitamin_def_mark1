
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent
METRICS = ROOT / "research" / "metrics"

SOURCE = METRICS / "14_class_feasibility_matrix.csv"
EVIDENCE = METRICS / "14_class_record_evidence_review.csv"

OUTPUT = METRICS / "14_class_feasibility_matrix_corrected_single_label.csv"
REPORT = METRICS / "14_class_feasibility_matrix_corrected_report.txt"

REMOVE_ID = "6180"

def parse_ids(value):
    if pd.isna(value) or not str(value).strip():
        return []
    return [
        x.strip()
        for x in str(value).split(";")
        if x.strip()
    ]

def main():
    if not SOURCE.exists() or not EVIDENCE.exists():
        raise FileNotFoundError("Required source register is missing.")

    matrix = pd.read_csv(SOURCE, dtype=str).fillna("")
    evidence = pd.read_csv(EVIDENCE, dtype=str).fillna("")

    required = {
        "target_class", "record_ids",
        "record_count", "training_approved_records"
    }

    if not required.issubset(matrix.columns):
        raise ValueError("Matrix columns do not match expected schema.")

    if not {
        "source_record_id", "training_approval_final"
    }.issubset(evidence.columns):
        raise ValueError("Evidence register columns are missing.")

    if len(matrix[matrix["target_class"] == "Vitamin B complex deficiency"]) != 1:
        raise ValueError("Expected exactly one Vitamin B complex matrix row.")

    if len(matrix[matrix["target_class"] == "Protein deficiency"]) != 1:
        raise ValueError("Expected exactly one Protein matrix row.")

    updated = matrix.copy()
    changes = []

    for class_name in [
        "Vitamin B complex deficiency",
        "Protein deficiency"
    ]:
        index = updated.index[updated["target_class"] == class_name][0]
        ids = parse_ids(updated.at[index, "record_ids"])

        if REMOVE_ID not in ids:
            raise ValueError(
                f"PHIL {REMOVE_ID} was not found in {class_name}. "
                "No output written."
            )

        new_ids = [x for x in ids if x != REMOVE_ID]

        updated.at[index, "record_ids"] = ";".join(new_ids)
        updated.at[index, "record_count"] = str(len(new_ids))

        changes.append(
            f"{class_name}: {len(ids)} -> {len(new_ids)} records"
        )

        if class_name == "Vitamin B complex deficiency":
            if "assessment" in updated.columns:
                updated.at[index, "assessment"] = (
                    "NOT VALIDATED AS SINGLE CLASS; "
                    "combined B-complex/protein case excluded."
                )
            if "patient_status" in updated.columns:
                updated.at[index, "patient_status"] = (
                    "No independent B-complex-only case established."
                )
            if "next_action" in updated.columns:
                updated.at[index, "next_action"] = (
                    "Find independently documented B-complex-only cases."
                )

        elif class_name == "Protein deficiency":
            if "assessment" in updated.columns:
                updated.at[index, "assessment"] = (
                    "PROMISING SOURCE MATERIAL; REVIEW REQUIRED. "
                    "Combined PHIL 6180 excluded from single-label count."
                )
            if "next_action" in updated.columns:
                updated.at[index, "next_action"] = (
                    "Review remaining records for patient overlap, "
                    "group photographs, clinical suitability and rights."
                )

    # Recalculate total matrix entries and duplicate IDs.
    all_ids = []
    for value in updated["record_ids"]:
        all_ids.extend(parse_ids(value))

    duplicates = sorted({
        x for x in all_ids if all_ids.count(x) > 1
    })

    evidence_ids = set(evidence["source_record_id"].str.strip())
    matrix_ids = set(all_ids)

    missing_from_evidence = sorted(matrix_ids - evidence_ids)
    absent_from_matrix = sorted(evidence_ids - matrix_ids)

    # Confirm PHIL 6180 is still preserved in the original evidence register.
    original_6180 = evidence[
        evidence["source_record_id"].str.strip() == REMOVE_ID
    ]

    if len(original_6180) != 1:
        raise ValueError(
            "Expected exactly one PHIL 6180 evidence record."
        )

    if not original_6180.iloc[0]["training_approval_final"].strip().lower() == "no":
        raise ValueError("Unexpected training approval status for PHIL 6180.")

    updated.to_csv(OUTPUT, index=False, encoding="utf-8-sig")

    lines = [
        "CORRECTED SINGLE-LABEL FEASIBILITY MATRIX",
        "=" * 65,
        "Original matrix and evidence register were not modified.",
        "",
        *changes,
        "",
        f"Target class rows: {len(updated)}",
        f"Matrix record entries: {len(all_ids)}",
        f"Unique matrix IDs: {len(matrix_ids)}",
        f"Repeated IDs: {duplicates or 'None'}",
        f"Matrix IDs missing from evidence: {missing_from_evidence or 'None'}",
        f"Evidence IDs not in matrix: {absent_from_matrix}",
        "",
        "PHIL 6180 remains in the evidence register as a combined",
        "Vitamin B-complex/protein case, not a single-label example.",
        "",
        "TRAINING APPROVALS WERE NOT GRANTED OR CHANGED.",
        "This corrected matrix does not establish model-training readiness."
    ]

    REPORT.write_text("\n".join(lines), encoding="utf-8")

    print("\n".join(lines))
    print("\nSAVED:")
    print(OUTPUT)
    print(REPORT)
    print("\nCORRECTED MATRIX GENERATED SUCCESSFULLY.")

if __name__ == "__main__":
    main()
