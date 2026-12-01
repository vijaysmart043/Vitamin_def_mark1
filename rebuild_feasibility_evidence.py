
from pathlib import Path
from datetime import datetime
import shutil
import pandas as pd

ROOT = Path("research/metrics")

EVIDENCE_PATH = ROOT / "14_class_record_evidence_review.csv"
MATRIX_PATH = ROOT / "14_class_feasibility_matrix.csv"
CANDIDATE_PATH = ROOT / "new_cdc_candidate_leads.csv"
RELATIONSHIP_PATH = ROOT / "new_cdc_candidate_relationship_adjudication.csv"
SPLIT_PATH = ROOT / "patient_level_split_register_v2.csv"

EXPECTED_CLASSES = [
    "Vitamin A deficiency",
    "Vitamin B complex deficiency",
    "Vitamin B12 deficiency",
    "Vitamin B2 deficiency",
    "Vitamin B3 deficiency",
    "Vitamin B9 deficiency",
    "Vitamin C deficiency",
    "Vitamin D deficiency",
    "Vitamin E deficiency",
    "Vitamin K deficiency",
    "Zinc deficiency",
    "Iron deficiency",
    "Biotin deficiency",
    "Protein deficiency",
]

EXPECTED_NEW_IDS = {
    "6189", "21264", "18894", "3996",
    "2436", "21272", "21273", "21274",
    "21275", "21276", "21271",
}

def load(path):
    if not path.exists():
        raise FileNotFoundError(path)
    return pd.read_csv(path, dtype=str).fillna("")

def require_columns(df, columns, name):
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise ValueError(f"{name}: missing columns {missing}")

def unique_join(existing, new_values):
    values = []

    for value in [existing] + list(new_values):
        if not value:
            continue

        for item in str(value).split(";"):
            item = item.strip()
            if item and item not in values:
                values.append(item)

    return "; ".join(values)

