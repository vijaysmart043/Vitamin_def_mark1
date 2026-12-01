import pandas as pd
from pathlib import Path

source = Path("research/metrics/normalized_class_inventory.csv")

df = pd.read_csv(source)

required = ["sha256", "normalized_label", "filepath"]

missing = [c for c in required if c not in df.columns]

if missing:
    raise ValueError(f"Missing required columns: {missing}")

# Group identical images using SHA-256.
groups = []

for sha, group in df.groupby("sha256", dropna=False):

    labels = sorted(group["normalized_label"].dropna().unique())

    record = {
        "sha256": sha,
        "number_of_files": len(group),
        "number_of_labels": len(labels),
        "labels": " | ".join(labels),
        "filepaths": " | ".join(group["filepath"].astype(str))
    }

    if len(labels) > 1:
        record["status"] = "CONFLICT_REVIEW_REQUIRED"
    elif len(labels) == 1:
        label = labels[0]

        if label.startswith("UNRESOLVED:"):
            record["status"] = "UNRESOLVED_LABEL"
        else:
            record["status"] = "SINGLE_LABEL_CANDIDATE"
    else:
        record["status"] = "MISSING_LABEL"

    groups.append(record)

result = pd.DataFrame(groups)

output = Path("research/metrics/deduplicated_kaggle_review.csv")
result.to_csv(output, index=False)

print("=" * 60)
print("DEDUPLICATED DATASET REVIEW")
print("=" * 60)

print("\nSTATUS COUNTS")
print(result["status"].value_counts().to_string())

print("\nSINGLE-LABEL CANDIDATE CLASS COUNTS")

candidates = result[result["status"] == "SINGLE_LABEL_CANDIDATE"]

print(
    candidates["labels"]
    .value_counts()
    .to_string()
)

print("\nTotal original records:", len(df))
print("Unique image hashes:", len(result))
print("Single-label candidates:", len(candidates))
print(
    "Conflict groups:",
    (result["status"] == "CONFLICT_REVIEW_REQUIRED").sum()
)

print("\nSaved:", output)
