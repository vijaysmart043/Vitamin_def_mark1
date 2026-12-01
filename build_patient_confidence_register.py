import pandas as pd

SOURCE = "research/metrics/cross_source_master_inventory.csv"
OUTPUT = "research/metrics/patient_group_confidence_register.csv"

df = pd.read_csv(SOURCE, dtype=str).fillna("")

confirmed_groups = {
    "PATIENT_GROUP_6180_6188":
        "CDC captions confirm the same infant; PHIL 6188 is a follow-up.",
    "PATIENT_GROUP_6901_6902":
        "CDC caption confirms both records show the same child.",
    "PATIENT_GROUP_23680_23681_23682_23683":
        "CDC captions explicitly identify four views of the same patient.",
    "ZINC_PATIENT_3519260":
        "Two figures from the same published patient case, including before/after images.",
    "ZINC_PATIENT_11979562":
        "Two figures from the same infant case, including before/after images."
}

single_case_groups = {
    "PATIENT_1701":
        "One recorded case; independence from other records is not established.",
    "PATIENT_2435":
        "One recorded case; independence from other records is not established.",
    "PATIENT_20259":
        "Separate CDC record; no link identified to the 23680-23683 patient, but independence is not proven.",
    "ZINC_PATIENT_7260157":
        "One published case; no multi-image patient group established.",
    "ONE_PATIENT_PHIL_21274":
        "Three chronological X-ray views are contained in this one patient's knee record. Treat as one patient-level case; independence from other records is not established."
}

group_photo_groups = {
    "GROUP_PHOTO_6903":
        "Group photograph; individual patient identities are unknown.",
    "GROUP_PHOTO_6904":
        "Group photograph; individual patient identities are unknown."
}

possible_groups = {
    "POSSIBLE_CASE_21259_21260":
        "Possible relationship between PHIL 21259 and 21260; not confirmed. Keep together conservatively to prevent leakage.",
    "POSSIBLE_CASE_2435_2436":
        "Possible relationship between PHIL 2435 and 2436 based on similar clinical descriptions and creation year; not confirmed. Keep together conservatively to prevent leakage."
}

two_child_group = "PATIENT_GROUP_6898_6899"

results = []

for _, row in df.iterrows():
    original_group = row.get("source_patient_group", "").strip()
    group = original_group
    record_id = row.get("source_record_id", "").strip()
    family = row.get("source_family", "").strip()

    # Conservative split grouping only; this does not confirm same-patient identity.
    if family == "CDC PHIL" and record_id in {"2435", "2436"}:
        group = "POSSIBLE_CASE_2435_2436"

    if group in confirmed_groups:
        confidence = "CONFIRMED_SAME_PATIENT_RELATIONSHIP"
        reason = confirmed_groups[group]
        eligibility = "Conditional; same-patient split required"

    elif group == two_child_group:
        confidence = "CONFIRMED_RELATIONSHIP_GROUP_PHOTOGRAPH"
        reason = (
            "PHIL 6899 is a closer view of a child in PHIL 6898; "
            "PHIL 6898 contains two children."
        )
        eligibility = "Exclude from ordinary single-patient classification"

    elif group in group_photo_groups:
        confidence = "GROUP_PHOTOGRAPH_IDENTITIES_UNKNOWN"
        reason = group_photo_groups[group]
        eligibility = "Exclude from ordinary single-patient classification"

    elif group in possible_groups:
        confidence = "POSSIBLE_LINK_CONSERVATIVE_GROUP"
        reason = possible_groups[group]
        eligibility = "Hold for patient-identity review"

    elif group in single_case_groups:
        confidence = "SINGLE_CASE_RECORDED_INDEPENDENCE_UNPROVEN"
        reason = single_case_groups[group]
        eligibility = "Conditional; do not count as proven independent patient"

    elif group.startswith("UNKNOWN_"):
        confidence = "UNKNOWN_PATIENT_IDENTITY"
        reason = (
            "No verified patient relationship. Separate record ID "
            "does not establish an independent patient."
        )
        eligibility = "Hold; patient-level verification required"

    elif group.startswith("UNCONFIRMED_"):
        confidence = "SINGLE_CASE_RECORDED_INDEPENDENCE_UNPROVEN"
        reason = (
            "A source-specific case identifier exists, but independent "
            "patient identity has not been established. Keep on hold "
            "and do not count as a proven independent patient."
        )
        eligibility = "Conditional; do not count as proven independent patient"

    else:
        confidence = "UNCLASSIFIED_REQUIRES_REVIEW"
        reason = "No matching patient-group rule; manual review required."
        eligibility = "Hold"

    results.append({
        "source_family": family,
        "source_record_id": record_id,
        "phil_id": row.get("phil_id", ""),
        "pmcid": row.get("pmcid", ""),
        "figure": row.get("figure", ""),
        "source_patient_group_original": original_group,
        "source_patient_group": group,
        "patient_group_confidence": confidence,
        "patient_relationship_reason": reason,
        "single_patient_classifier_eligibility": eligibility,
        "image_download_status": row.get("image_download_status", ""),
        "training_approved": "No"
    })

out = pd.DataFrame(results)

if len(out) != len(df):
    raise ValueError("Output row count does not match master inventory.")

if out.duplicated(["source_family", "source_record_id"]).any():
    raise ValueError("Duplicate source records detected.")

if out["training_approved"].ne("No").any():
    raise ValueError("Unexpected training approval value.")

pair = out[
    out["source_record_id"].isin(["2435", "2436"])
]
if len(pair) != 2 or pair["source_patient_group"].nunique() != 1:
    raise ValueError("PHIL 2435/2436 conservative grouping validation failed.")

out.to_csv(OUTPUT, index=False)

print("\n========== PATIENT CONFIDENCE AUDIT ==========")
print("Master records:", len(df))
print("Output records:", len(out))
print("Unique source records:", out["source_record_id"].nunique())

print("\nCONFIDENCE CATEGORIES:")
print(out["patient_group_confidence"].value_counts().to_string())

print("\nRECORDS BY GROUP:")
print(
    out.groupby("source_patient_group")
    .size()
    .sort_values(ascending=False)
    .to_string()
)

print("\nPHIL 2435/2436 CONSERVATIVE GROUP:")
print(
    pair[
        [
            "source_record_id",
            "source_patient_group_original",
            "source_patient_group",
            "patient_group_confidence"
        ]
    ].to_string(index=False)
)

print("\nPHIL 21274 REVIEW:")
print(
    out.loc[
        out["source_record_id"] == "21274",
        [
            "source_patient_group",
            "patient_group_confidence",
            "patient_relationship_reason"
        ]
    ].to_string(index=False)
)

print("\nTRAINING APPROVAL:")
print(out["training_approved"].value_counts().to_string())

print("\nOUTPUT:", OUTPUT)
print("Master inventory unchanged.")
print("========== AUDIT COMPLETE ==========")