def main():
    print("\n========== FEASIBILITY EVIDENCE REBUILD ==========")

    evidence = load(EVIDENCE_PATH)
    matrix = load(MATRIX_PATH)
    candidates = load(CANDIDATE_PATH)
    relationships = load(RELATIONSHIP_PATH)
    split = load(SPLIT_PATH)

    require_columns(
        evidence,
        [
            "source_family", "source_record_id",
            "source_patient_group", "source_label",
            "clinical_proposed_target_class",
            "clinical_evidence_category",
            "clinical_modality", "clinical_review_decision",
            "adjudication_proposed_target",
            "adjudication_evidence_category",
            "adjudication_review_decision",
            "target_class", "label_evidence",
            "modality", "review_decision",
            "training_approval_final",
        ],
        "Evidence register",
    )

    require_columns(
        matrix,
        [
            "target_class", "record_ids", "evidence",
            "modality", "patient_status", "assessment",
            "next_action", "record_count",
            "training_approved_records",
        ],
        "Feasibility matrix",
    )

    require_columns(
        candidates,
        [
            "phil_id", "target_class", "modality",
            "source_evidence", "training_approved",
        ],
        "Candidate register",
    )

    require_columns(
        relationships,
        [
            "phil_id", "relationship_status",
            "patient_group_decision",
            "decision_reason", "training_approved",
        ],
        "Relationship register",
    )

    require_columns(
        split,
        [
            "source_family", "source_record_id",
            "source_patient_group",
            "assigned_modality_group",
            "training_approval_final",
            "split_group_id",
            "physical_file_verified",
        ],
        "Patient split register",
    )

    # -------------------------------------------------
    # 1. Validate the 14-class matrix
    # -------------------------------------------------

    if len(matrix) != 14:
        raise ValueError("Feasibility matrix must contain 14 rows.")

    if set(matrix["target_class"]) != set(EXPECTED_CLASSES):
        raise ValueError("The original 14 target classes have changed.")

    # -------------------------------------------------
    # 2. Validate candidate and relationship registers
    # -------------------------------------------------

    if set(candidates["phil_id"]) != EXPECTED_NEW_IDS:
        raise ValueError("Candidate PHIL IDs do not match expected 11 IDs.")

    if set(relationships["phil_id"]) != EXPECTED_NEW_IDS:
        raise ValueError("Relationship register PHIL IDs do not match.")

    if candidates["phil_id"].duplicated().any():
        raise ValueError("Duplicate candidate PHIL IDs.")

    if relationships["phil_id"].duplicated().any():
        raise ValueError("Duplicate relationship PHIL IDs.")

    if not candidates["training_approved"].str.lower().eq("no").all():
        raise ValueError("A candidate has unexpected training approval.")

    if not relationships["training_approved"].str.lower().eq("no").all():
        raise ValueError("A relationship record has unexpected approval.")

    # -------------------------------------------------
    # 3. Index split and relationship records
    # -------------------------------------------------

    split_cdc = split[
        split["source_family"].str.contains(
            "CDC", case=False, na=False
        )
    ].copy()

    split_cdc["source_record_id"] = (
        split_cdc["source_record_id"].astype(str)
    )

    split_index = split_cdc.set_index("source_record_id")

    relationship_index = relationships.set_index("phil_id")

    existing_keys = set(
        zip(
            evidence["source_family"],
            evidence["source_record_id"],
        )
    )

    new_rows = []

    # -------------------------------------------------
    # 4. Construct new evidence-review records
    # -------------------------------------------------

    for _, candidate in candidates.iterrows():
        phil_id = str(candidate["phil_id"])
        target_class = candidate["target_class"]

        if target_class not in EXPECTED_CLASSES:
            raise ValueError(
                f"Unexpected class for PHIL {phil_id}: {target_class}"
            )

        key = ("CDC PHIL", phil_id)

        if key in existing_keys:
            raise ValueError(
                f"PHIL {phil_id} already exists in evidence register."
            )

        if phil_id not in split_index.index:
            raise ValueError(
                f"PHIL {phil_id} missing from patient split register."
            )

        split_row = split_index.loc[phil_id]
        relationship = relationship_index.loc[phil_id]

        if isinstance(split_row, pd.DataFrame):
            raise ValueError(f"Multiple split rows for PHIL {phil_id}")

        patient_group = str(
            split_row["source_patient_group"]
        )

        modality = str(candidate["modality"])

        # Preserve the actual source's evidence description.
        source_evidence = str(candidate["source_evidence"])

        new_rows.append({
            "source_family": "CDC PHIL",
            "source_record_id": phil_id,
            "source_patient_group": patient_group,
            "source_label": target_class,
            "clinical_proposed_target_class": target_class,
            "clinical_evidence_category": (
                "Explicit CDC source attribution; review pending"
            ),
            "clinical_modality": modality,
            "clinical_review_decision": "PENDING_REVIEW",
            "adjudication_proposed_target": "",
            "adjudication_evidence_category": "",
            "adjudication_review_decision": "PENDING_REVIEW",
            "target_class": target_class,
            "label_evidence": source_evidence,
            "modality": modality,
            "review_decision": "PENDING_REVIEW",
            "training_approval_final": "No",
        })

        print(
            f"Prepared PHIL {phil_id}: "
            f"{target_class} | {modality} | "
            f"{relationship['relationship_status']}"
        )

    additions = pd.DataFrame(
        new_rows,
        columns=evidence.columns,
    )

    rebuilt_evidence = pd.concat(
        [evidence, additions],
        ignore_index=True,
    )

    # -------------------------------------------------
    # 5. Update only Vitamin A and Vitamin D matrix rows
    # -------------------------------------------------

    rebuilt_matrix = matrix.copy()

    class_updates = {
        "Vitamin A deficiency": {
            "ids": ["6189", "21264", "18894", "3996"],
            "assessment": (
                "LIMITED; FIVE SOURCE RECORDS. "
                "Patient independence and reuse signoff remain unresolved."
            ),
            "patient_status": (
                "One existing recorded case; four additional candidates. "
                "Independent patient identities have not been established."
            ),
            "next_action": (
                "Verify patient independence, clinical suitability, "
                "individual PHIL attribution and reuse conditions."
            ),
        },
        "Vitamin D deficiency": {
            "ids": [
                "2436", "21272", "21273",
                "21274", "21275", "21276", "21271",
            ],
            "assessment": (
                "LIMITED; EIGHT SOURCE RECORDS ACROSS MULTIPLE MODALITIES. "
                "Patient identity and reuse reviews remain pending."
            ),
            "patient_status": (
                "PHIL 2435/2436 conservatively grouped; PHIL 21274 "
                "contains three views of one patient; PHIL 21271/21272/"
                "21273/21275 have unknown patient identities within "
                "one educational source series; PHIL 21276 is an "
                "adult case with independence unconfirmed."
            ),
            "next_action": (
                "Resolve patient relationships, review modality-specific "
                "clinical suitability, and complete source rights review."
            ),
        },
    }

    for class_name, update in class_updates.items():
        indices = rebuilt_matrix.index[
            rebuilt_matrix["target_class"] == class_name
        ].tolist()

        if len(indices) != 1:
            raise ValueError(
                f"Expected exactly one matrix row for {class_name}"
            )

        i = indices[0]
        row = rebuilt_matrix.loc[i]

        old_ids = [
            x.strip()
            for x in str(row["record_ids"]).split(";")
            if x.strip()
        ]

        new_ids = update["ids"]

        merged_ids = list(dict.fromkeys(old_ids + new_ids))

        old_count = int(float(row["record_count"] or 0))

        # New candidates must not already be counted.
        already_present = set(old_ids).intersection(new_ids)

        if already_present:
            raise ValueError(
                f"Candidate IDs already in {class_name}: "
                f"{sorted(already_present)}"
            )

        rebuilt_matrix.at[i, "record_ids"] = "; ".join(merged_ids)
        rebuilt_matrix.at[i, "record_count"] = str(
            old_count + len(new_ids)
        )

        candidate_modalities = candidates[
            candidates["phil_id"].isin(new_ids)
        ]["modality"].tolist()

        rebuilt_matrix.at[i, "modality"] = unique_join(
            row["modality"],
            candidate_modalities,
        )

        rebuilt_matrix.at[i, "assessment"] = update["assessment"]
        rebuilt_matrix.at[i, "patient_status"] = update["patient_status"]
        rebuilt_matrix.at[i, "next_action"] = update["next_action"]

        # Do not change the approval count.
        if str(row["training_approved_records"]) != "0":
            raise ValueError(
                f"Unexpected existing approvals for {class_name}"
            )

        print(
            f"\nUpdated {class_name}: "
            f"{old_count} -> {old_count + len(new_ids)} records"
        )

    # -------------------------------------------------
    # 6. Validate before writing
    # -------------------------------------------------

    if len(rebuilt_evidence) != len(evidence) + 11:
        raise ValueError("Evidence row count validation failed.")

    if rebuilt_evidence.duplicated(
        ["source_family", "source_record_id"]
    ).any():
        raise ValueError("Duplicate source records in evidence review.")

    if not rebuilt_evidence[
        "training_approval_final"
    ].str.lower().eq("no").all():
        raise ValueError("Unexpected training approval in evidence review.")

    if set(rebuilt_matrix["target_class"]) != set(EXPECTED_CLASSES):
        raise ValueError("Target class validation failed.")

    for class_name, update in class_updates.items():
        row = rebuilt_matrix[
            rebuilt_matrix["target_class"] == class_name
        ].iloc[0]

        expected_count = (
            int(float(
                matrix.loc[
                    matrix["target_class"] == class_name,
                    "record_count"
                ].iloc[0]
            )) + len(update["ids"])
        )

        if int(float(row["record_count"])) != expected_count:
            raise ValueError(
                f"Incorrect record count for {class_name}"
            )

    # -------------------------------------------------
    # 7. Back up both original files
    # -------------------------------------------------

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_dir = ROOT / "feasibility_rebuild_backups" / timestamp
    backup_dir.mkdir(parents=True, exist_ok=False)

    shutil.copy2(EVIDENCE_PATH, backup_dir / EVIDENCE_PATH.name)
    shutil.copy2(MATRIX_PATH, backup_dir / MATRIX_PATH.name)

    # -------------------------------------------------
    # 8. Save using temporary files
    # -------------------------------------------------

    evidence_temp = EVIDENCE_PATH.with_suffix(".tmp")
    matrix_temp = MATRIX_PATH.with_suffix(".tmp")

    rebuilt_evidence.to_csv(evidence_temp, index=False)
    rebuilt_matrix.to_csv(matrix_temp, index=False)

    pd.read_csv(evidence_temp, dtype=str).fillna("")
    pd.read_csv(matrix_temp, dtype=str).fillna("")

    evidence_temp.replace(EVIDENCE_PATH)
    matrix_temp.replace(MATRIX_PATH)

    # -------------------------------------------------
    # 9. Final report
    # -------------------------------------------------

    print("\n" + "=" * 65)
    print("FEASIBILITY EVIDENCE REBUILD COMPLETE")
    print("=" * 65)

    print("Evidence rows:", len(rebuilt_evidence))
    print("Original evidence rows:", len(evidence))
    print("New candidate rows:", len(additions))

    print("\nUpdated matrix counts:")

    for _, row in rebuilt_matrix.iterrows():
        print(
            f"{row['target_class']}: "
            f"{row['record_count']} records | "
            f"{row['training_approved_records']} approved"
        )

    print("\nTraining approvals granted: 0")
    print("All 14 original classes preserved.")
    print("Patient grouping was not altered.")
    print("Backup:", backup_dir)
    print("Evidence register:", EVIDENCE_PATH)
    print("Matrix:", MATRIX_PATH)

if __name__ == "__main__":
    main()
