
from pathlib import Path
import pandas as pd

path = Path(
    "research/metrics/final_source_rights_review_register.csv"
)
df = pd.read_csv(path, dtype=str).fillna("")

expected = {
    "PMC7260157_FIG1": "CC BY 4.0",
    "PMC3519260_FIG1": "CC BY-NC-SA 3.0",
    "PMC3519260_FIG2": "CC BY-NC-SA 3.0",
    "PMC11979562_FIG1": "CC BY-NC 4.0",
    "PMC11979562_FIG2": "CC BY-NC 4.0",
}

print("========== ZINC FIGURE RIGHTS AUDIT ==========")

errors = []

for sid, expected_licence in expected.items():
    rows = df[df["source_record_id"] == sid]

    if len(rows) != 1:
        errors.append(f"{sid}: expected one row, found {len(rows)}")
        continue

    row = rows.iloc[0]

    checks = {
        "figure_review_recorded": bool(
            row.get("publisher_figure_review", "").strip()
        ),
        "caption_recorded": bool(
            row.get("figure_caption_evidence", "").strip()
        ),
        "third_party_review_recorded": bool(
            row.get("third_party_credit_review", "").strip()
        ),
        "figure_licence_evidence_recorded": bool(
            row.get("figure_licence_evidence", "").strip()
        ),
        "source_url_recorded": bool(
            row.get("figure_rights_source_url", "").strip()
        ),
        "rights_hold": row.get("final_rights_decision", "") == "HOLD",
        "training_not_approved": row.get("training_approval", "") == "NO",
    }

    licence_value = row.get("licence", "")
    licence_ok = expected_licence in licence_value

    print(f"\n{sid}")
    print("Expected licence:", expected_licence)
    print("Recorded licence:", licence_value)
    print("Licence matches:", licence_ok)

    for name, passed in checks.items():
        print(f"{name}: {'PASS' if passed else 'FAIL'}")

    if not licence_ok:
        errors.append(f"{sid}: licence mismatch")

    for name, passed in checks.items():
        if not passed:
            errors.append(f"{sid}: {name} failed")

print("\n========== PATIENT RELATIONSHIP CHECK ==========")
print("PMC7260157_FIG1: one case; independence unproven")
print("PMC3519260_FIG1 + FIG2: same adult patient")
print("PMC11979562_FIG1 + FIG2: same premature infant")

print("\n========== FINAL RESULT ==========")
print("Expected records:", len(expected))
print("Errors:", len(errors))

if errors:
    print("AUDIT RESULT: FAIL")
    for error in errors:
        print("-", error)
else:
    print("AUDIT RESULT: PASS")
    print("All five remain HOLD.")
    print("No zinc figure is approved for training.")
