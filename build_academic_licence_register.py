
from pathlib import Path
import pandas as pd

OUT = Path("research/metrics")
OUT.mkdir(parents=True, exist_ok=True)

csv_path = OUT / "academic_use_licence_register.csv"
txt_path = OUT / "academic_use_licence_register.txt"

records = [
    {
        "source_record_id": "1701",
        "target_class": "Vitamin A deficiency",
        "source": "CDC Public Health Image Library",
        "source_url": "https://wwwn.cdc.gov/phil/Details.aspx?pid=1701",
        "licence": "PUBLIC DOMAIN - CDC source statement",
        "attribution": "CDC Public Health Image Library; photographer not identified in current register.",
        "use_conditions": "Retain CDC source attribution. Verify individual page credit before redistribution.",
        "rights_status": "CONDITIONAL_SOURCE_VERIFICATION",
        "academic_use": "NONCOMMERCIAL_COLLEGE_PROJECT",
        "training_approval": "NO"
    },
    {
        "source_record_id": "2435",
        "target_class": "Vitamin D deficiency",
        "source": "CDC Public Health Image Library",
        "source_url": "https://wwwn.cdc.gov/phil/Details.aspx?pid=2435",
        "licence": "PUBLIC DOMAIN - CDC source statement",
        "attribution": "CDC Public Health Image Library; photographer not identified in current register.",
        "use_conditions": "Retain CDC source attribution. Verify individual page credit before redistribution.",
        "rights_status": "CONDITIONAL_SOURCE_VERIFICATION",
        "academic_use": "NONCOMMERCIAL_COLLEGE_PROJECT",
        "training_approval": "NO"
    },
    {
        "source_record_id": "20259",
        "target_class": "Protein deficiency",
        "source": "CDC Public Health Image Library",
        "source_url": "https://wwwn.cdc.gov/PHIL/Details.aspx?pid=20259",
        "licence": "PUBLIC DOMAIN - CDC source statement",
        "attribution": "CDC Public Health Image Library / Robert S. Craig.",
        "use_conditions": "Retain CDC and photographer attribution. Verify individual page credit before redistribution.",
        "rights_status": "CONDITIONAL_SOURCE_VERIFICATION",
        "academic_use": "NONCOMMERCIAL_COLLEGE_PROJECT",
        "training_approval": "NO"
    },
    {
        "source_record_id": "PMC7260157_FIG1",
        "target_class": "Zinc deficiency",
        "source": "Europe PMC / PMC7260157",
        "source_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC7260157/",
        "licence": "CC BY 4.0",
        "attribution": "Cite the article authors, article title, journal and figure number. Confirm author metadata before final citation.",
        "use_conditions": "Attribution required; indicate modifications and link the licence. Check for third-party figure exclusions.",
        "rights_status": "FIGURE_LEVEL_RIGHTS_REVIEW_PENDING",
        "academic_use": "NONCOMMERCIAL_COLLEGE_PROJECT",
        "training_approval": "NO"
    },
    {
        "source_record_id": "PMC3519260_FIG1",
        "target_class": "Zinc deficiency",
        "source": "Europe PMC / PMC3519260",
        "source_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC3519260/",
        "licence": "CC BY-NC-SA 3.0",
        "attribution": "Cite the article authors, article title, journal and Figure 1. Confirm author metadata.",
        "use_conditions": "Attribution and noncommercial use required. Shared adaptations must follow the same or compatible licence. Check figure-level exclusions.",
        "rights_status": "FIGURE_LEVEL_RIGHTS_REVIEW_PENDING",
        "academic_use": "NONCOMMERCIAL_COLLEGE_PROJECT",
        "training_approval": "NO"
    },
    {
        "source_record_id": "PMC3519260_FIG2",
        "target_class": "Zinc deficiency",
        "source": "Europe PMC / PMC3519260",
        "source_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC3519260/",
        "licence": "CC BY-NC-SA 3.0",
        "attribution": "Cite the article authors, article title, journal and Figure 2. Confirm author metadata.",
        "use_conditions": "Attribution and noncommercial use required. Shared adaptations must follow the same or compatible licence. Same patient as Figure 1; keep together.",
        "rights_status": "FIGURE_LEVEL_RIGHTS_REVIEW_PENDING",
        "academic_use": "NONCOMMERCIAL_COLLEGE_PROJECT",
        "training_approval": "NO"
    },
    {
        "source_record_id": "PMC11979562_FIG1",
        "target_class": "Zinc deficiency",
        "source": "Europe PMC / PMC11979562",
        "source_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC11979562/",
        "licence": "CC BY-NC 4.0",
        "attribution": "Cite the article authors, article title, journal and Figure 1. Confirm author metadata.",
        "use_conditions": "Attribution and noncommercial use required. Check figure-level exclusions and record any image modifications.",
        "rights_status": "FIGURE_LEVEL_RIGHTS_REVIEW_PENDING",
        "academic_use": "NONCOMMERCIAL_COLLEGE_PROJECT",
        "training_approval": "NO"
    },
    {
        "source_record_id": "PMC11979562_FIG2",
        "target_class": "Zinc deficiency",
        "source": "Europe PMC / PMC11979562",
        "source_url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC11979562/",
        "licence": "CC BY-NC 4.0",
        "attribution": "Cite the article authors, article title, journal and Figure 2. Confirm author metadata.",
        "use_conditions": "Attribution and noncommercial use required. Same infant as Figure 1; keep together. Check figure-level exclusions.",
        "rights_status": "FIGURE_LEVEL_RIGHTS_REVIEW_PENDING",
        "academic_use": "NONCOMMERCIAL_COLLEGE_PROJECT",
        "training_approval": "NO"
    }
]

df = pd.DataFrame(records)

if df["source_record_id"].duplicated().any():
    raise ValueError("Duplicate source record IDs.")

if len(df) != 8:
    raise ValueError("Expected exactly eight P1 records.")

df["attribution_verified"] = "NO"
df["figure_credit_verified"] = "NO"
df["modification_log_required"] = "YES"
df["review_status"] = "HOLD"

df.to_csv(csv_path, index=False, encoding="utf-8-sig")

lines = [
    "ACADEMIC-USE LICENCE REGISTER",
    "=" * 60,
    "Purpose: Noncommercial college project",
    f"Total records: {len(df)}",
    "",
    "LICENCE DISTRIBUTION:"
]

lines.extend(
    f"{name}: {count}"
    for name, count in df["licence"].value_counts().items()
)

lines += [
    "",
    "RIGHTS REVIEW STATUS:",
    str(df["rights_status"].value_counts().to_dict()),
    "",
    "ATTRIBUTION VERIFIED: 0",
    "FIGURE CREDIT VERIFIED: 0",
    "TRAINING APPROVALS: 0",
    "",
    "IMPORTANT:",
    "Academic use does not automatically resolve third-party rights.",
    "Verify article figure credits and CDC source attribution.",
    "Record all image modifications and preprocessing.",
    "Keep same-patient zinc figure pairs together.",
    "No record is approved for model training.",
    "",
    f"CSV: {csv_path}"
]

txt_path.write_text("\n".join(lines), encoding="utf-8")

print("\n".join(lines))
print("\nACADEMIC LICENCE REGISTER CREATED")

