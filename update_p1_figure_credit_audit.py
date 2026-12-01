
from pathlib import Path
import pandas as pd

FILE = Path(
    "research/metrics/p1_manual_reviewer_register.csv"
)

BACKUP = FILE.with_name(
    "p1_manual_reviewer_register_before_figure_credit_audit.csv"
)

df = pd.read_csv(FILE, dtype=str).fillna("")

updates = {
    "PMC7260157_FIG1": {
        "status": "NO_SEPARATE_CREDIT_LINE_IDENTIFIED; "
                  "THIRD_PARTY_RIGHTS_NOT_CONCLUSIVELY_RULED_OUT",
        "conditions": "CC BY 4.0; attribution required; "
                      "commercial reuse and adaptations permitted",
        "notes": "Article caption identifies initial and post-treatment "
                 "facial findings. No separate third-party credit line "
                 "identified in the accessible caption. Confirm image "
                 "ownership or publisher terms before final approval."
    },
    "PMC3519260_FIG1": {
        "status": "NO_SEPARATE_CREDIT_LINE_IDENTIFIED; "
                  "THIRD_PARTY_RIGHTS_NOT_CONCLUSIVELY_RULED_OUT",
        "conditions": "CC BY-NC-SA 3.0; noncommercial use; "
                      "ShareAlike applies to adaptations",
        "notes": "Figure 1 caption describes perioral and perigenital "
                 "lesions. No separate figure credit line identified. "
                 "Keep paired with Figure 2. Confirm figure rights "
                 "before final approval."
    },
    "PMC3519260_FIG2": {
        "status": "NO_SEPARATE_CREDIT_LINE_IDENTIFIED; "
                  "THIRD_PARTY_RIGHTS_NOT_CONCLUSIVELY_RULED_OUT",
        "conditions": "CC BY-NC-SA 3.0; noncommercial use; "
                      "ShareAlike applies to adaptations",
        "notes": "Figure 2 caption describes clearance after zinc "
                 "therapy. Same patient as Figure 1. Confirm figure "
                 "rights before final approval."
    },
    "PMC11979562_FIG1": {
        "status": "NO_SEPARATE_CREDIT_LINE_IDENTIFIED; "
                  "THIRD_PARTY_RIGHTS_NOT_CONCLUSIVELY_RULED_OUT",
        "conditions": "CC BY-NC 4.0; noncommercial use; "
                      "attribution required",
        "notes": "Figure 1 shows initial clinical presentation. "
                 "No separate figure credit line identified. Keep "
                 "paired with Figure 2. Confirm figure rights "
                 "before final approval."
    },
    "PMC11979562_FIG2": {
        "status": "NO_SEPARATE_CREDIT_LINE_IDENTIFIED; "
                  "THIRD_PARTY_RIGHTS_NOT_CONCLUSIVELY_RULED_OUT",
        "conditions": "CC BY-NC 4.0; noncommercial use; "
                      "attribution required",
        "notes": "Figure 2 shows improvement after zinc substitution. "
                 "Same infant as Figure 1. Confirm figure rights "
                 "before final approval."
    }
}

if not FILE.exists():
    raise FileNotFoundError(FILE)

if df["source_record_id"].duplicated().any():
    raise ValueError("Duplicate source IDs found.")

if not BACKUP.exists():
    df.to_csv(BACKUP, index=False, encoding="utf-8-sig")

for column in [
    "source_audit_figure_credit_status",
    "source_audit_licence_conditions",
    "source_audit_figure_credit_notes"
]:
    if column not in df.columns:
        df[column] = ""

for source_id, values in updates.items():
    mask = df["source_record_id"] == source_id

    if mask.sum() != 1:
        raise ValueError(
            f"Expected exactly one record for {source_id}"
        )

    df.loc[mask, "source_audit_figure_credit_status"] = (
        values["status"]
    )
    df.loc[mask, "source_audit_licence_conditions"] = (
        values["conditions"]
    )
    df.loc[mask, "source_audit_figure_credit_notes"] = (
        values["notes"]
    )

# Do not alter manual review or approval decisions.
if not (df["reviewer_final_decision"] == "HOLD").all():
    raise ValueError("Unexpected reviewer decision.")

if not (df["training_approval"] == "NO").all():
    raise ValueError("Unexpected training approval.")

df.to_csv(FILE, index=False, encoding="utf-8-sig")

print("\n========== FIGURE CREDIT AUDIT UPDATE ==========")
print("Zinc records updated:", len(updates))

for source_id, values in updates.items():
    print(source_id, "|", values["conditions"])

print("\nMANUAL REVIEW DECISIONS:")
print(df["reviewer_final_decision"].value_counts().to_dict())

print("\nTRAINING APPROVAL:")
print(df["training_approval"].value_counts().to_dict())

print("\nFIGURE CREDIT AUDIT UPDATE COMPLETED")

