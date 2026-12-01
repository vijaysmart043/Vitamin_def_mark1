
from pathlib import Path
import pandas as pd

path = Path("research/metrics/academic_attribution_checklist.csv")
df = pd.read_csv(path, dtype=str).fillna("")

corrections = {
    "1701": {
        "citation": "CDC Public Health Image Library. PHIL ID 1701. Content provider: CDC/Nutrition Program. Photo credit not listed.",
        "credit": "Source: CDC Public Health Image Library, PHIL ID 1701. Content provider: CDC/Nutrition Program. No individual photographer credit is listed on the PHIL page."
    },
    "2435": {
        "citation": "CDC Public Health Image Library. PHIL ID 2435. Content provider: CDC. Photo credit not listed.",
        "credit": "Source: CDC Public Health Image Library, PHIL ID 2435. Content provider: CDC. No individual photographer credit is listed on the PHIL page."
    },
    "20259": {
        "citation": "CDC Public Health Image Library. PHIL ID 20259. Content provider: CDC/Robert S. Craig. Separate photo credit not listed.",
        "credit": "Source: CDC Public Health Image Library, PHIL ID 20259. Content provider: CDC/Robert S. Craig. The separate Photo Credit field is blank."
    },
    "PMC3519260_FIG1": {
        "citation": "Mohanan Saritha, Divya Gupta, Laxmisha Chandrashekar, Devinder M Thappa, Nachiappa G Rajesh. Acquired zinc deficiency in an adult female. Indian Journal of Dermatology. 2012;57(6):492-494. doi:10.4103/0019-5154.103073.",
        "credit": "Mohanan Saritha et al., Acquired zinc deficiency in an adult female, Figure 1. CC BY-NC-SA 3.0."
    },
    "PMC3519260_FIG2": {
        "citation": "Mohanan Saritha, Divya Gupta, Laxmisha Chandrashekar, Devinder M Thappa, Nachiappa G Rajesh. Acquired zinc deficiency in an adult female. Indian Journal of Dermatology. 2012;57(6):492-494. doi:10.4103/0019-5154.103073.",
        "credit": "Mohanan Saritha et al., Acquired zinc deficiency in an adult female, Figure 2. CC BY-NC-SA 3.0."
    }
}

if df["source_record_id"].duplicated().any():
    raise ValueError("Duplicate source IDs found.")

for source_id, values in corrections.items():
    mask = df["source_record_id"] == source_id
    if mask.sum() != 1:
        raise ValueError(f"Expected one record for {source_id}")

    df.loc[mask, "publication_citation"] = values["citation"]
    df.loc[mask, "proposed_attribution_text"] = values["credit"]
    df.loc[mask, "reviewer_notes"] = (
        "Metadata corrected against the original source page. "
        "Attribution and figure-rights approval remain pending."
    )

# Do not mark attribution or figure rights verified.
if not (df["attribution_verification_status"] == "PENDING").all():
    raise ValueError("Unexpected attribution status.")

if not (df["figure_credit_verification_status"] == "PENDING").all():
    raise ValueError("Unexpected figure-credit status.")

if not (df["training_approval"] == "NO").all():
    raise ValueError("Unexpected training approval.")

df.to_csv(path, index=False, encoding="utf-8-sig")

print("CORRECTIONS COMPLETED")
print("Updated records:", len(corrections))
print("Attribution status:", df["attribution_verification_status"].value_counts().to_dict())
print("Figure credit status:", df["figure_credit_verification_status"].value_counts().to_dict())
print("Training approval:", df["training_approval"].value_counts().to_dict())
