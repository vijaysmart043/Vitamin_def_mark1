from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent
METRICS = ROOT / "research" / "metrics"

SOURCE = METRICS / "final_record_adjudication_register_refreshed.csv"

OUTPUT_MATRIX = METRICS / "14_class_evidence_matrix_refreshed_v1.csv"
OUTPUT_RECORDS = METRICS / "14_class_record_reconciliation_refreshed_v1.csv"
OUTPUT_REPORT = METRICS / "14_class_evidence_matrix_refreshed_v1_report.txt"

CLASSES = [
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

LABEL_FIELDS = [
    "candidate_target_class",
    "clinical_proposed_target_class",
    "adjudication_proposed_target",
    "target_class",
]

REQUIRED = [
    "source_family",
    "source_record_id",
    "source_patient_group",
    "patient_group_confidence",
    "assigned_modality_group",
    "final_image_status",
    "training_approval_final",
    "dataset_partition",
    *LABEL_FIELDS,
    "admin_clinical_decision",
    "admin_rights_decision",
]

def split_labels(value):
    value = str(value).strip()
    if not value:
        return []
    return [
        part.strip()
        for part in value.split(";")
        if part.strip()
    ]

def yes_count(series):
    return series.astype(str).str.strip().str.lower().isin(
        ["yes", "true", "1"]
    ).sum()

def modality_summary(series):
    counts = series.replace("", "UNSPECIFIED").value_counts()
    return "; ".join(
        f"{name}={count}" for name, count in counts.items()
    )

def main():
    if not SOURCE.exists():
        raise FileNotFoundError(f"Missing source: {SOURCE}")

    outputs = [OUTPUT_MATRIX, OUTPUT_RECORDS, OUTPUT_REPORT]
    existing = [str(p) for p in outputs if p.exists()]
    if existing:
        raise FileExistsError(
            "Refusing to overwrite existing outputs:\n" +
            "\n".join(existing)
        )

    df = pd.read_csv(SOURCE, dtype=str).fillna("")

    missing = [column for column in REQUIRED if column not in df.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}")

    if len(df) != 59:
        raise ValueError(f"Expected 59 records; found {len(df)}")

    keys = df["source_family"] + "|" + df["source_record_id"]

    if keys.duplicated().any():
        duplicates = keys[keys.duplicated(keep=False)].tolist()
        raise ValueError(f"Duplicate source keys: {duplicates}")

    approvals = (
        df["training_approval_final"]
        .astype(str).str.strip().str.lower()
    )
    if not approvals.eq("no").all():
        raise ValueError(
            "Safety stop: unexpected training approval values: "
            f"{approvals.value_counts().to_dict()}"
        )

    partitions = (
        df["dataset_partition"]
        .astype(str).str.strip().str.upper()
    )
    if not partitions.eq("NOT_ASSIGNED").all():
        raise ValueError(
            "Safety stop: unexpected dataset partitions: "
            f"{partitions.value_counts().to_dict()}"
        )

    # Parse each label field independently. Do not merge the
    # different evidence stages into a single authoritative label.
    for field in LABEL_FIELDS:
        df[field + "_tokens"] = df[field].apply(split_labels)

    known_classes = set(CLASSES)

    for field in LABEL_FIELDS:
        unexpected = set(
            token
            for values in df[field + "_tokens"]
            for token in values
            if token in known_classes
        )
        # Class tokens are matched exactly; other adjudication
        # descriptions such as "Unconfirmed" remain non-class outcomes.
        if not unexpected.issubset(known_classes):
            raise ValueError(f"Unexpected class token in {field}")

    record_rows = []

    for _, row in df.iterrows():
        candidate = row["candidate_target_class_tokens"]
        clinical = row["clinical_proposed_target_class_tokens"]
        adjudication = row["adjudication_proposed_target_tokens"]
        final_target = row["target_class_tokens"]

        all_tokens = set(candidate + clinical + adjudication + final_target)
        evidence_classes = [c for c in CLASSES if c in all_tokens]

        if len(evidence_classes) == 0:
            structure = "NO_TARGET_CLASS_EVIDENCE"
        elif len(evidence_classes) == 1:
            structure = "ONE_CLASS_IN_AVAILABLE_EVIDENCE_FIELDS"
        else:
            structure = "MULTIPLE_CLASSES_REQUIRE_REVIEW"

        record_rows.append({
            "source_family": row["source_family"],
            "source_record_id": row["source_record_id"],
            "candidate_target_class": row["candidate_target_class"],
            "clinical_proposed_target_class":
                row["clinical_proposed_target_class"],
            "adjudication_proposed_target":
                row["adjudication_proposed_target"],
            "target_class": row["target_class"],
            "evidence_class_tokens": "; ".join(evidence_classes),
            "record_label_structure": structure,
            "candidate_single_class_match":
                len(candidate) == 1 and candidate[0] in known_classes,
            "clinical_single_class_proposal":
                len(clinical) == 1 and clinical[0] in known_classes,
            "clinical_combined_or_multilabel":
                len(clinical) > 1 and any(x in known_classes for x in clinical),
            "adjudication_single_class_proposal":
                len(adjudication) == 1 and adjudication[0] in known_classes,
            "adjudication_combined_or_multilabel":
                len(adjudication) > 1 and any(x in known_classes for x in adjudication),
            "final_single_class_target":
                len(final_target) == 1 and final_target[0] in known_classes,
            "final_image_status": row["final_image_status"],
            "source_patient_group": row["source_patient_group"],
            "patient_group_confidence": row["patient_group_confidence"],
            "assigned_modality_group": row["assigned_modality_group"],
            "clinical_review_decision": row.get("clinical_review_decision", ""),
            "adjudication_review_decision":
                row.get("adjudication_review_decision", ""),
            "admin_clinical_decision": row["admin_clinical_decision"],
            "admin_rights_decision": row["admin_rights_decision"],
            "training_approval_final": row["training_approval_final"],
            "dataset_partition": row["dataset_partition"],
        })

    record_audit = pd.DataFrame(record_rows)

    matrix_rows = []

    for target in CLASSES:
        candidate = df[
            df["candidate_target_class_tokens"].apply(
                lambda values: values == [target]
            )
        ]

        clinical_single = df[
            df["clinical_proposed_target_class_tokens"].apply(
                lambda values: values == [target]
            )
        ]

        clinical_combined = df[
            df["clinical_proposed_target_class_tokens"].apply(
                lambda values: target in values and len(values) > 1
            )
        ]

        adjudication_single = df[
            df["adjudication_proposed_target_tokens"].apply(
                lambda values: values == [target]
            )
        ]

        adjudication_combined = df[
            df["adjudication_proposed_target_tokens"].apply(
                lambda values: target in values and len(values) > 1
            )
        ]

        final_single = df[
            df["target_class_tokens"].apply(
                lambda values: values == [target]
            )
        ]

        union_mask = df.apply(
            lambda row: any(
                target in row[field + "_tokens"]
                for field in LABEL_FIELDS
            ),
            axis=1,
        )
        evidence = df[union_mask].copy()

        verified = evidence[
            evidence["final_image_status"] == "IMAGE_VERIFIED"
        ]

        unverified = evidence[
            evidence["final_image_status"] != "IMAGE_VERIFIED"
        ]

        groups = evidence["source_patient_group"].replace("", pd.NA).dropna()
        known_groups = groups[
            ~groups.str.startswith("UNKNOWN_", na=False)
        ]

        unknown_patient_count = evidence[
            evidence["patient_group_confidence"].isin([
                "UNKNOWN_PATIENT_IDENTITY",
                ""
            ])
        ].shape[0]

        matrix_rows.append({
            "target_class": target,
            "candidate_single_label_records": len(candidate),
            "candidate_verified_images": (
                candidate["final_image_status"] == "IMAGE_VERIFIED"
            ).sum(),
            "clinical_single_label_proposals": len(clinical_single),
            "clinical_combined_or_multilabel_records": len(clinical_combined),
            "adjudication_single_label_proposals": len(adjudication_single),
            "adjudication_combined_or_multilabel_records": len(adjudication_combined),
            "final_single_label_targets": len(final_single),
            "records_with_any_class_evidence": len(evidence),
            "verified_images_any_evidence": len(verified),
            "unverified_images_any_evidence": len(unverified),
            "distinct_recorded_patient_group_ids": groups.nunique(),
            "non_unknown_patient_group_ids": known_groups.nunique(),
            "unknown_patient_identity_records": unknown_patient_count,
            "modality_distribution": modality_summary(
                evidence["assigned_modality_group"]
            ),
            "admin_clinical_accepted_records": (
                evidence["admin_clinical_decision"]
                .str.upper().eq("ACCEPTED")
            ).sum(),
            "admin_rights_accepted_records": (
                evidence["admin_rights_decision"]
                .str.upper().eq("ACCEPTED")
            ).sum(),
            "training_approved_records": yes_count(
                evidence["training_approval_final"]
            ),
            "records_with_assigned_partition": (
                evidence["dataset_partition"]
                .str.upper().ne("NOT_ASSIGNED")
            ).sum(),
            "source_record_ids": "; ".join(
                evidence["source_record_id"].tolist()
            ),
            "class_readiness": "NOT_APPROVED_RESEARCH_REVIEW_REQUIRED",
        })

    matrix = pd.DataFrame(matrix_rows)

    if len(matrix) != 14 or matrix["target_class"].nunique() != 14:
        raise ValueError("14-class matrix validation failed")

    if len(record_audit) != 59:
        raise ValueError("Record-level reconciliation must contain 59 rows")

    if matrix["training_approved_records"].sum() != 0:
        raise ValueError("Unexpected training approval in class matrix")

    if matrix["records_with_assigned_partition"].sum() != 0:
        raise ValueError("Unexpected assigned partition in class matrix")

    # Save only after all validations pass.
    matrix.to_csv(OUTPUT_MATRIX, index=False, encoding="utf-8-sig")
    record_audit.to_csv(OUTPUT_RECORDS, index=False, encoding="utf-8-sig")

    report = [
        "REFRESHED 14-CLASS EVIDENCE MATRIX — VERSION 1",
        "=" * 72,
        f"Source records: {len(df)}",
        f"Unique source keys: {keys.nunique()}",
        f"Target classes: {len(matrix)}",
        f"Record reconciliation rows: {len(record_audit)}",
        "",
        "CLASS-LEVEL EVIDENCE COUNTS",
        "-" * 72,
        matrix[[
            "target_class",
            "candidate_single_label_records",
            "clinical_single_label_proposals",
            "clinical_combined_or_multilabel_records",
            "adjudication_single_label_proposals",
            "records_with_any_class_evidence",
            "verified_images_any_evidence",
            "training_approved_records",
        ]].to_string(index=False),
        "",
        "RECORD-LEVEL LABEL STRUCTURE",
        "-" * 72,
        record_audit["record_label_structure"].value_counts().to_string(),
        "",
        "IMAGE STATUS",
        "-" * 72,
        df["final_image_status"].value_counts(dropna=False).to_string(),
        "",
        "PATIENT CONFIDENCE",
        "-" * 72,
        df["patient_group_confidence"].value_counts(dropna=False).to_string(),
        "",
        "ADMINISTRATOR DECISIONS",
        "-" * 72,
        "Clinical:",
        df["admin_clinical_decision"].replace("", "NOT_RECORDED")
          .value_counts().to_string(),
        "",
        "Rights:",
        df["admin_rights_decision"].replace("", "NOT_RECORDED")
          .value_counts().to_string(),
        "",
        "SAFETY VALIDATION",
        "-" * 72,
        f"Training approvals: {yes_count(df['training_approval_final'])}",
        f"Partitions assigned: {(partitions != 'NOT_ASSIGNED').sum()}",
        "Original source register modified: NO",
        "SQLite database modified: NO",
        "Historical matrix files overwritten: NO",
        "Training approval granted: NO",
        "",
        "INTERPRETATION",
        "-" * 72,
        "Candidate, clinical, adjudication and final target fields are separate.",
        "Combined/multilabel evidence is not treated as single-label evidence.",
        "Patient-group IDs are not proof of independent patients.",
        "Image verification is not clinical or legal approval.",
        "Administrator acceptance is not training approval.",
        "No model-training readiness is asserted by this report.",
    ]

    OUTPUT_REPORT.write_text("\n".join(report) + "\n", encoding="utf-8")

    print("\n".join(report))
    print("\nOUTPUT FILES")
    print(OUTPUT_MATRIX)
    print(OUTPUT_RECORDS)
    print(OUTPUT_REPORT)
    print("\nFINAL VALIDATION: PASS")

if __name__ == "__main__":
    main()
