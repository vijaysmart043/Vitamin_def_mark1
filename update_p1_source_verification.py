
from pathlib import Path
import pandas as pd

FILE = Path(
    "research/metrics/p1_manual_reviewer_register.csv"
)

BACKUP = FILE.with_name(
    "p1_manual_reviewer_register_before_source_audit.csv"
)

if not FILE.exists():
    raise FileNotFoundError(FILE)

df = pd.read_csv(FILE, dtype=str).fillna("")

if df["source_record_id"].duplicated().any():
    raise ValueError("Duplicate source IDs found.")

# These are source-level findings, not final training approvals.
evidence = {
    "1701": {
        "diagnosis": "SOURCE_LEVEL_CONFIRMED",
        "caption": "SOURCE_LEVEL_CONFIRMED",
        "licence": "PUBLIC_DOMAIN_SOURCE; CDC ATTRIBUTION",
        "figure_credit": "CDC; photographer not identified",
        "patient": "INDEPENDENCE_NOT_ESTABLISHED",
        "notes": "CDC identifies Vitamin A deficiency/xerophthalmia. "
                 "Single recorded case; independent patient identity "
                 "not established."
    },
    "2435": {
        "diagnosis": "SOURCE_LEVEL_CONFIRMED",
        "caption": "SOURCE_LEVEL_CONFIRMED",
        "licence": "PUBLIC_DOMAIN_SOURCE; CDC ATTRIBUTION",
        "figure_credit": "CDC; photographer not identified",
        "patient": "INDEPENDENCE_NOT_ESTABLISHED",
        "notes": "CDC identifies nutritional rickets associated with "
                 "Vitamin D deficiency. Single recorded case; "
                 "independent patient identity not established."
    },
    "20259": {
        "diagnosis": "SOURCE_LEVEL_CONFIRMED",
        "caption": "SOURCE_LEVEL_CONFIRMED",
        "licence": "PUBLIC_DOMAIN_SOURCE; CDC ATTRIBUTION REQUIRED",
        "figure_credit": "CDC/Robert S. Craig",
        "patient": "INDEPENDENCE_NOT_ESTABLISHED",
        "notes": "CDC caption describes marasmic kwashiorkor. "
                 "No confirmed relationship to PHIL 23680-23683; "
                 "independence is not proven."
    },
    "PMC7260157_FIG1": {
        "diagnosis": "CASE_REPORT_DIAGNOSIS_RECORDED",
        "caption": "FIGURE_CONTEXT_RECORDED",
        "licence": "CC BY 4.0; ARTICLE_LEVEL_TERM",
        "figure_credit": "PENDING_FIGURE_PAGE_VERIFICATION",
        "patient": "SINGLE_CASE; INDEPENDENCE_UNPROVEN",
        "notes": "Acquired zinc deficiency case report, adult male. "
                 "Figure credit requires article-page verification."
    },
    "PMC3519260_FIG1": {
        "diagnosis": "CASE_REPORT_DIAGNOSIS_RECORDED",
        "caption": "FIGURE_CONTEXT_RECORDED",
        "licence": "CC BY-NC-SA 3.0; ARTICLE_LEVEL_TERM",
        "figure_credit": "PENDING_FIGURE_PAGE_VERIFICATION",
        "patient": "SAME_PATIENT_AS_FIG2",
        "notes": "Acquired zinc deficiency, adult female. "
                 "Keep Figure 1 and Figure 2 in the same data partition."
    },
    "PMC3519260_FIG2": {
        "diagnosis": "CASE_REPORT_DIAGNOSIS_RECORDED",
        "caption": "FIGURE_CONTEXT_RECORDED",
        "licence": "CC BY-NC-SA 3.0; ARTICLE_LEVEL_TERM",
        "figure_credit": "PENDING_FIGURE_PAGE_VERIFICATION",
        "patient": "SAME_PATIENT_AS_FIG1",
        "notes": "Same adult female after zinc therapy. "
                 "Keep Figure 1 and Figure 2 in the same data partition."
    },
    "PMC11979562_FIG1": {
        "diagnosis": "CASE_REPORT_DIAGNOSIS_RECORDED",
        "caption": "FIGURE_CONTEXT_RECORDED",
        "licence": "CC BY-NC 4.0; ARTICLE_LEVEL_TERM",
        "figure_credit": "PENDING_FIGURE_PAGE_VERIFICATION",
        "patient": "SAME_PATIENT_AS_FIG2",
        "notes": "Zinc deficiency-associated dermatitis in a premature "
                 "infant. Keep both figures in the same data partition."
    },
    "PMC11979562_FIG2": {
        "diagnosis": "CASE_REPORT_DIAGNOSIS_RECORDED",
        "caption": "FIGURE_CONTEXT_RECORDED",
        "licence": "CC BY-NC 4.0; ARTICLE_LEVEL_TERM",
        "figure_credit": "PENDING_FIGURE_PAGE_VERIFICATION",
        "patient": "SAME_PATIENT_AS_FIG1",
        "notes": "Same premature infant after zinc substitution. "
                 "Keep both figures in the same data partition."
    },
}

if set(df["source_record_id"]) != set(evidence):
    raise ValueError(
        "Reviewer register IDs do not exactly match the expected "
        "eight P1 records."
    )

if not BACKUP.exists():
    df.to_csv(BACKUP, index=False, encoding="utf-8-sig")

columns = {
    "source_audit_diagnosis": "diagnosis",
    "source_audit_caption": "caption",
    "source_audit_licence": "licence",
    "source_audit_figure_credit": "figure_credit",
    "source_audit_patient_relationship": "patient",
    "source_audit_notes": "notes",
}

for column, key in columns.items():
    df[column] = df["source_record_id"].map(
        lambda source_id: evidence[source_id][key]
    )

# Preserve all original reviewer decisions and training approvals.
if not (df["reviewer_final_decision"] == "HOLD").all():
    raise ValueError("Unexpected reviewer decision; stopping.")

if not (df["training_approval"] == "NO").all():
    raise ValueError("Unexpected training approval; stopping.")

df.to_csv(FILE, index=False, encoding="utf-8-sig")

print("\n========== SOURCE AUDIT UPDATE ==========")
print("Records updated:", len(df))
print("Backup:", BACKUP)

for column in columns:
    print(
        column,
        ":",
        df[column].notna().sum(),
        "records"
    )

print("\nREVIEWER DECISIONS:")
print(df["reviewer_final_decision"].value_counts().to_dict())

print("\nTRAINING APPROVAL:")
print(df["training_approval"].value_counts().to_dict())

print("\nSOURCE AUDIT UPDATE COMPLETED")
