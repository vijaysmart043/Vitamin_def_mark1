
import pandas as pd
from pathlib import Path

path = Path("research/metrics/new_cdc_candidate_leads.csv")
df = pd.read_csv(path, dtype=str).fillna("")

required = {"phil_id", "target_class", "modality"}
if not required.issubset(df.columns):
    raise ValueError("Candidate register has unexpected columns.")

updates = {
    "6189": (
        "Explicit Vitamin A deficiency and xerophthalmia caption.",
        "PATIENT_IDENTITY_UNCONFIRMED"
    ),
    "21264": (
        "Explicit Vitamin A deficiency and xerophthalmia caption.",
        "PATIENT_IDENTITY_UNCONFIRMED"
    ),
    "18894": (
        "Explicit Vitamin A deficiency and xerophthalmia caption.",
        "PATIENT_IDENTITY_UNCONFIRMED"
    ),
    "3996": (
        "Explicit Vitamin A deficiency and xerophthalmia caption.",
        "PATIENT_IDENTITY_UNCONFIRMED"
    ),
    "2436": (
        "Nutritional rickets explicitly attributed to Vitamin D deficiency.",
        "COMPARE_WITH_PHIL_2435_PATIENT_IDENTITY_UNKNOWN"
    ),
    "21271": (
        "Rickets growth-plate histopathology; early lesion.",
        "POSSIBLE_RELATED_RICKETS_IMAGE_SERIES"
    ),
    "21272": (
        "Rickets growth-plate histopathology.",
        "POSSIBLE_RELATED_RICKETS_IMAGE_SERIES"
    ),
    "21273": (
        "Rickets osteoid-form histopathology.",
        "POSSIBLE_RELATED_RICKETS_IMAGE_SERIES"
    ),
    "21274": (
        "Three chronological X-ray views of the same patient's right knee.",
        "ONE_PATIENT_THREE_SERIAL_VIEWS"
    ),
    "21275": (
        "Bone histopathology after treatment for rickets.",
        "POSSIBLE_RELATED_RICKETS_IMAGE_SERIES"
    ),
    "21276": (
        "Adult osteomalacia attributed to Vitamin D deficiency.",
        "SEPARATE_ADULT_CASE_IDENTITY_UNCONFIRMED"
    ),
}

for column in ["patient_review", "source_evidence", "source_url",
               "rights_status", "training_approved"]:
    if column not in df.columns:
        df[column] = ""

for phil_id, (evidence, patient_note) in updates.items():
    mask = df["phil_id"].astype(str) == phil_id
    if mask.any():
        df.loc[mask, "source_evidence"] = evidence
        df.loc[mask, "patient_review"] = patient_note

# Add PHIL 21271 if not already present.
if not (df["phil_id"].astype(str) == "21271").any():
    new = {
        "phil_id": "21271",
        "target_class": "Vitamin D deficiency",
        "modality": "Bone histopathology",
        "source_evidence": updates["21271"][0],
        "patient_review": updates["21271"][1],
        "source_url": "https://wwwn.cdc.gov/PHIL/Details.aspx?pid=21271",
        "rights_status": "CDC_PAGE_REVIEWED; VERIFY_INDIVIDUAL_RECORD",
        "training_approved": "No",
    }
    df = pd.concat([df, pd.DataFrame([new])], ignore_index=True)

df["training_approved"] = "No"
df.to_csv(path, index=False, encoding="utf-8-sig")

print("REFINED CDC CANDIDATE REGISTER")
print("Total candidate records:", len(df))
print("Vitamin A records:", (df["target_class"] == "Vitamin A deficiency").sum())
print("Vitamin D records:", (df["target_class"] == "Vitamin D deficiency").sum())
print("Training approved:", (df["training_approved"] == "Yes").sum())
print("\nPATIENT REVIEW:")
print(df[["phil_id", "target_class", "patient_review"]].to_string(index=False))
print("\nSaved:", path)
