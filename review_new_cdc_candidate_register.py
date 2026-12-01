
import pandas as pd
from pathlib import Path

candidate_path = Path("research/metrics/new_cdc_candidate_leads.csv")
integrity_path = Path(
    "research/metrics/new_cdc_candidate_image_integrity_audit.csv"
)

candidates = pd.read_csv(candidate_path, dtype=str).fillna("")
integrity = pd.read_csv(integrity_path, dtype=str).fillna("")

columns = [
    "phil_id",
    "target_class",
    "modality",
    "source_evidence",
    "patient_review",
    "patient_group_candidate",
    "source_series_group",
    "rights_status",
    "training_approved",
]

print("========== NEW CDC CANDIDATE REVIEW ==========")
print("Candidate records:", len(candidates))
print("\nPATIENT AND SOURCE EVIDENCE:")

available = [c for c in columns if c in candidates.columns]
print(candidates[available].to_string(index=False))

print("\n========== INTEGRITY CROSS-CHECK ==========")

integrity_summary = integrity[
    ["phil_id", "status", "sha256"]
].copy()

review = candidates[["phil_id", "target_class"]].merge(
    integrity_summary,
    on="phil_id",
    how="left"
)

print(review.to_string(index=False))

print("\n========== EXISTING PATIENT COMPARISONS ==========")

comparisons = {
    "2436": "Compare with existing PHIL 2435; relationship unconfirmed.",
    "21274": "Three serial X-ray views belong to one patient.",
    "21271": "Educational source series PMC11408811; patient identity unknown.",
    "21272": "Educational source series PMC11408811; patient identity unknown.",
    "21273": "Educational source series PMC11408811; patient identity unknown.",
    "21275": "Educational source series PMC11408811; patient identity unknown.",
}

for phil_id, note in comparisons.items():
    print(f"PHIL {phil_id}: {note}")

print("\nNo patient independence or training approval is inferred.")
