import pandas as pd
from pathlib import Path

path = Path("research/metrics/14_class_source_inventory.csv")
df = pd.read_csv(path)

sources = {
    "Vitamin B9 deficiency": (
        "Penn Dental Medicine - Folic Acid Deficiency images"
    ),
    "Zinc deficiency": (
        "NCBI Bookshelf - Zinc Deficiency clinical figures"
    ),
    "Biotin deficiency": (
        "PMC3862896 - Biotinidase deficiency case report"
    )
}

for target, source in sources.items():
    mask = df["target_class"] == target
    df.loc[mask, "additional_source"] = source
    df.loc[mask, "label_verification"] = "Candidate found; further review required"
    df.loc[mask, "license_verification"] = "Pending"
    df.loc[mask, "approved_for_training"] = "No"

df.to_csv(path, index=False)

print("Source inventory updated.")
print(df[df["target_class"].isin(sources)].to_string(index=False))
print("\nSaved:", path)
