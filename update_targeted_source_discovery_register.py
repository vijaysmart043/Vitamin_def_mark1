
import pandas as pd
from pathlib import Path

path = Path("research/metrics/targeted_source_discovery_register.csv")
df = pd.read_csv(path, dtype=str).fillna("")

def update(candidate_id, values):
    global df
    mask = df["candidate_id"] == candidate_id
    if not mask.any():
        raise ValueError(f"Candidate not found: {candidate_id}")
    for column, value in values.items():
        df.loc[mask, column] = value

# New single-folate case, kept separate from the combined B12/B9 case.
new_b9 = {
    "candidate_id": "B9_CUREUS_CASE_2024",
    "target_class": "Vitamin B9 deficiency",
    "source_title": (
        "Folate Deficiency and Medication-Induced "
        "Severe Pancytopenia in a Bilateral Lung Transplantee"
    ),
    "publication_year": "2024",
    "source_url": "https://doi.org/10.7759/cureus.65780",
    "clinical_evidence": (
        "Low folate 3.3 ng/mL; cobalamin reported normal. "
        "Medication effects may also have contributed."
    ),
    "image_evidence": (
        "Figure 2 peripheral blood smear showing pancytopenia "
        "and anisopoikilocytosis; not a folate-specific visual sign."
    ),
    "modality": "Peripheral blood microscopy",
    "label_type": "Single-folate clinical case; image association indirect",
    "licence_status": (
        "Article CC BY 4.0; verify figure credit and attribution."
    ),
    "patient_status": "One reported patient",
    "decision": "RESEARCH_ONLY_IMAGE_RELEVANCE_REVIEW",
    "training_approved": "No",
    "next_action": (
        "Review original figure and clinical suitability. "
        "Do not treat morphology as specific to folate deficiency."
    ),
}

# Add or update without duplicating.
if "candidate_id" not in df.columns:
    raise ValueError("Unexpected register format.")

for key, value in new_b9.items():
    if key not in df.columns:
        df[key] = ""

if not (df["candidate_id"] == new_b9["candidate_id"]).any():
    df = pd.concat([df, pd.DataFrame([new_b9])], ignore_index=True)
else:
    update(new_b9["candidate_id"], new_b9)

# Correct the existing biotin record: a clinical image is located,
# but permission to reuse it has not been established.
update("BIOTIN_ACQUIRED_CASE_1968", {
    "image_evidence": (
        "Figure 1: clinical photograph of bilateral hand dermatitis "
        "before treatment."
    ),
    "modality": "Clinical photograph",
    "licence_status": (
        "1968 copyrighted publication; figure reuse permission "
        "not established."
    ),
    "decision": "IMAGE_LOCATED_RIGHTS_UNVERIFIED",
    "next_action": (
        "Verify figure reuse permission before downloading "
        "into the project dataset or using for training."
    ),
    "training_approved": "No",
})

df.to_csv(path, index=False, encoding="utf-8-sig")

print("UPDATED TARGETED SOURCE DISCOVERY REGISTER")
print("Total research leads:", len(df))
print("Training-approved:", (df["training_approved"].str.lower() == "yes").sum())
print()
print(df[
    ["candidate_id", "target_class", "decision", "training_approved"]
].to_string(index=False))
print("\nSaved:", path)
