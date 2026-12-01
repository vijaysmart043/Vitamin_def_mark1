
from pathlib import Path
import pandas as pd

PRIORITY_FILE = Path(
    "research/metrics/clinical_review_priority_register.csv"
)

SOURCE_FILE = Path(
    "research/metrics/final_record_adjudication_register.csv"
)

OUTPUT_FILE = Path(
    "research/metrics/p1_evidence_review_packet.csv"
)

for file in [PRIORITY_FILE, SOURCE_FILE]:
    if not file.exists():
        raise FileNotFoundError(file)

priority = pd.read_csv(PRIORITY_FILE, dtype=str).fillna("")
source = pd.read_csv(SOURCE_FILE, dtype=str).fillna("")

# Select only P1 records.
p1 = priority[
    priority["review_priority"].str.startswith("P1_")
].copy()

# Keep source records unique.
if source["source_record_id"].duplicated().any():
    raise ValueError(
        "Duplicate source_record_id values in source register. "
        "Resolve before merging."
    )

# Identify useful evidence/provenance columns.
keywords = [
    "source_record_id",
    "target_class",
    "clinical",
    "adjudication",
    "caption",
    "description",
    "evidence",
    "label",
    "licence",
    "license",
    "copyright",
    "attribution",
    "credit",
    "url",
    "patient",
    "figure",
    "context",
    "modality",
    "image_status",
    "local_path",
    "sha256"
]

selected_columns = [
    column for column in source.columns
    if any(word in column.lower() for word in keywords)
]

if "source_record_id" not in selected_columns:
    raise ValueError("Source record ID column not found.")

evidence = source[selected_columns].copy()

packet = p1.merge(
    evidence,
    on="source_record_id",
    how="left",
    suffixes=("_priority", "_source"),
    validate="one_to_one"
)

# Add manual review fields. Leave them blank until reviewed.
manual_fields = [
    "reviewer_diagnosis_verified",
    "reviewer_caption_verified",
    "reviewer_licence_verified",
    "reviewer_figure_credit_verified",
    "reviewer_patient_identity_verified",
    "reviewer_final_decision",
    "reviewer_notes"
]

for field in manual_fields:
    packet[field] = ""

packet["training_approval"] = "NO"

OUTPUT_FILE.parent.mkdir(
    parents=True,
    exist_ok=True
)

packet.to_csv(
    OUTPUT_FILE,
    index=False,
    encoding="utf-8-sig"
)

print("\n========== P1 EVIDENCE REVIEW PACKET ==========")

print("P1 records:", len(packet))

print("\nRECORDS:")
print(
    packet[
        [
            "source_record_id",
            "effective_target_class",
            "review_priority"
        ]
    ].to_string(index=False)
)

print("\nAVAILABLE EVIDENCE FIELDS:")

for column in selected_columns:
    if column != "source_record_id":
        print(column)

print("\nSOURCE RECORDS WITHOUT MATCH:")
print(
    packet[
        packet["effective_target_class"].isna()
    ]["source_record_id"].to_list()
)

print("\nMANUAL REVIEW FIELDS CREATED:", len(manual_fields))

print(
    "Training-approved records:",
    (packet["training_approval"] == "YES").sum()
)

print("\nOUTPUT:", OUTPUT_FILE)
