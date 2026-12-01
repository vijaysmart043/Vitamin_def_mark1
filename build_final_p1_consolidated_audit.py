
from pathlib import Path
import pandas as pd

BASE = Path("research/metrics")

FILES = {
    "rights": BASE / "final_source_rights_review_register.csv",
    "visual": BASE / "p1_consolidated_review_status.csv",
    "attribution": BASE / "academic_attribution_checklist.csv",
    "patient": BASE / "patient_group_confidence_register.csv",
}

EXPECTED_IDS = [
    "1701",
    "2435",
    "20259",
    "PMC7260157_FIG1",
    "PMC3519260_FIG1",
    "PMC3519260_FIG2",
    "PMC11979562_FIG1",
    "PMC11979562_FIG2",
]

def load_register(label, path):
    if not path.exists():
        raise FileNotFoundError(f"{label} not found: {path}")

    df = pd.read_csv(path, dtype=str).fillna("")

    if "source_record_id" not in df.columns:
        raise ValueError(
            f"{label}: source_record_id column missing"
        )

    if df["source_record_id"].duplicated().any():
        duplicates = df.loc[
            df["source_record_id"].duplicated(False),
            "source_record_id"
        ].tolist()
        raise ValueError(
            f"{label}: duplicate source IDs: {duplicates}"
        )

    missing = set(EXPECTED_IDS) - set(df["source_record_id"])
    if missing:
        raise ValueError(
            f"{label}: expected records missing: {sorted(missing)}"
        )

    return df[df["source_record_id"].isin(EXPECTED_IDS)].copy()


rights = load_register("RIGHTS", FILES["rights"])
visual = load_register("VISUAL", FILES["visual"])
attribution = load_register("ATTRIBUTION", FILES["attribution"])
patient = load_register("PATIENT", FILES["patient"])

# Select only relevant fields to avoid accidental suffix confusion.
rights_cols = [
    "source_record_id",
    "licence",
    "source_licence_status",
    "attribution_verification",
    "figure_credit_verification",
    "figure_rights_status",
    "additional_review_required",
    "academic_project_use",
    "publisher_figure_review",
    "figure_caption_evidence",
    "third_party_credit_review",
    "figure_licence_evidence",
    "final_rights_decision",
    "training_approval",
]

visual_cols = [
    "source_record_id",
    "target_class",
    "image_status",
    "sha256",
    "source_audit_diagnosis",
    "source_audit_caption",
    "evidence_status",
    "visual_subject_count",
    "clinical_feature_visible",
    "image_quality",
    "modality_suitable",
    "reviewer_visual_decision",
    "reviewer_visual_notes",
]

attribution_cols = [
    "source_record_id",
    "publication_citation",
    "proposed_attribution_text",
    "attribution_verification_status",
    "figure_credit_verification_status",
    "author_metadata_status",
    "review_status",
]

patient_cols = [
    "source_record_id",
    "source_patient_group",
    "patient_group_confidence",
    "patient_relationship_reason",
    "single_patient_classifier_eligibility",
]

for label, df, columns in [
    ("RIGHTS", rights, rights_cols),
    ("VISUAL", visual, visual_cols),
    ("ATTRIBUTION", attribution, attribution_cols),
    ("PATIENT", patient, patient_cols),
]:
    missing_cols = set(columns) - set(df.columns)
    if missing_cols:
        raise ValueError(
            f"{label}: missing columns {sorted(missing_cols)}"
        )

merged = rights[rights_cols].merge(
    visual[visual_cols],
    on="source_record_id",
    how="inner",
    validate="one_to_one"
)

merged = merged.merge(
    attribution[attribution_cols],
    on="source_record_id",
    how="inner",
    validate="one_to_one",
    suffixes=("_rights", "_attribution")
)

merged = merged.merge(
    patient[patient_cols],
    on="source_record_id",
    how="inner",
    validate="one_to_one"
)

if len(merged) != 8:
    raise ValueError(
        f"Expected 8 merged rows; found {len(merged)}"
    )

def is_pending(value):
    return str(value).strip().upper() in (
        "", "PENDING", "NOT_VERIFIED", "UNKNOWN"
    )

