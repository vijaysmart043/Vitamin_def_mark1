
import pandas as pd
from pathlib import Path

path = Path("research/metrics/new_cdc_candidate_leads.csv")
df = pd.read_csv(path, dtype=str).fillna("")

# Separate source-series relationships from patient identity.
for col in ["patient_group_candidate", "source_series_group",
            "patient_review"]:
    if col not in df.columns:
        df[col] = ""

corrections = {
    "6189": (
        "UNCONFIRMED_PHIL_6189",
        "",
        "Independent identity not established; compare image hashes."
    ),
    "21264": (
        "UNCONFIRMED_PHIL_21264",
        "",
        "Independent identity not established; compare image hashes."
    ),
    "18894": (
        "UNCONFIRMED_PHIL_18894",
        "",
        "Independent identity not established; compare image hashes."
    ),
    "3996": (
        "UNCONFIRMED_PHIL_3996",
        "",
        "Independent identity not established; compare image hashes."
    ),
    "2436": (
        "UNCONFIRMED_PHIL_2436",
        "",
        "Compare with PHIL 2435; relationship not established."
    ),
    "21271": (
        "UNKNOWN_PATIENT_21271",
        "EDUCATIONAL_ARTICLE_PMC11408811",
        "Same educational article as other pathology figures; patient identity unconfirmed."
    ),
    "21272": (
        "UNKNOWN_PATIENT_21272",
        "EDUCATIONAL_ARTICLE_PMC11408811",
        "Same educational article as other pathology figures; patient identity unconfirmed."
    ),
    "21273": (
        "UNKNOWN_PATIENT_21273",
        "EDUCATIONAL_ARTICLE_PMC11408811",
        "Same educational article as other pathology figures; patient identity unconfirmed."
    ),
    "21275": (
        "UNKNOWN_PATIENT_21275",
        "EDUCATIONAL_ARTICLE_PMC11408811",
        "Same educational article as other pathology figures; patient identity unconfirmed."
    ),
    "21274": (
        "ONE_PATIENT_PHIL_21274",
        "",
        "Three serial X-ray views of one patient's right knee."
    ),
    "21276": (
        "UNCONFIRMED_ADULT_CASE_21276",
        "",
        "Adult osteomalacia case; independence from other records unverified."
    ),
}

for phil_id, values in corrections.items():
    mask = df["phil_id"].astype(str) == phil_id
    if not mask.any():
        print("WARNING: missing PHIL ID", phil_id)
        continue

    patient_group, series_group, review = values
    df.loc[mask, "patient_group_candidate"] = patient_group
    df.loc[mask, "source_series_group"] = series_group
    df.loc[mask, "patient_review"] = review

df["training_approved"] = "No"
df.to_csv(path, index=False, encoding="utf-8-sig")

print("CORRECTED PATIENT-GROUP REGISTER")
print("Records:", len(df))
print("Unique provisional patient identifiers:",
      df["patient_group_candidate"].nunique())
print("Educational source series:",
      df["source_series_group"].nunique())
print("Training-approved:",
      (df["training_approved"].str.lower() == "yes").sum())

print("\nREVIEW:")
print(df[
    ["phil_id", "target_class", "patient_group_candidate",
     "source_series_group", "patient_review"]
].to_string(index=False))

print("\nSaved:", path)
