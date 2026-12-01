
import csv
from pathlib import Path


ROOT = Path(__file__).resolve().parent
METRICS = ROOT / "research" / "metrics"

FINAL_REGISTER = METRICS / "final_record_adjudication_register.csv"
ADMIN_EXPORT = METRICS / "zinc_admin_review_reconciliation.csv"

OUTPUT = METRICS / "final_record_adjudication_register_with_zinc_admin_reviews.csv"

EXPECTED = {
    "PMC7260157_FIG1": (
        "ZINC_PATIENT_7260157",
        "SINGLE_CASE_RECORDED_INDEPENDENCE_UNPROVEN",
    ),
    "PMC3519260_FIG1": (
        "ZINC_PATIENT_3519260",
        "CONFIRMED_SAME_PATIENT_RELATIONSHIP",
    ),
    "PMC3519260_FIG2": (
        "ZINC_PATIENT_3519260",
        "CONFIRMED_SAME_PATIENT_RELATIONSHIP",
    ),
    "PMC11979562_FIG1": (
        "ZINC_PATIENT_11979562",
        "CONFIRMED_SAME_PATIENT_RELATIONSHIP",
    ),
    "PMC11979562_FIG2": (
        "ZINC_PATIENT_11979562",
        "CONFIRMED_SAME_PATIENT_RELATIONSHIP",
    ),
}

ADMIN_FIELDS = [
    "admin_database_id",
    "admin_clinical_decision",
    "admin_clinical_rationale",
    "admin_rights_decision",
    "admin_rights_rationale",
    "admin_verified_licence",
    "admin_rights_evidence_reference",
    "admin_patient_group_reviewed",
    "admin_review_status",
    "admin_reviewed_at",
    "admin_reviewer",
    "admin_training_approved",
]


def read_csv(path):
    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        return list(csv.DictReader(handle))


def main():
    final_rows = read_csv(FINAL_REGISTER)
    admin_rows = read_csv(ADMIN_EXPORT)

    if len(admin_rows) != 5:
        raise ValueError(
            f"Expected 5 administrator records; found {len(admin_rows)}"
        )

    final_by_id = {}

    for row in final_rows:
        source_id = row.get("source_record_id", "").strip()

        if source_id in final_by_id:
            raise ValueError(f"Duplicate final-register source ID: {source_id}")

        final_by_id[source_id] = row

    admin_by_id = {}

    for row in admin_rows:
        image_id = row.get("image_id", "").strip()
        prefix = "Europe PMC-"

        if not image_id.startswith(prefix):
            raise ValueError(f"Unexpected administrator image ID: {image_id}")

        source_id = image_id[len(prefix):]

        if source_id in admin_by_id:
            raise ValueError(f"Duplicate administrator record: {source_id}")

        admin_by_id[source_id] = row

    if set(admin_by_id) != set(EXPECTED):
        raise ValueError(
            "Administrator source IDs do not match the five expected Zinc records."
        )

    output_rows = []
    matched = 0

    for source_id, admin in admin_by_id.items():
        if source_id not in final_by_id:
            raise ValueError(f"No final-register match for {source_id}")

        final = final_by_id[source_id]

        expected_group, expected_confidence = EXPECTED[source_id]

        if final.get("source_family") != "Europe PMC":
            raise ValueError(f"Wrong source family for {source_id}")

        if final.get("target_class") != "Zinc deficiency":
            raise ValueError(f"Unexpected target class for {source_id}")

        if final.get("source_patient_group") != expected_group:
            raise ValueError(f"Patient-group mismatch for {source_id}")

        if final.get("patient_group_confidence") != expected_confidence:
            raise ValueError(f"Patient-confidence mismatch for {source_id}")

        if admin.get("patient_group") != expected_group:
            raise ValueError(f"Administrator patient-group mismatch for {source_id}")

        if str(admin.get("patient_group_reviewed", "")).lower() != "true":
            raise ValueError(f"Patient-group review not confirmed for {source_id}")

        if admin.get("clinical_decision") != "ACCEPTED":
            raise ValueError(f"Clinical decision is not ACCEPTED for {source_id}")

        if admin.get("rights_decision") != "ACCEPTED":
            raise ValueError(f"Rights decision is not ACCEPTED for {source_id}")

        if str(admin.get("training_approved", "")).lower() != "false":
            raise ValueError(f"Unexpected training approval for {source_id}")

        if final.get("training_approval_final") != "No":
            raise ValueError(
                f"Final register training approval is not No for {source_id}"
            )

        if final.get("dataset_partition") != "NOT_ASSIGNED":
            raise ValueError(
                f"Dataset partition is not NOT_ASSIGNED for {source_id}"
            )

        final.update({
            "admin_database_id": admin.get("database_id", ""),
            "admin_clinical_decision": admin.get("clinical_decision", ""),
            "admin_clinical_rationale": admin.get("clinical_rationale", ""),
            "admin_rights_decision": admin.get("rights_decision", ""),
            "admin_rights_rationale": admin.get("rights_rationale", ""),
            "admin_verified_licence": admin.get("verified_licence", ""),
            "admin_rights_evidence_reference": admin.get(
                "rights_evidence_reference", ""
            ),
            "admin_patient_group_reviewed": admin.get(
                "patient_group_reviewed", ""
            ),
            "admin_review_status": admin.get("review_status", ""),
            "admin_reviewed_at": admin.get("reviewed_at", ""),
            "admin_reviewer": admin.get("reviewer", ""),
            "admin_training_approved": admin.get("training_approved", ""),
        })

        matched += 1

    if matched != 5:
        raise ValueError(f"Expected 5 matched records; got {matched}")

    original_fields = list(final_rows[0].keys())

    for field in ADMIN_FIELDS:
        if field not in original_fields:
            original_fields.append(field)

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)

    with OUTPUT.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=original_fields,
            extrasaction="raise",
        )
        writer.writeheader()
        writer.writerows(final_rows)

    print("ZINC ADMIN REVIEW RECONCILIATION")
    print("=" * 68)
    print(f"Original final-register records: {len(final_rows)}")
    print(f"Administrator records: {len(admin_rows)}")
    print(f"Successfully reconciled: {matched}")
    print(f"Output: {OUTPUT}")

    print("\nRECONCILED ZINC RECORDS")

    for source_id in sorted(EXPECTED):
        row = final_by_id[source_id]
        print(
            f"{source_id} | "
            f"Clinical={row['admin_clinical_decision']} | "
            f"Rights={row['admin_rights_decision']} | "
            f"Patient={row['source_patient_group']} | "
            f"Confidence={row['patient_group_confidence']} | "
            f"Training={row['admin_training_approved']} | "
            f"Partition={row['dataset_partition']}"
        )

    print("\nSAFETY VALIDATION")
    print("Original candidate labels preserved: YES")
    print("Original patient-confidence fields preserved: YES")
    print("Final training approvals changed: NO")
    print("Dataset partitions assigned: NO")
    print("Original final register overwritten: NO")
    print("SQLite database modified: NO")


if __name__ == "__main__":
    main()