def evaluate(row):
    flags = []

    # Image integrity and visual review
    if row["image_status"].strip().upper() not in (
        "VERIFIED", "VALID", "YES", "IMAGE_VERIFIED"
    ):
        flags.append("IMAGE_STATUS_REQUIRES_CONFIRMATION")

    if row["reviewer_visual_decision"].strip().upper() != "HOLD":
        flags.append("VISUAL_DECISION_REQUIRES_REVIEW")

    # Clinical evidence is not inferred from image appearance
    if is_pending(row["evidence_status"]):
        flags.append("CLINICAL_EVIDENCE_REQUIRES_REVIEW")

    # Rights and attribution
    if row["final_rights_decision"].strip().upper() != "HOLD":
        flags.append("RIGHTS_DECISION_REQUIRES_REVIEW")

    if is_pending(row["attribution_verification_status"]):
        flags.append("ATTRIBUTION_VERIFICATION_PENDING")

    if is_pending(row["figure_credit_verification_status"]):
        flags.append("FIGURE_CREDIT_VERIFICATION_PENDING")

    if (
        "FIGURE_LEVEL_THIRD_PARTY_EXCLUSIONS_NOT_RULED_OUT"
        in row["figure_rights_status"]
    ):
        flags.append("FIGURE_LEVEL_RIGHTS_EXCLUSIONS_UNRESOLVED")

    # Patient independence
    confidence = row["patient_group_confidence"].upper()

    if "UNKNOWN_PATIENT_IDENTITY" in confidence:
        flags.append("PATIENT_IDENTITY_UNKNOWN")
    elif "INDEPENDENCE_UNPROVEN" in confidence:
        flags.append("PATIENT_INDEPENDENCE_UNPROVEN")
    elif "CONFIRMED_SAME_PATIENT_RELATIONSHIP" in confidence:
        flags.append("SAME_PATIENT_GROUPING_REQUIRED")

    return "; ".join(flags) if flags else "NO_FLAGS_FROM_SELECTED_FIELDS"

merged["consolidated_review_flags"] = merged.apply(evaluate, axis=1)

# Explicitly preserve safety status. This audit cannot approve training.
merged["consolidated_rights_status"] = "HOLD"
merged["consolidated_training_approval"] = "NO"
merged["dataset_partition"] = "NOT_ASSIGNED"

output = BASE / "final_p1_consolidated_audit.csv"
report = BASE / "final_p1_consolidated_audit_report.txt"

merged.to_csv(output, index=False, encoding="utf-8-sig")

lines = [
    "FINAL P1 CONSOLIDATED AUDIT",
    "=" * 65,
    f"Records audited: {len(merged)}",
    f"Unique source IDs: {merged['source_record_id'].nunique()}",
    "",
    "IMAGE STATUS:",
    merged["image_status"].value_counts(dropna=False).to_string(),
    "",
    "VISUAL DECISIONS:",
    merged["reviewer_visual_decision"].value_counts(
        dropna=False
    ).to_string(),
    "",
    "PATIENT CONFIDENCE:",
    merged["patient_group_confidence"].value_counts(
        dropna=False
    ).to_string(),
    "",
    "ATTRIBUTION VERIFICATION:",
    merged["attribution_verification_status"].value_counts(
        dropna=False
    ).to_string(),
    "",
    "FIGURE CREDIT VERIFICATION:",
    merged["figure_credit_verification_status"].value_counts(
        dropna=False
    ).to_string(),
    "",
    "RIGHTS DECISIONS:",
    merged["consolidated_rights_status"].value_counts().to_string(),
    "",
    "TRAINING APPROVAL:",
    merged["consolidated_training_approval"].value_counts().to_string(),
    "",
    "REVIEW FLAGS BY RECORD:",
]

for _, row in merged.iterrows():
    lines.append(
        f"{row['source_record_id']}: "
        f"{row['consolidated_review_flags']}"
    )

lines.extend([
    "",
    "FINAL SAFETY CHECK",
    "All eight records remain HOLD.",
    "All eight training approvals remain NO.",
    "No dataset partition has been assigned.",
    "This audit does not grant legal or clinical approval.",
])

report.write_text("\n".join(lines), encoding="utf-8")

print("\n".join(lines))
print("\nCSV:", output)
print("REPORT:", report)
print("\nAUDIT BUILD COMPLETE")
