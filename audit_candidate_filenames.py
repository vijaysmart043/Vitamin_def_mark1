import pandas as pd
from pathlib import Path

df = pd.read_csv(
    "research/metrics/deduplicated_kaggle_review.csv"
)

df = df[df["status"] == "SINGLE_LABEL_CANDIDATE"].copy()

keywords = [
    "psoriasis", "eczema", "herpes", "scabies",
    "varicella", "cancer", "carcinoma", "metastasis",
    "lupus", "warts", "lice", "hemangioma",
    "dermatitis", "melanoma", "albinism",
    "pellagra", "scurvy", "glossitis", "rickets",
    "xerophthalmia", "kwashiorkor", "anemia",
    "anaemia", "deficiency"
]

results = []

for _, row in df.iterrows():
    path = str(row["filepaths"]).split(" | ")[0]
    filename = Path(path).name.lower()

    matches = [word for word in keywords if word in filename]

    results.append({
        "class": row["labels"],
        "filename": Path(path).name,
        "keyword_matches": ", ".join(matches) if matches else "NONE"
    })

audit = pd.DataFrame(results)

output = Path("research/metrics/filename_keyword_audit.csv")
audit.to_csv(output, index=False)

print("=" * 55)
print("FILENAME KEYWORD AUDIT")
print("=" * 55)

print("\nKeyword match counts:")

matched = audit[audit["keyword_matches"] != "NONE"]

print(
    matched["keyword_matches"]
    .value_counts()
    .to_string()
)

print("\nCandidate records:", len(audit))
print("Records with keyword matches:", len(matched))
print("Records without keyword matches:", len(audit) - len(matched))

print("\nMatches by original class:")

print(
    matched.groupby("class").size().sort_values(ascending=False).to_string()
)

print("\nSaved:", output)
