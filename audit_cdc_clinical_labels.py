
from pathlib import Path
import pandas as pd

root = Path("research/metrics")

master_file = root / "modality_audit/cdc_master_patient_review.csv"
candidate_file = root / "cdc_candidate_collection/cdc_candidate_source_details.csv"
verified_file = root / "cdc_verified_collection/cdc_source_verification.csv"

master = pd.read_csv(master_file, dtype={"phil_id": str})
candidates = pd.read_csv(candidate_file, dtype={"phil_id": str})
verified = pd.read_csv(verified_file, dtype={"phil_id": str})

for df in [master, candidates, verified]:
    df["phil_id"] = df["phil_id"].str.replace(r"\.0$", "", regex=True)

# Manual evidence assessment based on the CDC descriptions
# and source details already inspected.
reviews = {
    "1701": (
        "Vitamin A deficiency", "Explicit CDC attribution",
        "Clinical photograph", "Single-label candidate",
        "Xerophthalmia is explicitly associated with Vitamin A deficiency."
    ),
    "6180": (
        "Vitamin B complex deficiency; Protein deficiency",
        "Combined deficiency attribution", "Clinical photograph",
        "Exclude from single-label classification",
        "Kwashiorkor with associated Vitamin B deficiency; combined label."
    ),
    "2435": (
        "Vitamin D deficiency", "Explicit CDC attribution",
        "Clinical photograph", "Single-label candidate",
        "Nutritional rickets; source associates it with Vitamin D deficiency."
    ),
    "21260": (
        "Protein deficiency", "Explicit syndrome association",
        "Clinical photograph", "Multi-label/review",
        "Kwashiorkor associated with severe protein deficiency; possible case link with PHIL 21259."
    ),
    "21259": (
        "Protein deficiency", "Explicit syndrome association",
        "Clinical photograph", "Multi-label/review",
        "Kwashiorkor associated with protein deficiency; possible case link with PHIL 21260."
    ),
    "6902": (
        "Protein deficiency", "Explicit syndrome association",
        "Clinical photograph", "Patient-linked candidate",
        "Pedal edema in a child with kwashiorkor; same patient as PHIL 6901."
    ),
    "6904": (
        "Protein deficiency", "Group-level source attribution",
        "Group photograph", "Exclude",
        "Group photograph; not suitable for ordinary single-patient classification."
    ),
    "6898": (
        "Protein deficiency", "Group-level source attribution",
        "Group photograph", "Exclude",
        "Photograph contains two children; patient-level labels are not isolated."
    ),
    "21280": (
        "Vitamin B2 deficiency", "Explicit CDC attribution",
        "Clinical photograph", "Single-label candidate",
        "CDC caption explicitly attributes symptoms to riboflavin deficiency."
    ),
    "21282": (
        "Vitamin B2 deficiency", "Possible deficiency",
        "Clinical photograph", "Review required",
        "CDC caption describes possible riboflavin deficiency; not a confirmed label."
    ),
    "21284": (
        "Vitamin B2 deficiency", "Possible deficiency",
        "Clinical photograph", "Review required",
        "Possible riboflavin deficiency; confirmation and patient identity need review."
    ),
    "5788": (
        "Vitamin B2 deficiency", "CDC source association",
        "Clinical photograph", "Single-label candidate",
        "CDC candidate for riboflavin deficiency; inspect full caption and clinical context."
    ),
    "3990": (
        "Vitamin B2 deficiency", "CDC source association",
        "Clinical photograph", "Single-label candidate",
        "CDC candidate for riboflavin deficiency; inspect full caption and clinical context."
    ),
    "3750": (
        "Vitamin B3 deficiency", "Explicit CDC attribution",
        "Clinical photograph", "Single-label candidate",
        "Pellagra associated with niacin deficiency."
    ),
    "3751": (
        "Vitamin B3 deficiency", "Explicit CDC attribution",
        "Clinical photograph", "Single-label candidate",
        "Pellagra associated with niacin deficiency."
    ),
    "3757": (
        "Vitamin B3 deficiency", "Explicit CDC attribution",
        "Clinical photograph", "Single-label candidate",
        "Pellagra associated with niacin deficiency."
    ),
    "21252": (
        "Vitamin B3 deficiency", "Explicit CDC attribution",
        "Clinical photograph", "Single-label candidate",
        "Pellagra associated with niacin deficiency."
    ),
    "19448": (
        "Vitamin C deficiency", "Explicit CDC attribution",
        "Clinical photograph", "Single-label candidate",
        "Perifollicular hemorrhages attributed to Vitamin C deficiency/scurvy."
    ),
    "1699": (
        "Vitamin C deficiency", "Explicit CDC attribution",
        "Clinical photograph", "Single-label candidate",
        "Scorbutic gums attributed to Vitamin C deficiency/scurvy."
    ),
    "21277": (
        "Vitamin E deficiency", "Explicit CDC attribution",
        "Microscopy / Histopathology", "Modality-specific candidate",
        "Muscle histopathology described in association with Vitamin E deficiency."
    ),
    "28716": (
        "Vitamin K deficiency", "Explicit CDC attribution",
        "Clinical photograph", "Single-label candidate",
        "Patient photograph described as Vitamin K deficiency with hemorrhages."
    ),
    "19455": (
        "Vitamin B12 deficiency", "Indirect disease association",
        "Microscopy / Histopathology", "Modality-specific candidate",
        "Bone marrow findings associated with pernicious anemia; distinguish autoimmune pernicious anemia from dietary B12 deficiency."
    ),
    "19458": (
        "Vitamin B12 deficiency", "Strong disease association",
        "Microscopy / Histopathology", "Modality-specific candidate",
        "Spinal cord lesions described in association with B12-deficiency-related anemia."
    ),
    "16212": (
        "Vitamin B12 deficiency", "Nonspecific morphological finding",
        "Microscopy / Histopathology", "Review required",
        "Macrocytes alone are not specific evidence of Vitamin B12 deficiency."
    ),
    "16213": (
        "Vitamin B12 deficiency", "Nonspecific morphological finding",
        "Microscopy / Histopathology", "Review required",
        "Macrocytes alone are not specific evidence of Vitamin B12 deficiency."
    ),
    "2656": (
        "Iron deficiency", "Explicit laboratory evidence",
        "Microscopy / Histopathology", "Modality-specific candidate",
        "Prussian blue bone marrow staining demonstrates absent iron stores."
    ),
    "21239": (
        "Iron deficiency", "Disease-associated morphology",
        "Microscopy / Histopathology", "Modality-specific candidate",
        "Microcytes and pencil cells associated with iron-deficiency anemia."
    ),
    "19461": (
        "Not established", "No target deficiency established",
        "Microscopy / Histopathology", "Exclude",
        "Tropical sprue image; does not establish Vitamin B9 deficiency."
    ),
}

