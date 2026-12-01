import pandas as pd
from pathlib import Path

source = Path("research/metrics/complete_image_inventory.csv")
output = Path("research/metrics/kaggle_duplicate_conflicts.csv")

df = pd.read_csv(source)
df = df[df["source"] == "Kaggle"].copy()

groups = df.groupby("sha256").agg(
    file_count=("filepath", "count"),
    label_count=("folder_label", "nunique"),
    labels=("folder_label", lambda x: " | ".join(sorted(set(x)))),
    filepaths=("filepath", lambda x: " | ".join(x))
).reset_index()

conflicts = groups[groups["label_count"] > 1].copy()

conflicts.to_csv(output, index=False)

print("=" * 55)
print("KAGGLE CROSS-CLASS DUPLICATE ANALYSIS")
print("=" * 55)
print("Unique image hashes:", df["sha256"].nunique())
print("Duplicate groups:", len(groups[groups["file_count"] > 1]))
print("Cross-class conflict groups:", len(conflicts))
print("\nMost frequent conflicting label combinations:")

print(
    conflicts["labels"]
    .value_counts()
    .head(20)
    .to_string()
)

print("\nSaved:", output)
