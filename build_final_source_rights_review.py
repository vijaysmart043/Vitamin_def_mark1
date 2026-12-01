
from pathlib import Path
import pandas as pd

root = Path(".")
source = root / "research/metrics/academic_attribution_checklist.csv"
output = root / "research/metrics/final_source_rights_review_register.csv"
report = root / "research/metrics/final_source_rights_review_report.txt"

df = pd.read_csv(source, dtype=str).fillna("")

required = [
    "source_record_id",
    "publication_citation",
    "proposed_attribution_text",
    "licence",
    "use_conditions",
    "attribution_verification_status",
    "figure_credit_verification_status",
    "training_approval",
]

missing = [c for c in required if c not in df.columns]
if missing:
    raise ValueError(f"Missing required columns: {missing}")

if len(df) != 8 or df["source_record_id"].nunique() != 8:
    raise ValueError("Expected exactly 8 unique P1 source records.")

records = []

for _, row in df.iterrows():
    sid = row["source_record_id"]
    licence = row["licence"]
    is_cdc = sid in {"1701", "2435", "20259"}

    if is_cdc:
        source_licence_status = (
            "PUBLIC_DOMAIN_RECORDED_IN_PHIL_SOURCE_METADATA"
        )
        reuse_conditions = (
            "Educational use recorded; credit CDC and PHIL; "
            "credit photographer if identified; link PHIL for electronic use."
        )
        figure_rights_status = (
            "SOURCE_LEVEL_PUBLIC_DOMAIN_RECORDED"
        )
        additional_review = (
            "Recheck individual PHIL copyright field and source-page credits "
            "before external redistribution."
        )

    elif licence == "CC BY 4.0":
        source_licence_status = "ARTICLE_LEVEL_CC_BY_4.0_RECORDED"
        reuse_conditions = (
            "Attribution required; identify modifications and link licence. "
            "Commercial reuse is permitted by this licence, subject to its terms."
        )
        figure_rights_status = (
            "FIGURE_LEVEL_THIRD_PARTY_EXCLUSIONS_NOT_RULED_OUT"
        )
        additional_review = (
            "Inspect the original article figure credit and any third-party "
            "rights notice before reuse."
        )

    elif licence == "CC BY-NC-SA 3.0":
        source_licence_status = "ARTICLE_LEVEL_CC_BY_NC_SA_3.0_RECORDED"
        reuse_conditions = (
            "Noncommercial use only; attribution required. "
            "Adaptations must comply with ShareAlike requirements."
        )
        figure_rights_status = (
            "FIGURE_LEVEL_THIRD_PARTY_EXCLUSIONS_NOT_RULED_OUT"
        )
        additional_review = (
            "Inspect figure-level credits and exclusions. Keep both figures "
            "grouped as images of the same patient."
        )

    elif licence == "CC BY-NC 4.0":
        source_licence_status = "ARTICLE_LEVEL_CC_BY_NC_4.0_RECORDED"
        reuse_conditions = (
            "Noncommercial use only; attribution required; indicate "
            "modifications and link the licence."
        )
        figure_rights_status = (
            "FIGURE_LEVEL_THIRD_PARTY_EXCLUSIONS_NOT_RULED_OUT"
        )
        additional_review = (
            "Inspect figure-level credits and exclusions. Keep both figures "
            "grouped as images of the same infant."
        )

    else:
        source_licence_status = "UNCLASSIFIED_LICENCE_REQUIRES_REVIEW"
        reuse_conditions = "Do not reuse until licence terms are verified."
        figure_rights_status = "UNRESOLVED"
        additional_review = "Manual source and rights review required."

    records.append({
        "source_record_id": sid,
        "publication_citation": row["publication_citation"],
        "licence": licence,
        "source_licence_status": source_licence_status,
        "reuse_conditions": reuse_conditions,
        "proposed_attribution": row["proposed_attribution_text"],
        "attribution_verification": row["attribution_verification_status"],
        "figure_credit_verification": row["figure_credit_verification_status"],
        "figure_rights_status": figure_rights_status,
        "additional_review_required": additional_review,
        "academic_project_use": "NONCOMMERCIAL_COLLEGE_PROJECT",
        "training_approval": "NO",
        "final_rights_decision": "HOLD",
    })

result = pd.DataFrame(records)

if not (result["training_approval"] == "NO").all():
    raise ValueError("Unexpected training approval.")

if not (result["final_rights_decision"] == "HOLD").all():
    raise ValueError("Unexpected rights decision.")

result.to_csv(output, index=False, encoding="utf-8-sig")

lines = [
    "FINAL SOURCE RIGHTS REVIEW REPORT",
    "=" * 65,
    f"Total records: {len(result)}",
    f"CDC PHIL records: {(result['source_licence_status'].str.startswith('PUBLIC_DOMAIN')).sum()}",
    f"CC BY 4.0 records: {(result['licence'] == 'CC BY 4.0').sum()}",
    f"CC BY-NC-SA 3.0 records: {(result['licence'] == 'CC BY-NC-SA 3.0').sum()}",
    f"CC BY-NC 4.0 records: {(result['licence'] == 'CC BY-NC 4.0').sum()}",
    "",
    "FIGURE RIGHTS STATUS:",
]

for status, count in result["figure_rights_status"].value_counts().items():
    lines.append(f"{status}: {count}")

lines.extend([
    "",
    "ATTRIBUTION VERIFICATION:",
    str(result["attribution_verification"].value_counts().to_dict()),
    "",
    "FIGURE-CREDIT VERIFICATION:",
    str(result["figure_credit_verification"].value_counts().to_dict()),
    "",
    "FINAL RIGHTS DECISIONS:",
    str(result["final_rights_decision"].value_counts().to_dict()),
    "",
    "TRAINING APPROVAL:",
    str(result["training_approval"].value_counts().to_dict()),
    "",
    "IMPORTANT LIMITATIONS:",
    "- Article-level licences do not automatically establish figure-level rights.",
    "- CDC source-level public-domain records still require attribution.",
    "- Third-party figure exclusions must be checked before reuse.",
    "- Before/after images of the same patient must remain grouped.",
    "- This register does not constitute legal advice.",
    "- No image is approved for model training by this report.",
    "",
    f"CSV: {output}",
])

report.write_text("\n".join(lines), encoding="utf-8")

print("\n".join(lines))
print("\nRIGHTS REGISTER CREATED")
print("CSV:", output)
print("TXT:", report)
