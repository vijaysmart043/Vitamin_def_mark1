
from pathlib import Path
import pandas as pd

path = Path("research/metrics/academic_attribution_checklist.csv")
df = pd.read_csv(path, dtype=str).fillna("")

mask = df["source_record_id"] == "20259"

if mask.sum() != 1:
    raise ValueError("Expected exactly one PHIL 20259 record.")

backup = path.with_name(
    "academic_attribution_checklist_before_20259_repair.csv"
)
df.to_csv(backup, index=False, encoding="utf-8-sig")

df.loc[mask, "use_conditions"] = (
    "Credit CDC and identify PHIL as the source. "
    "No individual photographer is identified in the separate "
    "Photo Credit field. Link to the PHIL source for electronic use. "
    "Include a disclaimer that CDC does not endorse this project."
)

df.to_csv(path, index=False, encoding="utf-8-sig")

print("PHIL 20259 USE CONDITIONS CORRECTED")
print("Backup:", backup)
print(df.loc[mask, [
    "source_record_id",
    "proposed_attribution_text",
    "use_conditions",
    "attribution_verification_status",
    "figure_credit_verification_status",
    "training_approval"
]].to_string(index=False))
