
from pathlib import Path
import pandas as pd

source_file = Path(
    "research/metrics/academic_use_licence_register.csv"
)
output_file = Path(
    "research/metrics/academic_attribution_checklist.csv"
)

df = pd.read_csv(source_file, dtype=str).fillna("")

attribution_details = {
    "1701": {
        "citation": "CDC Public Health Image Library, PHIL 1701",
        "credit": "CDC Public Health Image Library (PHIL), PHIL ID 1701. Add photographer credit if identified on source page.",
        "check": "Verify individual PHIL page credit and CDC public-domain statement."
    },
    "2435": {
        "citation": "CDC Public Health Image Library, PHIL 2435",
        "credit": "CDC Public Health Image Library (PHIL), PHIL ID 2435. Add photographer credit if identified on source page.",
        "check": "Verify individual PHIL page credit and CDC public-domain statement."
    },
    "20259": {
        "citation": "CDC Public Health Image Library, PHIL 20259",
        "credit": "CDC Public Health Image Library (PHIL), PHIL ID 20259; CDC/Robert S. Craig.",
        "check": "Verify individual PHIL page credit and CDC public-domain statement."
    },
    "PMC7260157_FIG1": {
        "citation": "Kunitomo K. Acquired zinc deficiency. Journal of General and Family Medicine. 2020;21(3):82-83. doi:10.1002/jgf2.303.",
        "credit": "Kunitomo K, Acquired zinc deficiency, Figure 1. CC BY 4.0.",
        "check": "Verify Figure 1 has no third-party credit or separate rights restriction."
    },
    "PMC3519260_FIG1": {
        "citation": "Saritha M, Gupta D, Chandrashekar L, Thappa DM, Rajesh NG. Acquired zinc deficiency in an adult female. Indian Journal of Dermatology. 2012;57(6):492-494. doi:10.4103/0019-5154.103073.",
        "credit": "Acquired zinc deficiency in an adult female, Figure 1. CC BY-NC-SA 3.0.",
        "check": "Verify author metadata and Figure 1 third-party credit or separate rights restriction."
    },
    "PMC3519260_FIG2": {
        "citation": "Saritha M, Gupta D, Chandrashekar L, Thappa DM, Rajesh NG. Acquired zinc deficiency in an adult female. Indian Journal of Dermatology. 2012;57(6):492-494. doi:10.4103/0019-5154.103073.",
        "credit": "Acquired zinc deficiency in an adult female, Figure 2. CC BY-NC-SA 3.0.",
        "check": "Verify author metadata and Figure 2 third-party credit or separate rights restriction."
    },
    "PMC11979562_FIG1": {
        "citation": "Grötsch J, Sticherling M. Zinc deficiency-associated dermatitis in a prematurely born infant. Journal of the German Society of Dermatology. 2025;23(4):509-512. doi:10.1111/ddg.15637.",
        "credit": "Grötsch J, Sticherling M, Zinc deficiency-associated dermatitis in a prematurely born infant, Figure 1. CC BY-NC 4.0.",
        "check": "Verify Figure 1 third-party credit or separate rights restriction."
    },
    "PMC11979562_FIG2": {
        "citation": "Grötsch J, Sticherling M. Zinc deficiency-associated dermatitis in a prematurely born infant. Journal of the German Society of Dermatology. 2025;23(4):509-512. doi:10.1111/ddg.15637.",
        "credit": "Grötsch J, Sticherling M, Zinc deficiency-associated dermatitis in a prematurely born infant, Figure 2. CC BY-NC 4.0.",
        "check": "Verify Figure 2 third-party credit or separate rights restriction."
    }
}

if df["source_record_id"].duplicated().any():
    raise ValueError("Duplicate source IDs in licence register.")

if set(df["source_record_id"]) != set(attribution_details):
    raise ValueError("Source IDs do not match expected eight records.")

for column in [
    "publication_citation",
    "proposed_attribution_text",
    "source_verification_task",
    "attribution_verification_status",
    "figure_credit_verification_status",
    "modification_record",
    "reviewer_notes"
]:
    if column not in df.columns:
        df[column] = ""

for source_id, details in attribution_details.items():
    mask = df["source_record_id"] == source_id

    df.loc[mask, "publication_citation"] = details["citation"]
    df.loc[mask, "proposed_attribution_text"] = details["credit"]
    df.loc[mask, "source_verification_task"] = details["check"]
    df.loc[mask, "attribution_verification_status"] = "PENDING"
    df.loc[mask, "figure_credit_verification_status"] = "PENDING"
    df.loc[mask, "modification_record"] = (
        "Record any cropping, resizing, colour changes, "
        "augmentation or other modifications."
    )
    df.loc[mask, "reviewer_notes"] = (
        "Citation and attribution are drafts; verify against "
        "the original source before final use."
    )

# Preserve existing training decisions.
if not (df["training_approval"] == "NO").all():
    raise ValueError("Unexpected training approval value.")

df.to_csv(output_file, index=False, encoding="utf-8-sig")

print("\n========== ACADEMIC ATTRIBUTION CHECKLIST ==========")
print("Records:", len(df))
print("CDC records:", df["source"].str.contains("CDC").sum())
print("Zinc article records:", df["source"].str.contains("Europe PMC").sum())
print("Citation drafts:", (df["publication_citation"] != "").sum())
print("Attribution verification:", df["attribution_verification_status"].value_counts().to_dict())
print("Figure-credit verification:", df["figure_credit_verification_status"].value_counts().to_dict())
print("Training approvals:", df["training_approval"].value_counts().to_dict())
print("\nCSV:", output_file)
print("\nCHECKLIST CREATED — VERIFICATION STILL PENDING.")

