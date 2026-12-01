
from pathlib import Path
import pandas as pd

FILE = Path(
    "research/metrics/cross_source_master_inventory.csv"
)

TARGETS = [
    "1701",
    "2435",
    "20259",
    "PMC7260157_FIG1",
    "PMC3519260_FIG1",
    "PMC3519260_FIG2",
    "PMC11979562_FIG1",
    "PMC11979562_FIG2",
]

if not FILE.exists():
    raise FileNotFoundError(FILE)

df = pd.read_csv(FILE, dtype=str).fillna("")

id_col = "source_record_id"

selected = df[
    df[id_col].astype(str).str.strip().isin(TARGETS)
].copy()

print("\n========== P1 SOURCE EVIDENCE FIELDS ==========")
print("Matched records:", len(selected))

keywords = [
    "url",
    "caption",
    "description",
    "licence",
    "license",
    "credit",
    "copyright",
    "attribution",
    "figure",
    "patient",
    "diagnosis",
    "label",
    "context",
]

columns = [
    c for c in df.columns
    if any(word in c.lower() for word in keywords)
]

print("\nAVAILABLE EVIDENCE COLUMNS:")
for column in columns:
    print("-", column)

print("\n========== RECORD DETAILS ==========")

for _, row in selected.iterrows():
    print("\n" + "-" * 70)
    print("SOURCE ID:", row[id_col])

    for column in columns:
        value = str(row[column]).strip()

        if value:
            print(f"{column}: {value}")

print("\nSOURCE EVIDENCE INSPECTION COMPLETED")
