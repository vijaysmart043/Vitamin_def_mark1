from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent
METRICS = ROOT / "research" / "metrics"

PATIENT_FILE = METRICS / "patient_level_split_register.csv"
FINAL_FILE = METRICS / "final_record_adjudication_register_admin_reconciled.csv"
ZINC_FILE = METRICS / "zinc_admin_review_reconciliation.csv"

OUTPUT_FILE = METRICS / "final_record_adjudication_register_refreshed.csv"
TEMP_FILE = METRICS / "final_record_adjudication_register_refreshed_temporary.csv"

KEYS = ["source_family", "source_record_id"]

IMAGE_FIELDS = [
    "canonical_path",
    "sha256",
    "physical_file_verified",
    "sha256_matches",
    "final_image_status",
]

ADMIN_FIELDS = [
    "admin_database_id",
    "admin_clinical_decision",
    "admin_clinical_rationale",
    "admin_rights_decision",
    "admin_rights_rationale",
    "admin_verified_licence",
    "admin_rights_evidence_reference",
    "admin_patient_group",
    "admin_patient_group_reviewed",
    "admin_review_status",
    "admin_reviewed_at",
    "admin_reviewer",
    "admin_training_approved",
]

REQUIRED_FINAL_FIELDS = IMAGE_FIELDS + ADMIN_FIELDS + [
    "outstanding_review_items"
]

EXPECTED_ZINC_IDS = {
    "PMC7260157_FIG1",
    "PMC3519260_FIG1",
    "PMC3519260_FIG2",
    "PMC11979562_FIG1",
    "PMC11979562_FIG2",
}


def load_csv(path):
    if not path.exists():
        raise FileNotFoundError(f"Required input missing: {path}")

    return pd.read_csv(path, dtype=str, keep_default_na=False)


def validate_keys(name, df):
    missing = [column for column in KEYS if column not in df.columns]

    if missing:
        raise ValueError(f"{name}: missing key columns: {missing}")

    if (df[KEYS] == "").any().any():
        raise ValueError(f"{name}: blank source key detected.")

    duplicates = df[df.duplicated(KEYS, keep=False)]

    if not duplicates.empty:
        raise ValueError(
            f"{name}: duplicate source keys detected:\n"
            + duplicates[KEYS].to_string(index=False)
        )


def require_columns(name, df, columns):
    missing = [column for column in columns if column not in df.columns]

    if missing:
        raise ValueError(f"{name}: required columns missing: {missing}")


def compare_key_sets(patient, final):
    patient_keys = set(map(tuple, patient[KEYS].to_numpy()))
    final_keys = set(map(tuple, final[KEYS].to_numpy()))

    missing_final = patient_keys - final_keys
    missing_patient = final_keys - patient_keys

    if missing_final or missing_patient:
        raise ValueError(
            "Source-key mismatch.\n"
            f"Missing from final register: {sorted(missing_final)}\n"
            f"Missing from patient register: {sorted(missing_patient)}"
        )


def compare_shared_fields(patient, final):
    """
    Verify important shared values before using the latest patient
    register as the refreshed base.
    """
    # Patient identity and confidence fields may legitimately change
    # when newer patient-level adjudication is completed.
    # The latest patient register is authoritative for those fields.
    # Compare only the safety-critical training controls here.
    fields = [
        "training_approval_final",
        "dataset_partition",
    ]

    common = [field for field in fields
              if field in patient.columns and field in final.columns]

    merged = patient[KEYS + common].merge(
        final[KEYS + common],
        on=KEYS,
        how="inner",
        suffixes=("_patient", "_final"),
        validate="one_to_one",
    )

    for field in common:
        left = merged[f"{field}_patient"].fillna("")
        right = merged[f"{field}_final"].fillna("")

        mismatch = merged[left != right]

        if not mismatch.empty:
            raise ValueError(
                f"Shared field mismatch: {field}\n"
                + mismatch[
                    KEYS + [f"{field}_patient", f"{field}_final"]
                ].to_string(index=False)
            )


