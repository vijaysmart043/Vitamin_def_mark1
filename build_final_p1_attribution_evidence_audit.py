
from pathlib import Path
import pandas as pd

BASE = Path("research/metrics")

ATTRIBUTION_FILE = BASE / "academic_attribution_checklist.csv"
RIGHTS_FILE = BASE / "final_source_rights_review_register.csv"
VISUAL_FILE = BASE / "p1_consolidated_review_status.csv"

OUTPUT_CSV = BASE / "final_p1_attribution_evidence_audit.csv"
OUTPUT_REPORT = BASE / "final_p1_attribution_evidence_audit_report.txt"

EXPECTED_IDS = [
    "1701",
    "2435",
    "20259",
    "PMC7260157_FIG1",
    "PMC3519260_FIG1",
    "PMC3519260_FIG2",
    "PMC11979562_FIG1",
    "PMC11979562_FIG2",
]


def load_register(path, register_name):
    if not path.exists():
        raise FileNotFoundError(
            f"{register_name} register not found: {path}"
        )

    df = pd.read_csv(path, dtype=str).fillna("")

    if "source_record_id" not in df.columns:
        raise ValueError(
            f"{register_name}: source_record_id column missing"
        )

    df["source_record_id"] = (
        df["source_record_id"].astype(str).str.strip()
    )

    if df["source_record_id"].duplicated().any():
        duplicates = df.loc[
            df["source_record_id"].duplicated(keep=False),
            "source_record_id"
        ].tolist()

        raise ValueError(
            f"{register_name}: duplicate source IDs: {duplicates}"
        )

    missing = sorted(set(EXPECTED_IDS) - set(df["source_record_id"]))

    if missing:
        raise ValueError(
            f"{register_name}: missing expected IDs: {missing}"
        )

    return df[
        df["source_record_id"].isin(EXPECTED_IDS)
    ].copy()


def require_columns(df, columns, register_name):
    missing = sorted(set(columns) - set(df.columns))

    if missing:
        raise ValueError(
            f"{register_name}: missing columns: {missing}"
        )


def nonempty(value):
    return bool(str(value).strip())


def pending(value):
    return str(value).strip().upper() in {
        "",
        "PENDING",
        "NOT_VERIFIED",
        "UNKNOWN",
    }


def normalize(value):
    return str(value).strip().upper()


# ---------------------------------------------------------
# 1. Load registers
# ---------------------------------------------------------

attribution = load_register(
    ATTRIBUTION_FILE,
    "Academic attribution"
)

rights = load_register(
    RIGHTS_FILE,
    "Final source rights"
)

visual = load_register(
    VISUAL_FILE,
    "P1 visual review"
)


# ---------------------------------------------------------
# 2. Validate source schemas
# ---------------------------------------------------------

require_columns(
    attribution,
    [
        "source_record_id",
        "target_class",
        "source",
        "source_url",
        "licence",
        "use_conditions",
        "publication_citation",
        "proposed_attribution_text",
        "attribution_verification_status",
        "figure_credit_verification_status",
        "modification_log_required",
        "modification_record",
        "reviewer_notes",
    ],
    "Academic attribution",
)

require_columns(
    rights,
    [
        "source_record_id",
        "licence",
        "source_licence_status",
        "publisher_figure_review",
        "third_party_credit_review",
        "figure_licence_evidence",
        "figure_rights_source_url",
        "final_rights_decision",
        "training_approval",
    ],
    "Final source rights",
)

require_columns(
    visual,
    [
        "source_record_id",
        "image_status",
        "reviewer_visual_decision",
        "training_approval",
    ],
    "P1 visual review",
)


# ---------------------------------------------------------
# 3. Rename columns BEFORE merging
# ---------------------------------------------------------

attribution = attribution.rename(
    columns={
        "licence": "attribution_licence",
        "training_approval": "attribution_training_approval",
    }
)

rights = rights.rename(
    columns={
        "licence": "rights_licence",
        "training_approval": "rights_training_approval",
    }
)

visual = visual.rename(
    columns={
        "training_approval": "visual_training_approval",
    }
)


# ---------------------------------------------------------
# 4. Select relevant columns
# ---------------------------------------------------------

