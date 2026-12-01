
import pandas as pd

files = [
    "research/metrics/cdc_verified_collection/cdc_source_verification.csv",
    "research/metrics/cdc_candidate_collection/cdc_candidate_source_details.csv"
]

for file in files:
    print("\n" + "=" * 70)
    print("FILE:", file)
    print("=" * 70)

    df = pd.read_csv(file)

    print("\nCOLUMNS:")
    for column in df.columns:
        print("-", column)

    print("\nFIRST RECORD:")
    if len(df):
        for column in df.columns:
            print(f"{column}: {df.iloc[0][column]}")
