
import pandas as pd
from pathlib import Path

source = Path(
    "research/metrics/cdc_expansion/"
    "cdc_expansion_source_details.csv"
)

output = Path(
    "research/metrics/cdc_expansion/"
    "cdc_expansion_adjudication.csv"
)

df = pd.read_csv(source)

decisions = {
    14662: (
        "Vitamin B3 deficiency; Vitamin C deficiency",
        "Clinical photograph",
        "Multi-label",
        "Exclude from single-label training",
        "CDC explicitly confirms pellagra and scurvy in the same patient."
    ),
    21255: (
        "Vitamin B3 deficiency",
        "Spinal cord histopathology",
        "Modality-specific candidate",
        "Further review required",
        "CDC explicitly links the specimen to pellagra."
    ),
    19452: (
        "Vitamin C deficiency",
        "Bone histopathology",
        "Modality-specific candidate",
        "Further review required",
        "CDC explicitly identifies infantile scurvy."
    ),
    28700: (
        "Vitamin B3 deficiency",
        "Gross colon pathology",
        "Modality-specific candidate",
        "Further review required",
        "CDC links the specimen to a patient with pellagra."
    ),
    21257: (
        "Unconfirmed",
        "Clinical photograph",
        "Unresolved",
        "Exclude pending clinical confirmation",
        "Pellagra-like syndrome does not establish B3 deficiency."
    ),
    4001: (
        "Unresolved vitamin deficiency",
        "Clinical photograph",
        "Unresolved",
        "Exclude from labelled training",
        "CDC describes only possible vitamin deficiency."
    )
}

rows = []

for _, record in df.iterrows():
    pid = int(record["phil_id"])

    target, modality, evidence, decision, reason = decisions[pid]

    rows.append({
        "phil_id": pid,
        "source_url": record["source_url"],
        "http_status": record["http_status"],
        "proposed_target": target,
        "modality": modality,
        "evidence_category": evidence,
        "review_decision": decision,
        "decision_reason": reason,
        "patient_identity": "Unknown - investigate",
        "licence_review": "CDC public-domain statement; recheck attribution",
        "duplicate_review": "Pending",
        "training_approved": "No"
    })

result = pd.DataFrame(rows)
result.to_csv(output, index=False)

print("CDC EXPANSION ADJUDICATION")
print("Records:", len(result))
print("\nREVIEW DECISIONS:")
print(result["review_decision"].value_counts().to_string())
print("\nTRAINING APPROVED:")
print(result["training_approved"].value_counts().to_string())
print("\nSAVED:", output)