def verify_zinc_reviews(result, zinc):
    """
    Cross-check all five Europe PMC administrator reviews against
    the reconciled final register and current patient-group assignments.
    """
    if len(zinc) != 5:
        raise ValueError(
            f"Expected exactly 5 Zinc review exports; found {len(zinc)}."
        )

    zinc = zinc.copy()

    # Convert composite image_id into the original source_record_id.
    prefix = "Europe PMC-"

    if not zinc["image_id"].str.startswith(prefix).all():
        raise ValueError("Unexpected Zinc image_id format.")

    zinc["source_family"] = "Europe PMC"
    zinc["source_record_id"] = zinc["image_id"].str[len(prefix):]

    validate_keys("Zinc administrator export", zinc)

    if set(zinc["source_record_id"]) != EXPECTED_ZINC_IDS:
        raise ValueError("Zinc review identifiers do not match expected records.")

    if zinc.duplicated(KEYS).any():
        raise ValueError("Duplicate Zinc administrator review keys.")

    current = result[result["source_family"] == "Europe PMC"].copy()

    if len(current) != 5:
        raise ValueError(
            f"Expected 5 Europe PMC records in refreshed register; found {len(current)}."
        )

    current_ids = set(current["source_record_id"])

    if current_ids != EXPECTED_ZINC_IDS:
        raise ValueError("Europe PMC records do not match expected Zinc records.")

    merged = current.merge(
        zinc,
        on=KEYS,
        how="left",
        validate="one_to_one",
        suffixes=("", "_export"),
        indicator=True,
    )

    if not (merged["_merge"] == "both").all():
        raise ValueError("One or more Zinc administrator reviews did not match.")

    for field in ["clinical_decision", "rights_decision"]:
        if not (merged[field] == "ACCEPTED").all():
            raise ValueError(
                f"Zinc administrator {field} check failed."
            )

    if not (merged["admin_clinical_decision"] == "ACCEPTED").all():
        raise ValueError("Final-register clinical decisions are inconsistent.")

    if not (merged["admin_rights_decision"] == "ACCEPTED").all():
        raise ValueError("Final-register rights decisions are inconsistent.")

    if not (merged["patient_group"] == merged["source_patient_group"]).all():
        raise ValueError("Zinc patient group differs from current patient register.")

    if not (merged["patient_group"] == merged["admin_patient_group"]).all():
        raise ValueError("Zinc patient group differs from administrator review.")

    if not (merged["admin_patient_group_reviewed"].str.lower() == "true").all():
        raise ValueError("Zinc patient-group review is not confirmed for all records.")

    if not (merged["training_approved_export"].astype(str).str.strip().str.lower() == "false").all():
        raise ValueError("Zinc export contains an unexpected training approval.")

    if not (merged["admin_training_approved"].astype(str).str.strip().str.lower() == "false").all():
        raise ValueError("Zinc final-register training approval is not False.")

    if not (merged["training_approval_final"] == "No").all():
        raise ValueError("Zinc training_approval_final safety check failed.")

    if not (merged["dataset_partition"] == "NOT_ASSIGNED").all():
        raise ValueError("Zinc dataset partition safety check failed.")

    print("\nZINC ADMINISTRATOR RECONCILIATION")
    print("Matched reviews:", len(merged))
    print("Clinical decisions:", merged["admin_clinical_decision"].value_counts().to_dict())
    print("Rights decisions:", merged["admin_rights_decision"].value_counts().to_dict())
    print("Patient groups:", merged["admin_patient_group"].value_counts().to_dict())
    print("Patient-group verification: PASS")
    print("Training approvals granted: 0")


