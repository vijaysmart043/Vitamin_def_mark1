
import pandas as pd

path = "research/metrics/cross_source_master_inventory.csv"
df = pd.read_csv(path, dtype=str).fillna("")

print("TOTAL ROWS:", len(df))
print("\nDUPLICATES IN phil_id (including blanks):")

mask = df["phil_id"].duplicated(keep=False)
print(df.loc[mask, [
    "phil_id", "source_family", "source_record_id",
    "source_id", "pmcid", "figure"
]].to_string(index=False))

print("\nDUPLICATES IN CDC PHIL IDs:")
cdc = df[df["source_family"].str.contains("CDC", case=False, na=False)]
print(
    cdc[cdc["source_record_id"].duplicated(keep=False)][
        ["phil_id", "source_family", "source_record_id"]
    ].to_string(index=False)
)

print("\nDUPLICATES IN COMPOSITE SOURCE KEYS:")
keys = df["source_family"].str.strip() + "|" + df["source_record_id"].str.strip()
print(df.loc[
    keys.duplicated(keep=False),
    ["source_family", "source_record_id", "phil_id", "pmcid", "figure"]
].to_string(index=False))

print("\nNo files modified.")
