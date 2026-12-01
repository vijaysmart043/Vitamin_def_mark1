
from pathlib import Path
import pandas as pd

BASE = Path("research/metrics")

rights_path = BASE / "final_source_rights_review_register.csv"
attr_path = BASE / "academic_attribution_checklist.csv"

records = {
    "1701": {
        "provider": "CDC/Nutrition Program",
        "photo_credit": "BLANK_ON_PHIL_SOURCE_PAGE",
        "caption": (
            "CDC PHIL caption identifies vitamin A deficiency "
            "with xerophthalmia and Bitot's spots."
        ),
        "url": "https://wwwn.cdc.gov/phil/Details.aspx?pid=1701",
    },
    "2435": {
        "provider": "CDC",
        "photo_credit": "BLANK_ON_PHIL_SOURCE_PAGE",
        "caption": (
            "CDC PHIL caption identifies nutritional rickets "
            "associated with vitamin D deficiency."
        ),
        "url": "https://wwwn.cdc.gov/phil/Details.aspx?pid=2435",
    },
    "20259": {
        "provider": "CDC/Robert S. Craig",
        "photo_credit": "BLANK_ON_PHIL_SOURCE_PAGE",
        "caption": (
            "CDC PHIL caption describes a young Nigerian child "
            "with marasmic kwashiorkor."
        ),
        "url": "https://wwwn.cdc.gov/phil/Details.aspx?pid=20259",
    },
}

rights = pd.read_csv(rights_path, dtype=str).fillna("")
attr = pd.read_csv(attr_path, dtype=str).fillna("")

for name, df in [("rights", rights), ("attribution", attr)]:
    if "source_record_id" not in df.columns:
        raise ValueError(f"{name}: source_record_id missing")

    if df["source_record_id"].duplicated().any():
        raise ValueError(f"{name}: duplicate source IDs")

    for sid in records:
        if (df["source_record_id"] == sid).sum() != 1:
            raise ValueError(f"{name}: expected exactly one row for {sid}")

rights_backup = BASE / "final_source_rights_before_cdc_page_review.csv"
attr_backup = BASE / "academic_attribution_before_cdc_page_review.csv"

rights.to_csv(rights_backup, index=False, encoding="utf-8-sig")
attr.to_csv(attr_backup, index=False, encoding="utf-8-sig")

for sid, item in records.items():
    mask = rights["source_record_id"] == sid

    rights.loc[mask, "publisher_figure_review"] = (
        "INDIVIDUAL_CDC_PHIL_SOURCE_PAGE_REVIEWED"
    )
    rights.loc[mask, "figure_caption_evidence"] = item["caption"]
    rights.loc[mask, "third_party_credit_review"] = (
        "PHIL_PHOTO_CREDIT_FIELD_BLANK; "
        "NO_INDIVIDUAL_PHOTOGRAPHER_NAMED_ON_PAGE"
    )
    rights.loc[mask, "figure_licence_evidence"] = (
        "INDIVIDUAL_PHIL_PAGE_STATES_PUBLIC_DOMAIN_REUSE_TERMS; "
        "CDC_ATTRIBUTION_REQUIRED; PHIL_LINK_REQUIRED_FOR_ELECTRONIC_USE"
    )
    rights.loc[mask, "figure_rights_source_url"] = item["url"]
    rights.loc[mask, "figure_rights_review_notes"] = (
        "Individual CDC PHIL page inspected. "
        f"Content provider: {item['provider']}. "
        "Separate Photo Credit field is blank. "
        "Do not infer photographer identity from content provider. "
        "PHIL page states public-domain reuse conditions. "
        "Credit CDC, credit photographer if named, and link to PHIL "
        "for electronic use. Retain CDC non-endorsement disclaimer. "
        "Training approval remains NO pending complete review."
    )

    rights.loc[mask, "final_rights_decision"] = "HOLD"
    rights.loc[mask, "training_approval"] = "NO"

    amask = attr["source_record_id"] == sid

    attr.loc[amask, "source_verification_task"] = (
        "INDIVIDUAL_PHIL_PAGE_REVIEWED; "
        "CONTENT_PROVIDER_AND_PHOTO_CREDIT_FIELDS_CHECKED"
    )
    attr.loc[amask, "reviewer_notes"] = (
        f"PHIL page reviewed: {item['url']}. "
        f"Content provider: {item['provider']}. "
        "Photo Credit field blank. "
        "Do not attribute the image to the content provider as photographer. "
        "CDC and PHIL source credit required; link PHIL for electronic use. "
        "Attribution and figure-credit verification remain PENDING "
        "until final reviewer sign-off."
    )

    # Preserve pending verification until final sign-off.
    attr.loc[amask, "attribution_verification_status"] = "PENDING"
    attr.loc[amask, "figure_credit_verification_status"] = "PENDING"
    attr.loc[amask, "training_approval"] = "NO"

rights.to_csv(rights_path, index=False, encoding="utf-8-sig")
attr.to_csv(attr_path, index=False, encoding="utf-8-sig")

print("CDC P1 PAGE VERIFICATION RECORDED")
print("Records reviewed:", len(records))
print("Individual PHIL pages checked: 3")
print("Photo-credit fields: BLANK on all 3 pages")
print("Content provider retained separately from photographer.")
print("Attribution verification: PENDING")
print("Figure-credit verification: PENDING")
print("Rights decisions: HOLD")
print("Training approvals: NO")
print("Rights backup:", rights_backup)
print("Attribution backup:", attr_backup)

print("\nUPDATED CDC RIGHTS RECORDS:")
print(
    rights[rights["source_record_id"].isin(records)][[
        "source_record_id",
        "publisher_figure_review",
        "third_party_credit_review",
        "final_rights_decision",
        "training_approval",
    ]].to_string(index=False)
)
