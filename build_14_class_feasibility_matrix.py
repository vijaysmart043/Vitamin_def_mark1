
import pandas as pd

classes = [
    {
        "target_class": "Vitamin A deficiency",
        "record_ids": "1701",
        "evidence": "Explicit CDC attribution",
        "modality": "Clinical photograph",
        "patient_status": "One recorded case; independence unproven",
        "assessment": "VERY LIMITED",
        "next_action": "Find more independently documented clinical cases."
    },
    {
        "target_class": "Vitamin B complex deficiency",
        "record_ids": "6180",
        "evidence": "Combined Vitamin B and protein deficiency",
        "modality": "Clinical photograph",
        "patient_status": "Same infant as PHIL 6188",
        "assessment": "NOT VALIDATED AS SINGLE CLASS",
        "next_action": "Find independently labelled B-complex-only cases."
    },
    {
        "target_class": "Vitamin B12 deficiency",
        "record_ids": "16212;16213;19455;19458",
        "evidence": "Two nonspecific morphology records; indirect and strong disease associations",
        "modality": "Microscopy / histopathology",
        "patient_status": "Patient identities unknown",
        "assessment": "WEAK / MODALITY-SPECIFIC",
        "next_action": "Find confirmed B12 cases with clinically specific labels."
    },
    {
        "target_class": "Vitamin B2 deficiency",
        "record_ids": "3990;5788;21280;21282;21284",
        "evidence": "Three stronger source-associated candidates; two possible cases",
        "modality": "Clinical photographs",
        "patient_status": "Patient identities unknown",
        "assessment": "PROMISING BUT LIMITED",
        "next_action": "Verify captions, patients and independent cases."
    },
    {
        "target_class": "Vitamin B3 deficiency",
        "record_ids": "3750;3751;3757;21252;21255;28700",
        "evidence": "Four explicit CDC candidates; two expansion records requiring review",
        "modality": "Clinical and pathology images",
        "patient_status": "Patient identities unknown",
        "assessment": "PROMISING BUT MODALITY-SPLIT REQUIRED",
        "next_action": "Review expansion images and verify patient identity."
    },
    {
        "target_class": "Vitamin B9 deficiency",
        "record_ids": "",
        "evidence": "No validated record in current inventory",
        "modality": "None established",
        "patient_status": "No patient cases established",
        "assessment": "NO VERIFIED SOURCE",
        "next_action": "Find licensed, clinically documented folate-deficiency images."
    },
    {
        "target_class": "Vitamin C deficiency",
        "record_ids": "1699;19448;19452",
        "evidence": "Two explicit CDC clinical candidates; one histopathology candidate requiring review",
        "modality": "Clinical and histopathology",
        "patient_status": "Patient identities unknown",
        "assessment": "LIMITED / MODALITY-SPECIFIC",
        "next_action": "Review the histopathology record and find more independent cases."
    },
    {
        "target_class": "Vitamin D deficiency",
        "record_ids": "2435",
        "evidence": "Explicit CDC attribution; nutritional rickets",
        "modality": "Clinical photograph",
        "patient_status": "One recorded case; independence unproven",
        "assessment": "VERY LIMITED",
        "next_action": "Find additional clinically documented cases."
    },
    {
        "target_class": "Vitamin E deficiency",
        "record_ids": "21277",
        "evidence": "Explicit CDC attribution",
        "modality": "Muscle histopathology",
        "patient_status": "Patient identity unknown",
        "assessment": "MODALITY-SPECIFIC; VERY LIMITED",
        "next_action": "Find additional verified Vitamin E cases and compatible images."
    },
    {
        "target_class": "Vitamin K deficiency",
        "record_ids": "28716",
        "evidence": "Explicit CDC attribution",
        "modality": "Clinical photograph",
        "patient_status": "Patient identity unknown",
        "assessment": "VERY LIMITED",
        "next_action": "Find additional independently documented cases."
    },
    {
        "target_class": "Zinc deficiency",
        "record_ids": "PMC7260157_FIG1;PMC3519260_FIG1;PMC3519260_FIG2;PMC11979562_FIG1;PMC11979562_FIG2",
        "evidence": "Published case-report diagnoses and clinical findings",
        "modality": "Clinical photographs",
        "patient_status": "Three patient cases; two have before/after images",
        "assessment": "CONDITIONAL; THREE CASES ONLY",
        "next_action": "Check figure permissions and find more independent cases."
    },
    {
        "target_class": "Iron deficiency",
        "record_ids": "2656;21239",
        "evidence": "One explicit iron-store laboratory finding; one disease-associated blood morphology record",
        "modality": "Bone marrow and blood microscopy",
        "patient_status": "Patient identities unknown",
        "assessment": "MODALITY-SPECIFIC; VERY LIMITED",
        "next_action": "Verify clinical context and find additional confirmed cases."
    },
    {
        "target_class": "Biotin deficiency",
        "record_ids": "",
        "evidence": "No validated record in current inventory",
        "modality": "None established",
        "patient_status": "No patient cases established",
        "assessment": "NO VERIFIED SOURCE",
        "next_action": "Find licensed images with confirmed nutritional biotin deficiency."
    },
    {
        "target_class": "Protein deficiency",
        "record_ids": "6180;6902;21259;21260;20259;23680;23681;23682;23683;6898;6904",
        "evidence": "Kwashiorkor and marasmic kwashiorkor records; includes combined, possible-linked and group-photo records",
        "modality": "Clinical photographs",
        "patient_status": "Repeated views, possible overlap and group photographs; independent cases not established",
        "assessment": "PROMISING SOURCE MATERIAL; REVIEW REQUIRED",
        "next_action": "Exclude group photos, resolve overlap and verify usable patient cases."
    }
]

df = pd.DataFrame(classes)

df["record_count"] = df["record_ids"].apply(
    lambda x: len(x.split(";")) if x else 0
)

df["training_approved_records"] = 0

output = "research/metrics/14_class_feasibility_matrix.csv"
df.to_csv(output, index=False)

print("\n========== 14-CLASS FEASIBILITY MATRIX ==========")
print("Target classes:", len(df))
print("Classes with at least one listed record:", (df["record_count"] > 0).sum())
print("Classes without verified records:", (df["record_count"] == 0).sum())

print("\nCLASS-BY-CLASS SUMMARY:")
print(
    df[
        ["target_class", "record_count", "assessment"]
    ].to_string(index=False)
)

print("\nTRAINING APPROVAL:")
print("Approved records: 0")
print("No class is approved for model training by this matrix.")

print("\nOUTPUT:", output)
print("========== MATRIX COMPLETE ==========")
