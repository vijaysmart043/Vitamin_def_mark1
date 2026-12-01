
from pathlib import Path
import pandas as pd

files = {
    "SOURCE RIGHTS": (
        "research/metrics/final_source_rights_review_register.csv"
    ),
    "P1 CONSOLIDATED": (
        "research/metrics/p1_consolidated_review_status.csv"
    ),
    "ACADEMIC ATTRIBUTION": (
        "research/metrics/academic_attribution_checklist.csv"
    ),
    "PATIENT CONFIDENCE": (
        "research/metrics/patient_group_confidence_register.csv"
    ),
}

for label, filename in files.items():
    path = Path(filename)

    print("\n" + "=" * 75)
    print(label)
    print("FILE:", filename)

    if not path.exists():
        print("FILE NOT FOUND")
        continue

    df = pd.read_csv(path, dtype=str).fillna("")

    print("ROWS:", len(df))
    print("COLUMNS:")
    print(", ".join(df.columns))

    possible_id_columns = [
        col for col in df.columns
        if col.lower() in (
            "source_record_id",
            "source_id",
            "phil_id",
            "record_id",
        )
    ]

    for col in possible_id_columns:
        print(f"\nIDENTIFIER COLUMN: {col}")
        print(df[col].head(15).to_list())

    if label == "SOURCE RIGHTS":
        print("\nP1 SOURCE RIGHTS ROWS:")
        ids = [
            "1701",
            "2435",
            "20259",
            "PMC7260157_FIG1",
            "PMC3519260_FIG1",
            "PMC3519260_FIG2",
            "PMC11979562_FIG1",
            "PMC11979562_FIG2",
        ]
        if "source_record_id" in df.columns:
            print(
                df[df["source_record_id"].isin(ids)]
                .to_string(index=False)
            )

print("\nINSPECTION COMPLETE")
