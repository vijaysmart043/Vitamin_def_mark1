
import pandas as pd

files = {
    "split": "research/metrics/patient_level_split_register_v2.csv",
    "final": "research/metrics/final_record_adjudication_register.csv",
}

for name, filename in files.items():
    df = pd.read_csv(filename, dtype=str).fillna("")

    print("\n" + "=" * 75)
    print("REGISTER:", name)
    print("TOTAL ROWS:", len(df))

    for column in ["source_family", "source_record_id", "phil_id_x", "phil_id_y"]:
        if column in df.columns:
            print(
                f"{column}: blank = "
                f"{df[column].astype(str).str.strip().eq('').sum()}"
            )

    required = [
        c for c in
        ["source_family", "source_record_id", "phil_id_x", "phil_id_y",
         "pmcid", "figure", "source_id"]
        if c in df.columns
    ]

    blank_mask = (
        df["source_family"].astype(str).str.strip().eq("")
        | df["source_record_id"].astype(str).str.strip().eq("")
    )

    print("\nRows with missing source identifiers:")
    if blank_mask.any():
        print(df.loc[blank_mask, required].to_string(index=False))
    else:
        print("None")

    print("\nDuplicate source keys:")
    keys = (
        df["source_family"].astype(str).str.strip()
        + "|"
        + df["source_record_id"].astype(str).str.strip()
    )
    duplicate_mask = keys.duplicated(keep=False) & ~keys.eq("|")

    if duplicate_mask.any():
        print(df.loc[duplicate_mask, required].to_string(index=False))
    else:
        print("None")

print("\nNo files modified.")