def main():
    if OUTPUT_FILE.exists():
        raise FileExistsError(
            f"Output already exists; refusing to overwrite: {OUTPUT_FILE}"
        )

    if TEMP_FILE.exists():
        raise FileExistsError(
            f"Temporary output already exists; inspect it before proceeding: {TEMP_FILE}"
        )

    patient = load_csv(PATIENT_FILE)
    final = load_csv(FINAL_FILE)
    zinc = load_csv(ZINC_FILE)

    for name, frame in [
        ("Latest patient register", patient),
        ("Existing admin-reconciled register", final),
    ]:
        validate_keys(name, frame)

    require_columns("Latest patient register", patient, [
        "source_patient_group",
        "patient_group_confidence",
        "training_approval_final",
        "dataset_partition",
        "final_training_decision",
    ])

    require_columns("Existing final register", final, REQUIRED_FINAL_FIELDS)

    require_columns("Zinc export", zinc, [
        "image_id",
        "patient_group",
        "training_approved",
        "clinical_decision",
        "rights_decision",
    ])

    compare_key_sets(patient, final)
    compare_shared_fields(patient, final)

    # Use the latest patient-level register as the authoritative base.
    result = patient.copy()

    # Append final-register fields that are not already represented
    # in the latest patient-level register.
    additional_columns = [
        column for column in final.columns
        if column not in patient.columns and column not in KEYS
    ]

    result = result.merge(
        final[KEYS + additional_columns],
        on=KEYS,
        how="left",
        validate="one_to_one",
        indicator=True,
    )

    if not (result["_merge"] == "both").all():
        raise ValueError("Final metadata merge is incomplete.")

    result = result.drop(columns=["_merge"])

    require_columns("Refreshed register", result, REQUIRED_FINAL_FIELDS)

    # Preserve image-verification metadata; do not re-download images.
    if len(result) != 59:
        raise ValueError(f"Expected 59 records; found {len(result)}.")

    if result.duplicated(KEYS).any():
        raise ValueError("Duplicate records detected after merge.")

    if not (result["training_approval_final"] == "No").all():
        raise ValueError("Training approval safety check failed.")

    if not (result["dataset_partition"] == "NOT_ASSIGNED").all():
        raise ValueError("Dataset partition safety check failed.")

    if not (result["admin_training_approved"].replace("", "False").str.lower() != "true").all():
        raise ValueError("Unexpected administrator training approval detected.")

    # Check that the image integrity fields were carried forward.
    verified = result["physical_file_verified"].value_counts().to_dict()
    image_status = result["final_image_status"].value_counts().to_dict()

    if verified.get("Yes", 0) != 53 or verified.get("No", 0) != 6:
        raise ValueError(
            f"Image verification counts changed unexpectedly: {verified}"
        )

    if image_status.get("IMAGE_VERIFIED", 0) != 53:
        raise ValueError(
            f"Unexpected verified-image status distribution: {image_status}"
        )

    verify_zinc_reviews(result, zinc)

    # Final validation before writing.
    if result[KEYS].drop_duplicates().shape[0] != 59:
        raise ValueError("Final unique source-key count is not 59.")

    result.to_csv(TEMP_FILE, index=False, encoding="utf-8-sig")

    # Verify the written file before moving it to its final new name.
    written = pd.read_csv(TEMP_FILE, dtype=str, keep_default_na=False)

    if len(written) != 59 or written.duplicated(KEYS).any():
        raise ValueError("Temporary output failed post-write validation.")

    if not (written["training_approval_final"] == "No").all():
        raise ValueError("Temporary output contains an unexpected approval.")

    if not (written["dataset_partition"] == "NOT_ASSIGNED").all():
        raise ValueError("Temporary output contains an assigned partition.")

    TEMP_FILE.replace(OUTPUT_FILE)

    print("\n========== REFRESHED FINAL ADJUDICATION REGISTER ==========")
    print("Records:", len(result))
    print("Unique source records:", result[KEYS].drop_duplicates().shape[0])

    print("\nIMAGE VERIFICATION:")
    print(result["physical_file_verified"].value_counts().to_string())

    print("\nIMAGE STATUS:")
    print(result["final_image_status"].value_counts().to_string())

    print("\nTRAINING APPROVAL:")
    print(result["training_approval_final"].value_counts().to_string())

    print("\nDATASET PARTITION:")
    print(result["dataset_partition"].value_counts().to_string())

    print("\nADMINISTRATOR REVIEW STATUS:")
    print(result["admin_review_status"].value_counts().to_string())

    print("\nOUTPUT:", OUTPUT_FILE)
    print("Original final register overwritten: NO")
    print("Original research registers modified: NO")
    print("SQLite database modified: NO")
    print("Training approvals granted: 0")
    print("Dataset partitions assigned: 0")
    print("===========================================================")


if __name__ == "__main__":
    main()
