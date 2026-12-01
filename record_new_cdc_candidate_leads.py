
import pandas as pd
from pathlib import Path

records = [
    ["6189", "Vitamin A deficiency", "Clinical photograph",
     "Explicit xerophthalmia / Vitamin A deficiency",
     "PATIENT_OVERLAP_REVIEW_REQUIRED"],
    ["21264", "Vitamin A deficiency", "Clinical photograph",
     "Explicit xerophthalmia / Vitamin A deficiency",
     "PATIENT_OVERLAP_REVIEW_REQUIRED"],
    ["18894", "Vitamin A deficiency", "Clinical photograph",
     "Explicit xerophthalmia / Vitamin A deficiency",
     "PATIENT_OVERLAP_REVIEW_REQUIRED"],
    ["3996", "Vitamin A deficiency", "Clinical photograph",
     "Explicit xerophthalmia / Vitamin A deficiency",
     "PATIENT_OVERLAP_REVIEW_REQUIRED"],
    ["2436", "Vitamin D deficiency", "Clinical photograph",
     "Nutritional rickets",
     "PATIENT_OVERLAP_REVIEW_REQUIRED"],
    ["21272", "Vitamin D deficiency", "Bone histopathology",
     "Rickets growth-plate histopathology",
     "PATIENT_OVERLAP_REVIEW_REQUIRED"],
    ["21273", "Vitamin D deficiency", "Bone histopathology",
     "Osteoid-form rickets",
     "PATIENT_OVERLAP_REVIEW_REQUIRED"],
    ["21274", "Vitamin D deficiency", "X-ray",
     "Serial knee X-rays in rickets",
     "PATIENT_OVERLAP_REVIEW_REQUIRED"],
    ["21275", "Vitamin D deficiency", "Bone histopathology",
     "Bone mineralization after rickets treatment",
     "PATIENT_OVERLAP_REVIEW_REQUIRED"],
    ["21276", "Vitamin D deficiency", "Bone histopathology",
     "Osteomalacia due to Vitamin D deficiency",
     "PATIENT_OVERLAP_REVIEW_REQUIRED"],
]

columns = [
    "phil_id", "target_class", "modality",
    "source_evidence", "patient_review",
    "source_url", "rights_status", "training_approved"
]

df = pd.DataFrame(records, columns=columns[:5])
df["source_url"] = df["phil_id"].apply(
    lambda x: f"https://wwwn.cdc.gov/PHIL/Details.aspx?pid={x}"
)
df["rights_status"] = "CDC_PAGE_REVIEWED; VERIFY_INDIVIDUAL_RECORD"
df["training_approved"] = "No"

out = Path("research/metrics/new_cdc_candidate_leads.csv")
out.parent.mkdir(parents=True, exist_ok=True)
df.to_csv(out, index=False, encoding="utf-8-sig")

print("NEW CDC CANDIDATE LEADS CREATED")
print("Candidate records:", len(df))
print("Vitamin A:", (df["target_class"] == "Vitamin A deficiency").sum())
print("Vitamin D:", (df["target_class"] == "Vitamin D deficiency").sum())
print("Training approved:", (df["training_approved"] == "Yes").sum())
print("\n", df.to_string(index=False))
print("\nSaved:", out)
