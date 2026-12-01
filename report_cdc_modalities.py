
import pandas as pd

path = "research/metrics/modality_audit/cdc_modality_inventory.csv"
df = pd.read_csv(path)

for modality, group in df.groupby("modality_candidate", sort=False):
    print("\n" + "=" * 75)
    print("MODALITY:", modality)
    print("RECORD COUNT:", len(group))
    print("=" * 75)

    for _, row in group.iterrows():
        print("\nPHIL ID:", row["phil_id"])
        print("SOURCE:", row["source_file"])

        description = str(row["source_text"])
        description = " ".join(description.split())

        print("DESCRIPTION:", description[:650])

print("\n\nTOTAL RECORDS:", len(df))
