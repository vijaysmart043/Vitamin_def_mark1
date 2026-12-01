
from pathlib import Path
import pandas as pd

path = Path(
    "research/metrics/final_source_rights_review_register.csv"
)
df = pd.read_csv(path, dtype=str).fillna("")

reviews = {
    "PMC11979562_FIG1": (
        "Figure 1: Initial clinical presentation of a premature "
        "infant with sharply demarcated erythema, scaling and crusting."
    ),
    "PMC11979562_FIG2": (
        "Figure 2: Clinical appearance of the same infant after "
        "two weeks of zinc substitution."
    ),
}

for sid in reviews:
    if (df["source_record_id"] == sid).sum() != 1:
        raise ValueError(f"Expected exactly one record: {sid}")

backup = path.with_name(
    "final_source_rights_review_before_pmc11979562.csv"
)
df.to_csv(backup, index=False, encoding="utf-8-sig")

for sid, caption in reviews.items():
    mask = df["source_record_id"] == sid

    updates = {
        "publisher_figure_review":
            "REVIEWED_PMC_FULL_TEXT_AND_PUBMED_FIGURE_METADATA",
        "figure_caption_evidence": caption,
        "third_party_credit_review":
            "NO_SEPARATE_THIRD_PARTY_CREDIT_IDENTIFIED_IN_ACCESSIBLE_FIGURE_CAPTION",
        "figure_licence_evidence":
            "ARTICLE_LEVEL_CC_BY_NC_4.0_RECORDED; "
            "FIGURE_CAPTION_REVIEWED; FIGURE_LEVEL_EXCLUSIONS "
            "NOT_INDEPENDENTLY_RULED_OUT",
        "figure_rights_source_url":
            "https://pmc.ncbi.nlm.nih.gov/articles/PMC11979562/",
        "figure_rights_review_notes":
            "PMC full-text and PubMed figure metadata reviewed. "
            "Both figures depict the same premature infant. "
            "Figure 1 shows initial clinical presentation; Figure 2 "
            "shows the infant after zinc substitution. Article-level "
            "CC BY-NC 4.0 recorded. No separate third-party credit "
            "identified in accessible figure caption text. "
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

print("PMC11979562 FIGURE RIGHTS REVIEW RECORDED")
print("Records updated:", len(reviews))
print("Patient relationship: SAME PREMATURE INFANT")
print("Licence: CC BY-NC 4.0 (article level)")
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
