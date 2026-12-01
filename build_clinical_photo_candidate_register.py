
from pathlib import Path
import pandas as pd

# ============================================================
# CLINICAL PHOTO CANDIDATE REGISTER - REVISED
# ============================================================

INPUT_FILE = Path(
    "research/metrics/final_record_adjudication_register.csv"
)

OUTPUT_FILE = Path(
    "research/metrics/clinical_photo_candidate_register.csv"
)

if not INPUT_FILE.exists():
    raise FileNotFoundError(INPUT_FILE)

df = pd.read_csv(INPUT_FILE, dtype=str).fillna("")

required_columns = [
    "source_record_id",
    "assigned_modality_group",
    "final_image_status",
    "source_patient_group",
    "clinical_proposed_target_class",
    "adjudication_proposed_target",
    "target_class"
]

missing = [
    col for col in required_columns
    if col not in df.columns
]

if missing:
    raise ValueError(
        "Missing columns: " + ", ".join(missing)
    )

# ------------------------------------------------------------
# 1. Select clinical photographs
# ------------------------------------------------------------

clinical = df[
    df["assigned_modality_group"].str.startswith(
        "CLINICAL_PHOTOGRAPH",
        na=False
    )
].copy()

# ------------------------------------------------------------
# 2. Resolve target labels without overwriting source fields
# Priority:
# clinical label -> adjudication label -> source label
# ------------------------------------------------------------

def resolve_target_class(row):

    fields = [
        "clinical_proposed_target_class",
        "adjudication_proposed_target",
        "target_class"
    ]

    for field in fields:
        value = str(row[field]).strip()

        if value:
            return value

    return "UNSPECIFIED"


clinical["effective_target_class"] = clinical.apply(
    resolve_target_class,
    axis=1
)

# ------------------------------------------------------------
# 3. Define exclusions
# ------------------------------------------------------------

COMBINED_OR_MULTILABEL_IDS = {
    "6180",
    "14662"
}

GROUP_LINKED_IDS = {
    "6899"
}

GROUP_PHOTOGRAPH_MODALITIES = {
    "GROUP_PHOTOGRAPH",
    "UNKNOWN_OR_UNRESOLVED"
}


def decide_candidate(row):

    record_id = str(row["source_record_id"]).strip()

    image_status = str(
        row["final_image_status"]
    ).strip()

    modality = str(
        row["assigned_modality_group"]
    ).strip()

    patient_group = str(
        row["source_patient_group"]
    ).strip()

    target = str(
        row["effective_target_class"]
    ).strip()

    # Image availability takes priority.

    if image_status != "IMAGE_VERIFIED":
        return "EXCLUDE_NO_VERIFIED_IMAGE"

    if modality in GROUP_PHOTOGRAPH_MODALITIES:
        return "EXCLUDE_MODALITY"

    if record_id in COMBINED_OR_MULTILABEL_IDS:
        return "EXCLUDE_SINGLE_LABEL_COMBINED_OR_MULTILABEL"

    if record_id in GROUP_LINKED_IDS:
        return "EXCLUDE_GROUP_LINKED_NO_INDEPENDENT_IMAGE"

    if target == "UNSPECIFIED":
        return "HOLD_LABEL_EVIDENCE_REVIEW"

    if ";" in target or " and " in target.lower():
        return "EXCLUDE_SINGLE_LABEL_COMBINED_OR_MULTILABEL"

    if (
        not patient_group
        or patient_group.startswith("UNKNOWN_")
    ):
        return "HOLD_PATIENT_IDENTITY_REVIEW"

    if (
        "GROUP_" in patient_group
        or "POSSIBLE_CASE_" in patient_group
    ):
        return "HOLD_PATIENT_GROUP_REVIEW"

    return "HOLD_FOR_MANUAL_CLINICAL_REVIEW"


clinical["candidate_decision"] = clinical.apply(
    decide_candidate,
    axis=1
)

# ------------------------------------------------------------
# 4. Add review requirements
# ------------------------------------------------------------

REVIEW_REQUIREMENTS = {
    "EXCLUDE_NO_VERIFIED_IMAGE":
        "Obtain and verify image before further review",

    "EXCLUDE_MODALITY":
        "Not suitable for clinical-photo candidate pool",

    "EXCLUDE_SINGLE_LABEL_COMBINED_OR_MULTILABEL":
        "Do not use as a single-label training sample",

    "EXCLUDE_GROUP_LINKED_NO_INDEPENDENT_IMAGE":
        "Linked reference image unavailable",

    "HOLD_LABEL_EVIDENCE_REVIEW":
        "Verify diagnosis and target class",

    "HOLD_PATIENT_IDENTITY_REVIEW":
        "Establish patient identity and independence",

    "HOLD_PATIENT_GROUP_REVIEW":
        "Keep related images in the same patient split",

    "HOLD_FOR_MANUAL_CLINICAL_REVIEW":
        "Verify diagnosis, clinical relevance and provenance"
}

clinical["review_requirement"] = (
    clinical["candidate_decision"]
    .map(REVIEW_REQUIREMENTS)
    .fillna("Manual review required")
)

# ------------------------------------------------------------
# 5. Strict training safeguards
# ------------------------------------------------------------

clinical["training_approval"] = "NO"

clinical["dataset_partition"] = "NOT_ASSIGNED"

# ------------------------------------------------------------
# 6. Save output
# ------------------------------------------------------------

OUTPUT_FILE.parent.mkdir(
    parents=True,
    exist_ok=True
)

clinical.to_csv(
    OUTPUT_FILE,
    index=False,
    encoding="utf-8-sig"
)

# ------------------------------------------------------------
# 7. Audit report
# ------------------------------------------------------------

print("\n========== REVISED CLINICAL PHOTO REGISTER ==========")

print("Total records:", len(clinical))

print("\n========== EFFECTIVE TARGET CLASSES ==========")

print(
    clinical["effective_target_class"]
    .value_counts()
    .to_string()
)

print("\n========== CANDIDATE DECISIONS ==========")

print(
    clinical["candidate_decision"]
    .value_counts()
    .to_string()
)

print("\n========== ZINC LABEL VERIFICATION ==========")

zinc = clinical[
    clinical["source_record_id"].str.startswith("PMC")
]

print(
    zinc[
        [
            "source_record_id",
            "effective_target_class",
            "source_patient_group",
            "final_image_status",
            "candidate_decision"
        ]
    ].to_string(index=False)
)

print("\n========== INTEGRITY CHECKS ==========")

print(
    "Duplicate source IDs:",
    clinical["source_record_id"].duplicated().sum()
)

print(
    "Unspecified target classes:",
    (
        clinical["effective_target_class"]
        == "UNSPECIFIED"
    ).sum()
)

print(
    "Training-approved records:",
    (clinical["training_approval"] == "YES").sum()
)

print(
    "Assigned dataset partitions:",
    (clinical["dataset_partition"] != "NOT_ASSIGNED").sum()
)

print("\nOUTPUT:", OUTPUT_FILE)

print(
    "\nIMPORTANT: This register is for source review. "
    "It does not approve records for model training."
)
