import pandas as pd
from pathlib import Path

source = Path("research/metrics/complete_image_inventory.csv")
output = Path("research/metrics/normalized_class_inventory.csv")

df = pd.read_csv(source)
df = df[df["source"] == "Kaggle"].copy()

mapping = {
    "Vitamin A deficiency": "Vitamin A deficiency",
    "Vitamin B complex deficiency": "Vitamin B complex deficiency",
    "Vitamin B-12 deficiency": "Vitamin B12 deficiency",
    "Vitamin B2 deficiency": "Vitamin B2 deficiency",
    "Vitamin B3 deficieny": "Vitamin B3 deficiency",
    "Vitamin B9 deficiency": "Vitamin B9 deficiency",
    "Vitamin C deficiency": "Vitamin C deficiency",
    "Vitamin D deficiency": "Vitamin D deficiency",
    "Vitamin E deficiency": "Vitamin E deficiency",
    "Vitamin K deficiency": "Vitamin K deficiency",
    "zinc, iron, biotin, or protein deficiency":
        "UNRESOLVED: Zinc/Iron/Biotin/Protein"
}

df["normalized_label"] = df["folder_label"].map(mapping)

targets = [
    "Vitamin A deficiency",
    "Vitamin B complex deficiency",
    "Vitamin B12 deficiency",
    "Vitamin B2 deficiency",
    "Vitamin B3 deficiency",
    "Vitamin B9 deficiency",
    "Vitamin C deficiency",
    "Vitamin D deficiency",
    "Vitamin E deficiency",
    "Vitamin K deficiency",
    "Zinc deficiency",
    "Iron deficiency",
    "Biotin deficiency",
    "Protein deficiency"
]

counts = df.groupby("normalized_label").size()

print("NORMALIZED CLASS COUNTS")
print(counts.to_string())

print("\n14 TARGET CLASS STATUS")

for target in targets:
    count = counts.get(target, 0)
    print(f"{target:35} : {count}")

df.to_csv(output, index=False)

print("\nSaved:", output)
print("Total records:", len(df))
