
from pathlib import Path
import pandas as pd

path = Path("research/metrics/academic_attribution_checklist.csv")
df = pd.read_csv(path, dtype=str).fillna("")

ids = ["PMC3519260_FIG1", "PMC3519260_FIG2"]

if not set(ids).issubset(set(df["source_record_id"])):
    raise ValueError("Expected PMC3519260 records are missing.")

if "author_metadata_status" not in df.columns:
    df["author_metadata_status"] = "PENDING"

for source_id in ids:
    mask = df["source_record_id"] == source_id

    citation = df.loc[mask, "publication_citation"].iloc[0]

    required_authors = [
        "Mohanan Saritha",
        "Divya Gupta",
        "Laxmisha Chandrashekar",
        "Devinder M Thappa",
        "Nachiappa G Rajesh"
    ]

    if not all(author in citation for author in required_authors):
        raise ValueError(f"Author citation mismatch: {source_id}")

    df.loc[mask, "author_metadata_status"] = (
        "VERIFIED_AGAINST_PUBMED_PMC_METADATA_DISCREPANCY_NOTED"
    )

# Overall attribution and figure rights remain pending.
if not (df["attribution_verification_status"] == "PENDING").all():
    raise ValueError("Unexpected attribution status.")

if not (df["figure_credit_verification_status"] == "PENDING").all():
    raise ValueError("Unexpected figure-credit status.")

if not (df["training_approval"] == "NO").all():
    raise ValueError("Unexpected training approval.")

df.to_csv(path, index=False, encoding="utf-8-sig")

print("AUTHOR METADATA VERIFICATION")
print("Verified records:", len(ids))
print("IDs:", ids)
print("Overall attribution: PENDING")
print("Figure rights: PENDING")
print("Training approval: NO for all records")
