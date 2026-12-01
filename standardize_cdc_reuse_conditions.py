
from pathlib import Path
import pandas as pd

path = Path("research/metrics/academic_attribution_checklist.csv")
df = pd.read_csv(path, dtype=str).fillna("")

updates = {
    "1701": (
        "Credit CDC and identify PHIL as the source. "
        "Credit the individual photographer if named on the PHIL page. "
        "Link to the PHIL source for electronic use. "
        "Include a clear disclaimer that CDC does not endorse this project."
    ),
    "2435": (
        "Credit CDC and identify PHIL as the source. "
        "Credit the individual photographer if named on the PHIL page. "
        "Link to the PHIL source for electronic use. "
        "Include a clear disclaimer that CDC does not endorse this project."
    ),
}

for source_id, conditions in updates.items():
    mask = df["source_record_id"] == source_id

    if mask.sum() != 1:
        raise ValueError(f"Expected exactly one record for {source_id}")

    df.loc[mask, "use_conditions"] = conditions

backup = path.with_name(
    "academic_attribution_checklist_before_cdc_conditions.csv"
)
df.to_csv(backup, index=False, encoding="utf-8-sig")

# Confirm no approval or verification statuses were changed.
if not (df["training_approval"] == "NO").all():
    raise ValueError("Training approval changed unexpectedly.")

if not (df["attribution_verification_status"] == "PENDING").all():
    raise ValueError("Attribution status changed unexpectedly.")

if not (df["figure_credit_verification_status"] == "PENDING").all():
    raise ValueError("Figure-credit status changed unexpectedly.")

print("CDC REUSE CONDITIONS STANDARDIZED")
print("Updated records:", len(updates))
print("Backup:", backup)
print(df[df["source_record_id"].isin(updates)][
    ["source_record_id", "use_conditions"]
].to_string(index=False))
print("All training approvals remain NO.")
