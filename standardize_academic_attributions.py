
from pathlib import Path
import pandas as pd
import shutil

path = Path("research/metrics/academic_attribution_checklist.csv")
backup = path.with_name("academic_attribution_checklist_before_standardization.csv")

if not path.exists():
    raise FileNotFoundError(path)

if not backup.exists():
    shutil.copy2(path, backup)

df = pd.read_csv(path, dtype=str).fillna("")

attributions = {
    "1701": (
        "Image from CDC Public Health Image Library (PHIL), ID 1701. "
        "Content provider: CDC/Nutrition Program. "
        "Photographer credit not listed on the PHIL record. "
        "Public domain according to the PHIL record. "
        "Source: https://wwwn.cdc.gov/phil/Details.aspx?pid=1701"
    ),
    "2435": (
        "Image from CDC Public Health Image Library (PHIL), ID 2435. "
        "Content provider: CDC. "
        "Photographer credit not listed on the PHIL record. "
        "Public domain according to the PHIL record. "
        "Source: https://wwwn.cdc.gov/phil/Details.aspx?pid=2435"
    ),
    "20259": (
        "Image from CDC Public Health Image Library (PHIL), ID 20259. "
        "Content provider: CDC/Robert S. Craig. "
        "The separate Photo Credit field is blank; Robert S. Craig "
        "is identified here only as the content provider. "
        "Public domain according to the PHIL record. "
        "Source: https://wwwn.cdc.gov/phil/Details.aspx?pid=20259"
    ),
    "PMC7260157_FIG1": (
        "Figure 1 from Kunitomo K. Acquired zinc deficiency. "
        "Journal of General and Family Medicine. 2020;21(3):82-83. "
        "doi:10.1002/jgf2.303. "
        "Article licence: CC BY 4.0 "
        "(https://creativecommons.org/licenses/by/4.0/). "
        "Source: https://pmc.ncbi.nlm.nih.gov/articles/PMC7260157/. "
        "Figure-level rights review pending."
    ),
    "PMC3519260_FIG1": (
        "Figure 1 from Saritha M et al. Acquired zinc deficiency "
        "in an adult female. Indian Journal of Dermatology. "
        "2012;57(6):492-494. doi:10.4103/0019-5154.103073. "
        "Article licence: CC BY-NC-SA 3.0 "
        "(https://creativecommons.org/licenses/by-nc-sa/3.0/). "
        "Source: https://pmc.ncbi.nlm.nih.gov/articles/PMC3519260/. "
        "Figure-level rights review pending."
    ),
    "PMC3519260_FIG2": (
        "Figure 2 from Saritha M et al. Acquired zinc deficiency "
        "in an adult female. Indian Journal of Dermatology. "
        "2012;57(6):492-494. doi:10.4103/0019-5154.103073. "
        "Article licence: CC BY-NC-SA 3.0 "
        "(https://creativecommons.org/licenses/by-nc-sa/3.0/). "
        "Source: https://pmc.ncbi.nlm.nih.gov/articles/PMC3519260/. "
        "Figure-level rights review pending."
    ),
    "PMC11979562_FIG1": (
        "Figure 1 from Grötsch J, Sticherling M. Zinc deficiency-"
        "associated dermatitis in a prematurely born infant. "
        "Journal of the German Society of Dermatology. "
        "2025;23(4):509-512. doi:10.1111/ddg.15637. "
        "Article licence: CC BY-NC 4.0 "
        "(https://creativecommons.org/licenses/by-nc/4.0/). "
        "Source: https://pmc.ncbi.nlm.nih.gov/articles/PMC11979562/. "
        "Figure-level rights review pending."
    ),
    "PMC11979562_FIG2": (
        "Figure 2 from Grötsch J, Sticherling M. Zinc deficiency-"
        "associated dermatitis in a prematurely born infant. "
        "Journal of the German Society of Dermatology. "
        "2025;23(4):509-512. doi:10.1111/ddg.15637. "
        "Article licence: CC BY-NC 4.0 "
        "(https://creativecommons.org/licenses/by-nc/4.0/). "
        "Source: https://pmc.ncbi.nlm.nih.gov/articles/PMC11979562/. "
        "Figure-level rights review pending."
    )
}

if "proposed_attribution_text" not in df.columns:
    raise ValueError("Missing proposed_attribution_text column.")

updated = 0

for source_id, attribution in attributions.items():
    mask = df["source_record_id"] == source_id

    if mask.sum() != 1:
        raise ValueError(
            f"Expected exactly one row for {source_id}; "
            f"found {mask.sum()}"
        )

    df.loc[mask, "proposed_attribution_text"] = attribution
    updated += 1

if len(df) != 8:
    raise ValueError(f"Expected 8 records, found {len(df)}")

if not (df["training_approval"] == "NO").all():
    raise ValueError("Training approval changed unexpectedly.")

df.to_csv(path, index=False, encoding="utf-8-sig")

print("ATTRIBUTION STANDARDIZATION COMPLETE")
print("Records updated:", updated)
print("Backup:", backup)
print("Attribution verification remains:", 
      df["attribution_verification_status"].value_counts().to_dict())
print("Figure-credit verification remains:",
      df["figure_credit_verification_status"].value_counts().to_dict())
print("Training approval:",
      df["training_approval"].value_counts().to_dict())
