
from pathlib import Path
import pandas as pd

path = Path(
    "research/metrics/final_source_rights_review_register.csv"
)
df = pd.read_csv(path, dtype=str).fillna("")

reviews = {
    "PMC3519260_FIG1": {
        "caption": (
            "Figure 1(a-b): Perioral and perigenital involvement "
            "by erythema, oozing and crusted lesions."
        ),
        "figure": "Figure 1",
    },
    "PMC3519260_FIG2": {
        "caption": (
            "Figure 2(a-b): Clearance of lesions following "
            "zinc therapy after 2 weeks."
        ),
        "figure": "Figure 2",
    },
}

for sid in reviews:
    if (df["source_record_id"] == sid).sum() != 1:
        raise ValueError(f"Expected exactly one record: {sid}")

backup = path.with_name(
    "final_source_rights_review_before_pmc3519260.csv"
)
df.to_csv(backup, index=False, encoding="utf-8-sig")

for sid, item in reviews.items():
    mask = df["source_record_id"] == sid

    updates = {
        "publisher_figure_review":
            "REVIEWED_PMC_FULL_TEXT_AND_PUBMED_FIGURE_METADATA",
        "figure_caption_evidence": item["caption"],
        "third_party_credit_review":
            "NO_SEPARATE_THIRD_PARTY_CREDIT_IDENTIFIED_IN_ACCESSIBLE_FIGURE_CAPTION",
        "figure_licence_evidence":
            "ARTICLE_LEVEL_CC_BY_NC_SA_3.0_RECORDED; "
            "FIGURE_CAPTION_REVIEWED; FIGURE_LEVEL_EXCLUSIONS "
            "NOT_INDEPENDENTLY_RULED_OUT",
        "figure_rights_source_url":
            "https://pmc.ncbi.nlm.nih.gov/articles/PMC3519260/",
        "figure_rights_review_notes":
            "PMC full-text indexed record and PubMed figure metadata "
            "reviewed. Caption identifies the clinical content. "
            "Both figures depict the same adult patient; Figure 1 "
            "shows initial lesions and Figure 2 shows improvement "
            "after two weeks of zinc therapy. Article-level "
            "CC BY-NC-SA 3.0 recorded. No separate third-party "
            "credit identified in accessible caption text. "
            "Original publisher figure-rights exclusions still "
            "require confirmation. Keep both records in the same "
            "patient-level data split."
    }

    for column, value in updates.items():
        if column not in df.columns:
            df[column] = ""
        df.loc[mask, column] = value

    df.loc[mask, "final_rights_decision"] = "HOLD"
    df.loc[mask, "training_approval"] = "NO"

df.to_csv(path, index=False, encoding="utf-8-sig")

print("PMC3519260 FIGURE RIGHTS REVIEW RECORDED")
print("Records updated:", len(reviews))
print("Patient relationship: SAME PATIENT")
print("Licence: CC BY-NC-SA 3.0 (article level)")
print("Figure-level exclusions: NOT RULED OUT")
print("Rights decisions: HOLD")
print("Training approvals: NO")
print("Backup:", backup)

print(df[df["source_record_id"].isin(reviews)][[
    "source_record_id",
    "publisher_figure_review",
    "figure_caption_evidence",
    "third_party_credit_review",
    "final_rights_decision",
    "training_approval",
]].to_string(index=False))
