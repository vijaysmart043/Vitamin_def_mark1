
from pathlib import Path
import pandas as pd

base = Path("research/metrics")

rights = pd.read_csv(
    base / "final_source_rights_review_register.csv",
    dtype=str
).fillna("")

attr = pd.read_csv(
    base / "academic_attribution_checklist.csv",
    dtype=str
).fillna("")

expected = ["1701", "2435", "20259"]
errors = []

for label, df in [("RIGHTS", rights), ("ATTRIBUTION", attr)]:
    if df["source_record_id"].duplicated().any():
        errors.append(f"{label}: duplicate source IDs")

    for sid in expected:
        if (df["source_record_id"] == sid).sum() != 1:
            errors.append(f"{label}: incorrect row count for {sid}")

print("========== CDC P1 PAGE AUDIT ==========")

for sid in expected:
    r = rights[rights["source_record_id"] == sid].iloc[0]
    a = attr[attr["source_record_id"] == sid].iloc[0]

    checks = {
        "individual_page_reviewed":
            r["publisher_figure_review"]
            == "INDIVIDUAL_CDC_PHIL_SOURCE_PAGE_REVIEWED",
        "photo_credit_blank_recorded":
            "PHOTO_CREDIT_FIELD_BLANK" in
            r["third_party_credit_review"],
        "source_url_present":
            bool(r["figure_rights_source_url"].strip()),
        "rights_hold":
            r["final_rights_decision"] == "HOLD",
        "training_no":
            r["training_approval"] == "NO",
        "attribution_pending":
            a["attribution_verification_status"] == "PENDING",
        "figure_credit_pending":
            a["figure_credit_verification_status"] == "PENDING",
    }

    print(f"\nPHIL {sid}")
    for name, passed in checks.items():
        print(name, "PASS" if passed else "FAIL")
        if not passed:
            errors.append(f"{sid}: {name}")

print("\n========== FINAL ==========")
print("Records checked:", len(expected))
print("Errors:", len(errors))

if errors:
    print("AUDIT RESULT: FAIL")
    for error in errors:
        print("-", error)
else:
    print("AUDIT RESULT: PASS")
    print("All CDC records remain HOLD.")
    print("All training approvals remain NO.")