attribution_columns = [
    "source_record_id",
    "target_class",
    "source",
    "source_url",
    "attribution_licence",
    "use_conditions",
    "publication_citation",
    "proposed_attribution_text",
    "attribution_verification_status",
    "figure_credit_verification_status",
    "modification_log_required",
    "modification_record",
    "reviewer_notes",
    "attribution_training_approval",
]

rights_columns = [
    "source_record_id",
    "rights_licence",
    "source_licence_status",
    "publisher_figure_review",
    "third_party_credit_review",
    "figure_licence_evidence",
    "figure_rights_source_url",
    "final_rights_decision",
    "rights_training_approval",
]

visual_columns = [
    "source_record_id",
    "image_status",
    "reviewer_visual_decision",
    "visual_training_approval",
]


# ---------------------------------------------------------
# 5. Merge with one-to-one validation
# ---------------------------------------------------------

audit = attribution[attribution_columns].merge(
    rights[rights_columns],
    on="source_record_id",
    how="inner",
    validate="one_to_one",
)

audit = audit.merge(
    visual[visual_columns],
    on="source_record_id",
    how="inner",
    validate="one_to_one",
)

if len(audit) != len(EXPECTED_IDS):
    raise ValueError(
        f"Expected {len(EXPECTED_IDS)} records; got {len(audit)}"
    )

if audit["source_record_id"].nunique() != len(EXPECTED_IDS):
    raise ValueError("Duplicate IDs detected after merging")


# ---------------------------------------------------------
# 6. Record-by-record evidence checks
# ---------------------------------------------------------

results = []

for _, row in audit.iterrows():

    sid = row["source_record_id"]

    flags = []

    citation_ok = nonempty(row["publication_citation"])
    attribution_text_ok = nonempty(
        row["proposed_attribution_text"]
    )
    source_url_ok = nonempty(row["source_url"])
    conditions_ok = nonempty(row["use_conditions"])

    source_review_ok = nonempty(
        row["publisher_figure_review"]
    )

    credit_review_ok = nonempty(
        row["third_party_credit_review"]
    )

    licence_evidence_ok = nonempty(
        row["figure_licence_evidence"]
    )

    rights_url_ok = nonempty(
        row["figure_rights_source_url"]
    )

    licence_match = (
        str(row["attribution_licence"]).strip()
        == str(row["rights_licence"]).strip()
    )

    attribution_status = row[
        "attribution_verification_status"
    ]

    figure_status = row[
        "figure_credit_verification_status"
    ]

    rights_status = normalize(
        row["final_rights_decision"]
    )

    rights_training = normalize(
        row["rights_training_approval"]
    )

    attribution_training = normalize(
        row["attribution_training_approval"]
    )

    visual_training = normalize(
        row["visual_training_approval"]
    )

    visual_decision = normalize(
        row["reviewer_visual_decision"]
    )

    # Evidence completeness
    if not citation_ok:
        flags.append("PUBLICATION_CITATION_MISSING")

    if not attribution_text_ok:
        flags.append("PROPOSED_ATTRIBUTION_MISSING")

    if not source_url_ok:
        flags.append("SOURCE_URL_MISSING")

    if not conditions_ok:
        flags.append("REUSE_CONDITIONS_MISSING")

    if not source_review_ok:
        flags.append("SOURCE_REVIEW_NOT_RECORDED")

    if not credit_review_ok:
        flags.append("FIGURE_CREDIT_REVIEW_NOT_RECORDED")

    if not licence_evidence_ok:
        flags.append("LICENCE_EVIDENCE_MISSING")

    if not rights_url_ok:
        flags.append("RIGHTS_SOURCE_URL_MISSING")

    if not licence_match:
        flags.append("LICENCE_MISMATCH")

    # Human sign-off must remain explicit
    if pending(attribution_status):
        flags.append("ATTRIBUTION_SIGNOFF_PENDING")

    if pending(figure_status):
        flags.append("FIGURE_CREDIT_SIGNOFF_PENDING")

    # Preserve safety controls
    if rights_status != "HOLD":
        flags.append("RIGHTS_DECISION_NOT_HOLD")

    if rights_training != "NO":
        flags.append("RIGHTS_TRAINING_APPROVAL_NOT_NO")

    if attribution_training != "NO":
        flags.append("ATTRIBUTION_TRAINING_APPROVAL_NOT_NO")

    if visual_training != "NO":
        flags.append("VISUAL_TRAINING_APPROVAL_NOT_NO")

    if visual_decision != "HOLD":
        flags.append("VISUAL_DECISION_NOT_HOLD")

    results.append({
        "source_record_id": sid,
        "source_family": (
            "CDC PHIL" if sid.isdigit() else "Europe PMC"
        ),
        "citation_present": citation_ok,
        "proposed_attribution_present": attribution_text_ok,
        "source_url_present": source_url_ok,
        "reuse_conditions_present": conditions_ok,
        "source_review_recorded": source_review_ok,
        "figure_credit_review_recorded": credit_review_ok,
        "licence_evidence_recorded": licence_evidence_ok,
        "rights_source_url_present": rights_url_ok,
        "licence_consistent": licence_match,
        "attribution_status": attribution_status,
        "figure_credit_status": figure_status,
        "rights_decision": rights_status,
        "rights_training_approval": rights_training,
        "visual_decision": visual_decision,
        "audit_flags": (
            "; ".join(flags)
            if flags
            else "NO_STRUCTURAL_FLAGS"
        ),
    })


