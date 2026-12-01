import pandas as pd

df = pd.read_csv("research/metrics/deduplicated_kaggle_review.csv")

classes = [
    "Vitamin A deficiency",
    "Vitamin D deficiency",
    "Vitamin B12 deficiency",
    "Vitamin C deficiency",
    "Vitamin B2 deficiency",
    "Vitamin B3 deficiency",
    "Vitamin E deficiency",
    "Vitamin K deficiency"
]

for label in classes:
    subset = df[df["labels"] == label].head(8)

    print("\n" + "=" * 55)
    print(label)
    print("=" * 55)

    for path in subset["filepaths"]:
        print(path.split(" | ")[0])
