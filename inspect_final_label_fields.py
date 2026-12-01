
from pathlib import Path
import pandas as pd

FILE = Path(
    "research/metrics/final_record_adjudication_register.csv"
)

if not FILE.exists():
    raise FileNotFoundError(FILE)

df = pd.read_csv(FILE, dtype=str).fillna("")

print("\n========== LABEL-RELATED COLUMNS ==========")

label_columns = [
    c for c in df.columns
    if any(
        word in c.lower()
        for word in ["label", "target", "class", "diagnosis", "evidence"]
    )
]

for column in label_columns:
    print(column)

print("\n========== SELECTED SOURCE RECORDS ==========")

selected_ids = {
    "PMC7260157_FIG1",
    "PMC3519260_FIG1",
    "PMC3519260_FIG2",
    "PMC11979562_FIG1",
    "PMC11979562_FIG2",
    "14662",
    "6180"
}

id_column = "source_record_id"

if id_column not in df.columns:
    raise ValueError(
        f"Missing column: {id_column}"
    )

selected = df[
    df[id_column].isin(selected_ids)
]

columns_to_show = [
    id_column,
    *label_columns
]

print(
    selected[columns_to_show].to_string(index=False)
)

print("\nTOTAL SELECTED RECORDS:", len(selected))
