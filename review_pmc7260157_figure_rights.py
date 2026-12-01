
from pathlib import Path
import pandas as pd

path = Path(
    "research/metrics/final_source_rights_review_register.csv"
)

df = pd.read_csv(path, dtype=str).fillna("")

sid = "PMC7260157_FIG1"
mask = df["source_record_id"] == sid

if mask.sum() != 1:
    raise ValueError("Expected exactly one PMC7260157_FIG1 record.")

backup = path.with_name(
    "final_source_rights_review_before_pmc7260157.csv"
)
df.to_csv(backup, index=False, encoding="utf-8-sig")

updates = {
    "publisher_figure_review": (
        "REVIEWED_PUBLISHER_ARTICLE_PAGE"
    ),
    "figure_caption_evidence": (
        "Figure 1: two side-by-side clinical photographs, "
        "panel A before treatment and panel B after treatment."
    ),
    "third_party_credit_review": (
        "NO_SEPARATE_THIRD_PARTY_CREDIT_VISIBLE_ON_ACCESSIBLE_PUBLISHER_PAGE"
    ),
    "figure_licence_evidence": (
        "ARTICLE_CC_BY_4.0; FIGURE INCLUDED IN ARTICLE PRESENTATION; "
        "NO_SEPARATE_EXCLUSION IDENTIFIED IN ACCESSIBLE PAGE"
    ),
    "figure_rights_source_url": (
        "https://onlinelibrary.wiley.com/doi/full/10.1002/jgf2.303"
    ),
    "figure_rights_review_notes": (
        "Publisher page inspected. Figure 1 caption and article-level "
        "CC BY 4.0 statement identified. No separate third-party credit "
        "visible in the accessible publisher page. Recheck original "
        "publisher PDF and any figure-specific rights notice before "
        "external redistribution."
    ),
}

for column, value in updates.items():
    if column not in df.columns:
        df[column] = ""
    df.loc[mask, column] = value

# Preserve conservative decisions.
df.loc[mask, "final_rights_decision"] = "HOLD"
df.loc[mask, "training_approval"] = "NO"

df.to_csv(path, index=False, encoding="utf-8-sig")

print("PMC7260157 FIGURE RIGHTS REVIEW RECORDED")
print("Source:", sid)
print("Evidence fields updated:", len(updates))
print("Rights decision: HOLD")
print("Training approval: NO")
print("Backup:", backup)

print(
    df.loc[mask, [
        "source_record_id",
        "publisher_figure_review",
        "third_party_credit_review",
        "figure_licence_evidence",
        "final_rights_decision",
        "training_approval",
    ]].to_string(index=False)
)
