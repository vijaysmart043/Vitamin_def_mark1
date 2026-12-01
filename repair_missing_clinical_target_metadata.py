
from pathlib import Path
import pandas as pd
import shutil
from datetime import datetime

ROOT = Path(__file__).resolve().parent
METRICS = ROOT / "research" / "metrics"

SOURCE = METRICS / "final_record_adjudication_register.csv"
EVIDENCE = METRICS / "14_class_record_evidence_review.csv"

BACKUP_DIR = METRICS / "metadata_repair_backups"

ZINC_IDS = {
    "PMC7260157_FIG1",
    "PMC3519260_FIG1",
    "PMC3519260_FIG2",
    "PMC11979562_FIG1",
    "PMC11979562_FIG2",
}


def make_keys(df):
    return (
        df["source_family"].astype(str).str.strip()
        + "|"
        + df["source_record_id"].astype(str).str.strip()
    )


def main():
    if not SOURCE.exists() or not EVIDENCE.exists():
        raise FileNotFoundError("Required register not found.")

    final = pd.read_csv(SOURCE, dtype=str).fillna("")
    evidence = pd.read_csv(EVIDENCE, dtype=str).fillna("")

    required_final = [
        "source_family",
        "source_record_id",
        "target_class",
        "training_approval_final",
    ]

    required_evidence = [
        "source_family",
        "source_record_id",
        "target_class",
        "clinical_proposed_target_class",
        "training_approval_final",
    ]

    for col in required_final:
        if col not in final.columns:
            raise ValueError(f"Missing final column: {col}")

    for col in required_evidence:
        if col not in evidence.columns:
            raise ValueError(f"Missing evidence column: {col}")

    final_keys = make_keys(final)
    evidence_keys = make_keys(evidence)

    if final_keys.duplicated().any():
        raise ValueError("Duplicate keys in final register.")

    if evidence_keys.duplicated().any():
        raise ValueError("Duplicate keys in evidence register.")

    zinc = final[
        (final["source_family"] == "Europe PMC")
        & (final["source_record_id"].isin(ZINC_IDS))
    ].copy()

    if len(zinc) != 5:
        raise ValueError(f"Expected 5 zinc records, found {len(zinc)}.")

    if not (zinc["target_class"] == "Zinc deficiency").all():
        raise ValueError("Zinc target mismatch.")

    if not (zinc["training_approval_final"].str.lower() == "no").all():
        raise ValueError("Unexpected training approval in final register.")

    evidence_index = {
        record_key: index
        for index, record_key in enumerate(evidence_keys.tolist())
    }

    updated = []

    for _, row in zinc.iterrows():
        record_key = (
            row["source_family"] + "|" + row["source_record_id"]
        )

        if record_key not in evidence_index:
            raise ValueError(f"Missing evidence record: {record_key}")

        idx = evidence_index[record_key]

        current = evidence.at[idx, "clinical_proposed_target_class"]
        target = evidence.at[idx, "target_class"]

        if current and current != "Zinc deficiency":
            raise ValueError(f"Clinical target conflict: {record_key}")

        if target and target != "Zinc deficiency":
            raise ValueError(f"Target class conflict: {record_key}")

        updated.append((idx, record_key))

    # Prepare changes in memory only after all records pass validation.
    for idx, record_key in updated:
        evidence.at[idx, "clinical_proposed_target_class"] = (
            "Zinc deficiency"
        )
        evidence.at[idx, "target_class"] = "Zinc deficiency"

    if not (evidence["training_approval_final"].str.lower() == "no").all():
        raise ValueError("Approval validation failed.")

    # Confirm exactly five target fields are now populated.
    for idx, record_key in updated:
        if evidence.at[idx, "clinical_proposed_target_class"] != "Zinc deficiency":
            raise ValueError(f"Post-update validation failed: {record_key}")

    # Create backups only after validation.
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    shutil.copy2(
        EVIDENCE,
        BACKUP_DIR / f"14_class_record_evidence_review_{timestamp}.csv"
    )

    # Write the evidence register.
    evidence.to_csv(EVIDENCE, index=False, encoding="utf-8-sig")

    print("\nMETADATA REPAIR COMPLETE")
    print("=" * 55)
    print("Zinc records corrected:", len(updated))
    for _, record_key in updated:
        print(" -", record_key)

    print("CDC records altered: 0")
    print("Final adjudication register altered: 0")
    print("Training approvals changed: 0")
    print("Evidence rows:", len(evidence))
    print("Backup:", BACKUP_DIR.relative_to(ROOT))
    print("Updated:", EVIDENCE.relative_to(ROOT))


if __name__ == "__main__":
    main()
