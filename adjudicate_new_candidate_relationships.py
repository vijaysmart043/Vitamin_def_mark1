
import pandas as pd
from pathlib import Path

source = Path("research/metrics/new_cdc_candidate_leads.csv")
output = Path(
    "research/metrics/new_cdc_candidate_relationship_adjudication.csv"
)

df = pd.read_csv(source, dtype=str).fillna("")

decisions = {
    "6189": (
        "UNCONFIRMED",
        "UNCONFIRMED_PHIL_6189",
        "No independent patient evidence established."
    ),
    "21264": (
        "UNCONFIRMED",
        "UNCONFIRMED_PHIL_21264",
        "No independent patient evidence established."
    ),
    "18894": (
        "UNCONFIRMED",
        "UNCONFIRMED_PHIL_18894",
        "No independent patient evidence established."
    ),
    "3996": (
        "UNCONFIRMED",
        "UNCONFIRMED_PHIL_3996",
        "No independent patient evidence established."
    ),
    "2436": (
        "POSSIBLE_LINK",
        "POSSIBLE_LINK_PHIL_2435_2436",
        "Similar clinical descriptions and same creation year; "
        "patient relationship not established."
    ),
    "21271": (
        "UNKNOWN",
        "UNKNOWN_PATIENT_21271",
        "Same educational article series; patient identity unknown."
    ),
    "21272": (
        "UNKNOWN",
        "UNKNOWN_PATIENT_21272",
        "Same educational article series; patient identity unknown."
    ),
    "21273": (
        "UNKNOWN",
        "UNKNOWN_PATIENT_21273",
        "Same educational article series; patient identity unknown."
    ),
    "21274": (
        "ONE_PATIENT_MULTIPLE_VIEWS",
        "ONE_PATIENT_PHIL_21274",
        "Three chronological X-ray views of one patient's knee."
    ),
    "21275": (
        "UNKNOWN",
        "UNKNOWN_PATIENT_21275",
        "Same educational article series; patient identity unknown."
    ),
    "21276": (
        "UNCONFIRMED",
        "UNCONFIRMED_ADULT_CASE_21276",
        "Adult osteomalacia case; independence not established."
    ),
}

rows = []

for _, record in df.iterrows():
    phil_id = record["phil_id"].strip()

    if phil_id not in decisions:
        continue

    status, group, reason = decisions[phil_id]

    rows.append({
        "phil_id": phil_id,
        "target_class": record["target_class"],
        "relationship_status": status,
        "patient_group_decision": group,
        "decision_reason": reason,
        "training_approved": "No",
    })

result = pd.DataFrame(rows)
result.to_csv(output, index=False, encoding="utf-8-sig")

print("CANDIDATE RELATIONSHIP ADJUDICATION")
print("Records:", len(result))
print("\nRelationship statuses:")
print(result["relationship_status"].value_counts().to_string())
print("\nTraining approved:", (result["training_approved"] == "Yes").sum())
print("\n", result.to_string(index=False))
print("\nSaved:", output)
