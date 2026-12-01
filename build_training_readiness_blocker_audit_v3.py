from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent
METRICS = ROOT / "research" / "metrics"

SOURCE = METRICS / "final_record_adjudication_register_admin_reconciled.csv"
OUTPUT_CSV = METRICS / "training_readiness_blocker_audit_v3.csv"
OUTPUT_TXT = METRICS / "training_readiness_blocker_audit_v3_report.txt"

EXPECTED_ZINC = {
    "PMC7260157_FIG1": "ZINC_PATIENT_7260157",
    "PMC3519260_FIG1": "ZINC_PATIENT_3519260",
    "PMC3519260_FIG2": "ZINC_PATIENT_3519260",
    "PMC11979562_FIG1": "ZINC_PATIENT_11979562",
    "PMC11979562_FIG2": "ZINC_PATIENT_11979562",
}


def val(row, column):
    return str(row.get(column, "")).strip()


def classify(row):
    clinical = val(row, "clinical_review_decision")
    adjudication = val(row, "adjudication_review_decision")
    clinical_label = val(row, "clinical_proposed_target_class")
    adjudication_label = val(row, "adjudication_proposed_target")
    evidence = val(row, "clinical_evidence_category").lower()

    patient_confidence = val(row, "patient_group_confidence")
    patient_eligibility = val(row, "single_patient_classifier_eligibility")
    split = val(row, "split_eligibility")

    physical = val(row, "physical_file_verified").lower()
    image_status = val(row, "final_image_status")

    copyright_status = val(row, "copyright_status")
    licence_x = val(row, "licence_x")
    licence_y = val(row, "licence_y")
    credit = val(row, "figure_credit_review")

    modality = val(row, "assigned_modality_group")
    modality_decision = val(row, "modality_decision")

    proposed_label = clinical_label or adjudication_label

    if clinical.lower().startswith("exclude") or adjudication.lower().startswith("exclude"):
        clinical_status = "EXPLICIT_EXCLUSION_REVIEW"
    elif ";" in proposed_label:
        clinical_status = "MULTI_LABEL_REVIEW"
    elif not proposed_label or proposed_label.lower() in {
        "not established", "unconfirmed", "unresolved vitamin deficiency"
    }:
        clinical_status = "TARGET_LABEL_MISSING_OR_UNCONFIRMED"
    elif clinical in {
        "Single-label candidate", "Modality-specific candidate",
        "Patient-linked candidate"
    }:
        clinical_status = "CLINICAL_CANDIDATE_NOT_APPROVED"
    elif clinical in {"HOLD", "Review required", ""}:
        clinical_status = "CLINICAL_REVIEW_PENDING"
    else:
        clinical_status = "MANUAL_CLINICAL_REVIEW_REQUIRED"

    weak_terms = [
        "possible", "nonspecific", "indirect",
        "not established", "combined", "group-level"
    ]
    if any(term in evidence for term in weak_terms):
        if clinical_status != "EXPLICIT_EXCLUSION_REVIEW":
            clinical_status += ";EVIDENCE_QUALIFICATION_REVIEW"

    if split.startswith("EXCLUDE") or "Exclude from ordinary" in patient_eligibility:
        patient_status = "EXCLUDE_FROM_SINGLE_PATIENT_CLASSIFICATION"
    elif (
        "CONFIRMED_SAME_PATIENT" in patient_confidence
        or "same-patient split required" in patient_eligibility.lower()
        or split == "GROUPED_PATIENT_SPLIT_REQUIRED"
    ):
        patient_status = "SAME_PATIENT_GROUP_SPLIT_REQUIRED"
    elif (
        patient_confidence in {
            "UNKNOWN_PATIENT_IDENTITY",
            "SINGLE_CASE_RECORDED_INDEPENDENCE_UNPROVEN",
            "POSSIBLE_LINK_CONSERVATIVE_GROUP",
            "GROUP_PHOTOGRAPH_IDENTITIES_UNKNOWN"
        }
        or "verification required" in patient_eligibility.lower()
        or "independence unproven" in patient_eligibility.lower()
    ):
        patient_status = "PATIENT_INDEPENDENCE_UNRESOLVED"
    else:
        patient_status = "PATIENT_STATUS_REQUIRES_MANUAL_CHECK"

    image_result = (
        "IMAGE_FILE_VERIFIED"
        if physical == "yes" and image_status == "IMAGE_VERIFIED"
        else "IMAGE_FILE_NOT_VERIFIED"
    )

    terms_present = bool(copyright_status or licence_x or licence_y)
    rights_status = (
        "SOURCE_TERMS_DOCUMENTED"
        if terms_present
        else "SOURCE_TERMS_NOT_RECORDED_IN_REGISTER"
    )

    credit_status = (
        "CREDIT_REVIEW_STATUS_RECORDED"
        if credit
        else "CREDIT_REVIEW_NOT_RECORDED_IN_REGISTER"
    )

    if not modality or modality == "UNKNOWN_OR_UNRESOLVED":
        modality_status = "MODALITY_UNRESOLVED"
    elif modality_decision.startswith("EXCLUDE"):
        modality_status = "MODALITY_OR_LABEL_EXCLUSION_REVIEW"
    elif modality_decision in {
        "CLINICAL_REVIEW_REQUIRED", "MODALITY_REVIEW_PENDING",
        "SEPARATE_REVIEW", "LICENCE_AND_LABEL_REVIEW",
        "LABEL_REVIEW_REQUIRED", "SEPARATE_REVIEW_NOT_DOWNLOADED",
        "HOLD_IMAGE_VERIFICATION_LINKED_TO_GROUP_PHOTO"
    }:
        modality_status = "MODALITY_REVIEW_REQUIRED"
    else:
        modality_status = "MODALITY_ASSIGNED_REQUIRES_SIGNOFF"

    if (
        clinical_status == "EXPLICIT_EXCLUSION_REVIEW"
        or patient_status == "EXCLUDE_FROM_SINGLE_PATIENT_CLASSIFICATION"
        or modality_status == "MODALITY_OR_LABEL_EXCLUSION_REVIEW"
    ):
        overall = "EXCLUSION_OR_EXCLUSION_REVIEW"
    elif image_result == "IMAGE_FILE_NOT_VERIFIED":
        overall = "IMAGE_VERIFICATION_REQUIRED"
    elif (
        clinical_status != "CLINICAL_CANDIDATE_NOT_APPROVED"
        or patient_status != "SAME_PATIENT_GROUP_SPLIT_REQUIRED"
        or credit_status != "CREDIT_REVIEW_STATUS_RECORDED"
        or modality_status != "MODALITY_ASSIGNED_REQUIRES_SIGNOFF"
    ):
        overall = "FURTHER_REVIEW_REQUIRED"
    else:
        overall = "CANDIDATE_FOR_MANUAL_FINAL_REVIEW"

    return {
        "clinical_status_v3": clinical_status,
        "patient_status_v3": patient_status,
        "image_status_v3": image_result,
        "rights_evidence_status_v3": rights_status,
        "figure_credit_status_v3": credit_status,
        "modality_status_v3": modality_status,
        "overall_review_status_v3": overall,
        "approval_status_original": val(row, "training_approval_final"),
    }


