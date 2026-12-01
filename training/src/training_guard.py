from pathlib import Path
import pandas as pd
import json

ROOT = Path(__file__).resolve().parents[2]

SOURCE = ROOT / "research/metrics/final_record_adjudication_register_reconciled_v1.csv"
AUDIT = ROOT / "research/metrics/dataset_eligibility_audit_v1.csv"
CONFIG = ROOT / "training/config/model_config.json"


def check_training_authorization():
    failures = []

    for path in (SOURCE, AUDIT, CONFIG):
        if not path.is_file():
            failures.append(f"REQUIRED_FILE_MISSING: {path.name}")

    if failures:
        return False, failures

    source = pd.read_csv(SOURCE, dtype=str).fillna("")
    audit = pd.read_csv(AUDIT, dtype=str).fillna("")

    with CONFIG.open("r", encoding="utf-8") as file:
        config = json.load(file)

    keys = ["source_family", "source_record_id"]

    if source[keys].duplicated().any():
        failures.append("SOURCE_DUPLICATE_KEYS")

    if audit[keys].duplicated().any():
        failures.append("AUDIT_DUPLICATE_KEYS")

    if set(map(tuple, source[keys].values)) != set(
        map(tuple, audit[keys].values)
    ):
        failures.append("SOURCE_AUDIT_KEY_MISMATCH")

    if not (source["training_approval_final"] == "Yes").all():
        failures.append("FINAL_TRAINING_APPROVAL_INCOMPLETE")

    if not (source["admin_training_approved"].str.lower() == "true").all():
        failures.append("ADMIN_TRAINING_APPROVAL_INCOMPLETE")

    if not (source["dataset_partition"] != "NOT_ASSIGNED").all():
        failures.append("DATASET_PARTITIONS_INCOMPLETE")

    if not (audit["eligibility_status"] == "ELIGIBLE_FOR_SPLIT_REVIEW_NOT_TRAINING").all():
        failures.append("AUDIT_CONTAINS_INELIGIBLE_RECORDS")

    if not (audit["blocker_count"].astype(int) == 0).all():
        failures.append("AUDIT_BLOCKERS_REMAIN")

    if audit["exclusion_reasons"].str.strip().ne("").any():
        failures.append("EXCLUSION_FLAGS_REMAIN")

    if config.get("training_status") != "APPROVED":
        failures.append("CONFIGURATION_TRAINING_STATUS_NOT_APPROVED")

    if config.get("data_governance", {}).get("allow_unapproved_records") is not False:
        failures.append("UNAPPROVED_RECORD_POLICY_NOT_FAIL_CLOSED")

    return len(failures) == 0, failures


def require_training_authorization():
    authorized, failures = check_training_authorization()

    if not authorized:
        message = [
            "TRAINING BLOCKED — DATASET AUTHORIZATION REQUIREMENTS NOT MET",
            *[f"- {failure}" for failure in failures],
            "No images should be loaded and no model should be trained."
        ]
        raise RuntimeError("\n".join(message))


if __name__ == "__main__":
    authorized, failures = check_training_authorization()

    print("===== TRAINING AUTHORIZATION GUARD =====")
    print("Authorization:", "GRANTED" if authorized else "BLOCKED")

    for failure in failures:
        print("BLOCKER:", failure)

    print("Images loaded: NO")
    print("Models initialized: NO")
    print("Training started: NO")

    if authorized:
        print("GUARD RESULT: PASS")
    else:
        print("GUARD RESULT: BLOCKED AS EXPECTED")