rows = []

for _, row in master.iterrows():
    pid = row["phil_id"]
    review = reviews.get(pid)

    if review is None:
        continue

    target, evidence, modality, decision, reason = review

    candidate_match = candidates[candidates["phil_id"] == pid]
    verified_match = verified[verified["phil_id"] == pid]

    caption = ""
    source_url = f"https://wwwn.cdc.gov/phil/Details.aspx?pid={pid}"

    if not candidate_match.empty:
        page_text = str(candidate_match.iloc[0].get("page_text", ""))
        start = page_text.find("Caption:")
        end = page_text.find("High Resolution:", start)

        if start >= 0:
            caption = (
                page_text[start:end].strip()
                if end > start else page_text[start:start + 1200]
            )

    if not verified_match.empty:
        original_label = str(
            verified_match.iloc[0].get("verified_label", "")
        )
    else:
        original_label = str(row.get("source_label", ""))

    rows.append({
        "phil_id": pid,
        "source_label": original_label,
        "proposed_target_class": target,
        "evidence_category": evidence,
        "modality": modality,
        "review_decision": decision,
        "clinical_review_reason": reason,
        "cdc_caption_excerpt": caption,
        "patient_group": row.get("patient_group", ""),
        "source_url": source_url,
        "training_approved": "No"
    })

result = pd.DataFrame(rows)

output_dir = root / "clinical_label_audit"
output_dir.mkdir(parents=True, exist_ok=True)

output_file = output_dir / "cdc_clinical_label_evidence_audit.csv"
result.to_csv(output_file, index=False)

print("TOTAL AUDITED RECORDS:", len(result))

print("\nEVIDENCE CATEGORIES:")
print(result["evidence_category"].value_counts().to_string())

print("\nMODALITIES:")
print(result["modality"].value_counts().to_string())

print("\nREVIEW DECISIONS:")
print(result["review_decision"].value_counts().to_string())

print("\nPROPOSED TARGET CLASS COUNTS:")
print(result["proposed_target_class"].value_counts().to_string())

print("\nTRAINING APPROVED:")
print(result["training_approved"].value_counts().to_string())

print("\nOUTPUT:", output_file)