def validate_zinc(df):
    zinc = df[
        (df["source_family"] == "Europe PMC")
        & df["source_record_id"].isin(EXPECTED_ZINC)
    ].copy()

    if len(zinc) != 5 or set(zinc["source_record_id"]) != set(EXPECTED_ZINC):
        raise ValueError("Expected exactly the five reconciled Zinc records.")

    for _, row in zinc.iterrows():
        sid = val(row, "source_record_id")

        checks = {
            "clinical decision": val(row, "admin_clinical_decision") == "ACCEPTED",
            "rights decision": val(row, "admin_rights_decision") == "ACCEPTED",
            "patient group reviewed": val(row, "admin_patient_group_reviewed").lower() == "true",
            "administrator training approval": val(row, "admin_training_approved").lower() == "false",
            "source patient group": val(row, "source_patient_group") == EXPECTED_ZINC[sid],
            "administrator patient group": val(row, "admin_patient_group") == EXPECTED_ZINC[sid],
        }

        failed = [name for name, passed in checks.items() if not passed]
        if failed:
            raise ValueError(f"{sid}: failed checks: {failed}")

    return zinc


def admin_status(row):
    clinical = val(row, "admin_clinical_decision")
    rights = val(row, "admin_rights_decision")
    reviewed = val(row, "admin_patient_group_reviewed").lower()
    approved = val(row, "admin_training_approved").lower()

    if not clinical and not rights:
        return "ADMIN_REVIEW_NOT_APPLICABLE"
    if clinical == "ACCEPTED" and rights == "ACCEPTED" and reviewed == "true" and approved == "false":
        return "ADMIN_REVIEW_ACCEPTED_TRAINING_NOT_APPROVED"
    if clinical != "ACCEPTED":
        return "ADMIN_CLINICAL_REVIEW_NOT_ACCEPTED"
    if rights != "ACCEPTED":
        return "ADMIN_RIGHTS_REVIEW_NOT_ACCEPTED"
    if reviewed != "true":
        return "ADMIN_PATIENT_GROUP_REVIEW_PENDING"
    if approved != "false":
        return "ADMIN_TRAINING_APPROVAL_SAFETY_REVIEW"
    return "ADMIN_REVIEW_REQUIRES_MANUAL_CHECK"


