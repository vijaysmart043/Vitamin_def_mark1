
from pathlib import Path
import pandas as pd

FILES = [
    Path("research/metrics/cross_source_master_inventory.csv"),
    Path("research/metrics/final_record_adjudication_register.csv"),
    Path("research/metrics/final_source_image_integrity_audit.csv"),
]

TARGETS = [
    "PMC7260157_FIG1",
    "PMC3519260_FIG1",
    "PMC3519260_FIG2",
    "PMC11979562_FIG1",
    "PMC11979562_FIG2",
]

for file in FILES:
    print("\n" + "=" * 75)
    print("FILE:", file)

    if not file.exists():
        print("NOT FOUND")
        continue

    df = pd.read_csv(file, dtype=str).fillna("")

    id_columns = [
        c for c in df.columns
        if c.lower() in [
            "source_record_id",
            "source_id",
            "record_id"
        ]
    ]

    hash_columns = [
        c for c in df.columns
        if "sha256" in c.lower()
    ]

    print("ID columns:", id_columns)
    print("Hash columns:", hash_columns)

    for id_col in id_columns:
        for target in TARGETS:
            matches = df[
                df[id_col].astype(str).str.strip() == target
            ]

            for _, row in matches.iterrows():
                print("\nRECORD:", target)

                for hash_col in hash_columns:
                    print(
                        hash_col,
                        ":",
                        row[hash_col] or "EMPTY"
                    )

print("\nHASH SOURCE INSPECTION COMPLETED")
