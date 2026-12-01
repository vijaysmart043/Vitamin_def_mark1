
import pandas as pd
from pathlib import Path

records = [
    {
        "source_id": "PMC7260157_FIG1",
        "pmcid": "PMC7260157",
        "figure": "Figure 1",
        "filename": "PMC7260157_JGF2-21-82-g001.jpg",
        "target_class": "Zinc deficiency",
        "clinical_context": "Acquired zinc deficiency in adult male",
        "modality": "Clinical photograph",
        "patient_group": "ZINC_PATIENT_7260157",
        "temporal_status": "Combined before-and-after panels",
        "label_evidence": "Case report diagnosis; clinical findings and response to treatment",
        "licence": "CC BY 4.0",
        "commercial_use": "Permitted subject to licence conditions",
        "adaptation": "Permitted subject to attribution",
        "figure_credit_review": "No separate credit found in XML; verify article page",
        "review_decision": "Provisional candidate",
    },
    {
        "source_id": "PMC3519260_FIG1",
        "pmcid": "PMC3519260",
        "figure": "Figure 1",
        "filename": "PMC3519260_IJD-57-492-g001.jpg",
        "target_class": "Zinc deficiency",
        "clinical_context": "Acquired zinc deficiency in adult female",
        "modality": "Clinical photograph",
        "patient_group": "ZINC_PATIENT_3519260",
        "temporal_status": "Initial presentation",
        "label_evidence": "Case report diagnosis; perioral and perigenital lesions",
        "licence": "CC BY-NC-SA 3.0",
        "commercial_use": "Non-commercial only",
        "adaptation": "ShareAlike conditions apply",
        "figure_credit_review": "No separate credit found in XML; verify article page",
        "review_decision": "Conditional candidate",
    },
    {
        "source_id": "PMC3519260_FIG2",
        "pmcid": "PMC3519260",
        "figure": "Figure 2",
        "filename": "PMC3519260_IJD-57-492-g002.jpg",
        "target_class": "Zinc deficiency",
        "clinical_context": "Acquired zinc deficiency in adult female",
        "modality": "Clinical photograph",
        "patient_group": "ZINC_PATIENT_3519260",
        "temporal_status": "After zinc therapy",
        "label_evidence": "Same patient; clearance after two weeks of zinc therapy",
        "licence": "CC BY-NC-SA 3.0",
        "commercial_use": "Non-commercial only",
        "adaptation": "ShareAlike conditions apply",
        "figure_credit_review": "No separate credit found in XML; verify article page",
        "review_decision": "Conditional candidate",
    },
    {
        "source_id": "PMC11979562_FIG1",
        "pmcid": "PMC11979562",
        "figure": "Figure 1",
        "filename": "PMC11979562_DDG-23-509-g002.jpg",
        "target_class": "Zinc deficiency",
        "clinical_context": "Zinc deficiency-associated dermatitis in premature infant",
        "modality": "Clinical photograph",
        "patient_group": "ZINC_PATIENT_11979562",
        "temporal_status": "Initial presentation",
        "label_evidence": "Case report diagnosis; dermatitis and oral lesions",
        "licence": "CC BY-NC 4.0",
        "commercial_use": "Non-commercial only",
        "adaptation": "Permitted subject to attribution and licence conditions",
        "figure_credit_review": "No separate credit found in XML; verify article page",
        "review_decision": "Conditional candidate; distinct clinical context",
    },
    {
        "source_id": "PMC11979562_FIG2",
        "pmcid": "PMC11979562",
        "figure": "Figure 2",
        "filename": "PMC11979562_DDG-23-509-g001.jpg",
        "target_class": "Zinc deficiency",
        "clinical_context": "Zinc deficiency-associated dermatitis in premature infant",
        "modality": "Clinical photograph",
        "patient_group": "ZINC_PATIENT_11979562",
        "temporal_status": "After zinc therapy",
        "label_evidence": "Same infant; improvement after zinc substitution",
        "licence": "CC BY-NC 4.0",
        "commercial_use": "Non-commercial only",
        "adaptation": "Permitted subject to attribution and licence conditions",
        "figure_credit_review": "No separate credit found in XML; verify article page",
        "review_decision": "Conditional candidate; distinct clinical context",
    },
]

df = pd.DataFrame(records)

df["training_approval"] = "No"
df["patient_level_split_required"] = "Yes"
df["independent_patient_count"] = 0

for group, indices in df.groupby("patient_group").groups.items():
    df.loc[indices, "independent_patient_count"] = (
        1 if len(indices) else 0
    )

output = Path(
    "research/metrics/zinc_expansion/"
    "zinc_adjudication_register.csv"
)
output.parent.mkdir(parents=True, exist_ok=True)

df.to_csv(output, index=False)

print("========== ZINC ADJUDICATION REGISTER ==========")
print("Figure records:", len(df))
print("Unique patient groups:", df["patient_group"].nunique())
print("\nMODALITIES:")
print(df["modality"].value_counts())
print("\nLICENCES:")
print(df["licence"].value_counts())
print("\nPATIENT GROUPS:")
print(df.groupby("patient_group").size())
print("\nTRAINING APPROVAL:")
print(df["training_approval"].value_counts())
print("Output:", output)