result_df = pd.DataFrame(results)


# ---------------------------------------------------------
# 7. Save audit outputs
# ---------------------------------------------------------

result_df.to_csv(
    OUTPUT_CSV,
    index=False,
    encoding="utf-8-sig",
)


# ---------------------------------------------------------
# 8. Generate readable report
# ---------------------------------------------------------

lines = []

lines.append("=" * 68)
lines.append("FINAL P1 ATTRIBUTION EVIDENCE AUDIT")
lines.append("=" * 68)

lines.append(f"Records audited: {len(result_df)}")
lines.append(
    f"Unique source IDs: {result_df['source_record_id'].nunique()}"
)

lines.append("")
lines.append("SOURCE FAMILIES:")
lines.append(
    result_df["source_family"].value_counts().to_string()
)

lines.append("")
lines.append("EVIDENCE COMPLETENESS:")

check_columns = [
    "citation_present",
    "proposed_attribution_present",
    "source_url_present",
    "reuse_conditions_present",
    "source_review_recorded",
    "figure_credit_review_recorded",
    "licence_evidence_recorded",
    "rights_source_url_present",
    "licence_consistent",
]

for column in check_columns:
    count = int(result_df[column].sum())

    lines.append(
        f"{column}: {count}/{len(result_df)}"
    )

lines.append("")
lines.append("ATTRIBUTION STATUS:")
lines.append(
    result_df["attribution_status"].value_counts().to_string()
)

lines.append("")
lines.append("FIGURE-CREDIT STATUS:")
lines.append(
    result_df["figure_credit_status"].value_counts().to_string()
)

lines.append("")
lines.append("RIGHTS DECISIONS:")
lines.append(
    result_df["rights_decision"].value_counts().to_string()
)

lines.append("")
lines.append("RECORD-LEVEL RESULTS:")

for _, row in result_df.iterrows():
    lines.append(
        f"{row['source_record_id']} "
        f"({row['source_family']}): "
        f"{row['audit_flags']}"
    )

lines.append("")
lines.append("FINAL SAFETY CHECK:")

lines.append(
    "Rights HOLD: "
    f"{(result_df['rights_decision'] == 'HOLD').sum()}"
    f"/{len(result_df)}"
)

lines.append(
    "Training NO: "
    f"{(result_df['rights_training_approval'] == 'NO').sum()}"
    f"/{len(result_df)}"
)

lines.append(
    "No attribution or figure-credit status was changed."
)

lines.append(
    "No training approval or dataset partition was changed."
)

lines.append(
    "This audit checks register consistency, not legal clearance."
)

report_text = "\n".join(lines)

OUTPUT_REPORT.write_text(
    report_text,
    encoding="utf-8"
)

print(report_text)

print("")
print("CSV:", OUTPUT_CSV)
print("REPORT:", OUTPUT_REPORT)
print("")
print("FINAL P1 ATTRIBUTION EVIDENCE AUDIT COMPLETE")