def add_distribution(report, df, column, heading):
    report.extend(["", heading, "-" * 70])
    for status, count in df[column].value_counts(dropna=False).items():
        report.append(f"{status}: {count}")


def main():
    if not SOURCE.exists():
        raise FileNotFoundError(SOURCE)

    df = pd.read_csv(SOURCE, dtype=str).fillna("")

    required = [
        "source_family", "source_record_id",
        "clinical_proposed_target_class", "clinical_review_decision",
        "adjudication_review_decision", "adjudication_proposed_target",
        "clinical_evidence_category", "patient_group_confidence",
        "single_patient_classifier_eligibility", "split_eligibility",
        "physical_file_verified", "final_image_status",
        "copyright_status", "licence_x", "licence_y",
        "figure_credit_review", "assigned_modality_group",
        "modality_decision", "training_approval_final",
        "candidate_target_class", "dataset_partition",
        "admin_clinical_decision", "admin_rights_decision",
        "admin_patient_group", "admin_patient_group_reviewed",
        "admin_training_approved", "source_patient_group"
    ]

    missing = [column for column in required if column not in df.columns]
    if missing:
        raise ValueError(f"Missing required columns: {missing}")

    if len(df) != 59:
        raise ValueError(f"Expected 59 records; found {len(df)}.")

    composite_id = df["source_family"] + "|" + df["source_record_id"]
    if composite_id.duplicated().any():
        raise ValueError("Duplicate source-family/source-record combinations.")

    if not (df["dataset_partition"] == "NOT_ASSIGNED").all():
        raise ValueError("Unexpected dataset partition. Stop.")

    if not (df["training_approval_final"].str.lower() == "no").all():
        raise ValueError("Unexpected training approval. Stop.")

    zinc = validate_zinc(df)

    results = pd.DataFrame([classify(row) for _, row in df.iterrows()])
    audit = pd.concat([df.reset_index(drop=True), results], axis=1)
    audit["admin_review_status_v3"] = audit.apply(admin_status, axis=1)

    if not (audit["approval_status_original"].str.lower() == "no").all():
        raise ValueError("Original approval validation failed.")

    if not (audit["dataset_partition"] == "NOT_ASSIGNED").all():
        raise ValueError("Partition safety validation failed.")

    if not (zinc["admin_training_approved"].str.lower() == "false").all():
        raise ValueError("Zinc administrator training approval safety check failed.")

    report = [
        "TRAINING READINESS BLOCKER AUDIT — VERSION 3",
        "=" * 70,
        f"Total source records: {len(audit)}",
        "Training approvals granted by this audit: 0",
        f"Original approval values: {audit['approval_status_original'].value_counts().to_dict()}",
        f"Dataset partition values: {audit['dataset_partition'].value_counts().to_dict()}",
    ]

    sections = [
        ("clinical_status_v3", "CLINICAL EVIDENCE STATUS"),
        ("patient_status_v3", "PATIENT IDENTITY / SPLIT STATUS"),
        ("image_status_v3", "IMAGE INTEGRITY STATUS"),
        ("rights_evidence_status_v3", "SOURCE RIGHTS EVIDENCE STATUS"),
        ("figure_credit_status_v3", "FIGURE CREDIT REVIEW STATUS"),
        ("modality_status_v3", "MODALITY STATUS"),
        ("overall_review_status_v3", "OVERALL REVIEW STATUS"),
        ("admin_review_status_v3", "ADMINISTRATOR REVIEW STATUS"),
    ]

    for column, heading in sections:
        add_distribution(report, audit, column, heading)

    report.extend([
        "",
        "ADMINISTRATOR REVIEW RECONCILIATION",
        "-" * 70,
        f"Administrator-reviewed Zinc records: {len(zinc)}",
        f"Clinical decisions: {zinc['admin_clinical_decision'].value_counts().to_dict()}",
        f"Rights decisions: {zinc['admin_rights_decision'].value_counts().to_dict()}",
        f"Patient-group review confirmations: {zinc['admin_patient_group_reviewed'].value_counts().to_dict()}",
        f"Administrator training approvals: {zinc['admin_training_approved'].value_counts().to_dict()}",
        "",
        "ZINC RECORD-LEVEL RECONCILIATION",
        "-" * 70,
    ])

    for _, row in zinc.sort_values("source_record_id").iterrows():
        report.append(
            f"{row['source_record_id']} | "
            f"Clinical={row['admin_clinical_decision']} | "
            f"Rights={row['admin_rights_decision']} | "
            f"Patient={row['source_patient_group']} | "
            f"Confidence={row['patient_group_confidence']} | "
            f"Training={row['admin_training_approved']} | "
            f"Partition={row['dataset_partition']}"
        )

    report.extend([
        "",
        "PATIENT GROUP CONSISTENCY: PASS",
        "",
        "CANDIDATE LABEL DISTRIBUTION — ORIGINAL MANIFEST",
        "-" * 70,
    ])

    audit["candidate_class_for_summary"] = audit["candidate_target_class"].replace(
        "", "[NO CANDIDATE LABEL]"
    )
    for name, group in audit.groupby("candidate_class_for_summary", sort=True):
        report.append(f"{name}: {len(group)}")

    report.extend([
        "",
        f"Records without candidate labels: {(audit['candidate_target_class'] == '').sum()}",
        "",
        "CLINICAL PROPOSED TARGET SUMMARY",
        "-" * 70,
    ])

    audit["clinical_class_for_summary"] = audit["clinical_proposed_target_class"].replace(
        "", "[NO CLINICAL TARGET]"
    )

    for name, group in audit.groupby("clinical_class_for_summary", sort=True):
        report.extend([
            "",
            f"CLINICAL TARGET: {name}",
            f"Records: {len(group)}",
            f"Verified images: {(group['image_status_v3'] == 'IMAGE_FILE_VERIFIED').sum()}",
            f"Image verification required: {(group['image_status_v3'] == 'IMAGE_FILE_NOT_VERIFIED').sum()}",
            f"Training approvals: {(group['approval_status_original'].str.lower() == 'yes').sum()}",
        ])

    report.extend([
        "",
        "IMPORTANT INTERPRETATION",
        "-" * 70,
        "Candidate labels are original dataset labels and are not equivalent to clinical approval.",
        "Clinical proposed targets are reported separately from original candidate labels.",
        "Administrator clinical and rights acceptance is separate from source adjudication.",
        "Administrator review acceptance does not grant training approval.",
        "The two before/after Zinc image pairs represent the same patients and must remain grouped in future splits.",
        "The PMC7260157 single-case record retains patient-independence uncertainty.",
        "A documented licence does not automatically establish figure-level reuse permission.",
        "A verified image does not establish patient independence or label validity.",
        "This report is not legal or clinical clearance.",
        "No training approval is granted or changed.",
        "No dataset partition is assigned.",
        "No input register or SQLite database is modified.",
    ])

    report_text = "\n".join(report)
    OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    audit.to_csv(OUTPUT_CSV, index=False, encoding="utf-8-sig")
    OUTPUT_TXT.write_text(report_text, encoding="utf-8")

    print(report_text)
    print("\nSaved:", OUTPUT_CSV.relative_to(ROOT))
    print("Saved:", OUTPUT_TXT.relative_to(ROOT))
    print("\nFINAL SAFETY VALIDATION")
    print("=" * 70)
    print("Total records:", len(audit))
    print("Zinc administrator records:", len(zinc))
    print("Training approvals granted: 0")
    print("Dataset partitions assigned: 0")
    print("Patient-group consistency: PASS")
    print("Original v2 audit overwritten: NO")


if __name__ == "__main__":
    main()

