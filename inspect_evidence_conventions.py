
from pathlib import Path
import pandas as pd

root = Path("research/metrics")

files = {
    "evidence": root / "14_class_record_evidence_review.csv",
    "split": root / "patient_level_split_register_v2.csv",
    "final": root / "final_record_adjudication_register.csv",
    "relationships": root / "new_cdc_candidate_relationship_adjudication.csv",
}

for name, path in files.items():
    print("\n" + "=" * 75)
    print("REGISTER:", name, "|", path)

    df = pd.read_csv(path, dtype=str).fillna("")
    print("Rows:", len(df))
    print("Columns:", df.columns.tolist())

    if name == "evidence":
        print("\nExisting CDC examples:")
        subset = df[
            df["source_record_id"].isin(["1701", "2435"])
        ]
        print(subset.to_string(index=False))

        print("\nSource families:")
        print(df["source_family"].value_counts().to_string())

    elif name == "split":
        print("\nNew candidate split rows:")
        id_col = "source_record_id"
        if id_col in df.columns:
            print(
                df[df[id_col].isin([
                    "6189", "21264", "18894", "3996",
                    "2436", "21271", "21272", "21273",
                    "21274", "21275", "21276"
                ])].to_string(index=False)
            )

    elif name == "final":
        print("\nExisting CDC examples:")
        id_col = "source_record_id"
        if id_col in df.columns:
            print(
                df[df[id_col].isin(["1701", "2435"])].to_string(index=False)
            )

    else:
        print(df.to_string(index=False))

print("\nInspection only. No files modified.")
