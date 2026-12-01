
from pathlib import Path
import hashlib
import pandas as pd
from PIL import Image

ROOT = Path(__file__).resolve().parent
CSV = ROOT / "research" / "metrics" / "consolidated_training_candidate_manifest.csv"

EXPECTED_CLASSES = [
    "Vitamin A deficiency",
    "Vitamin B complex deficiency",
    "Vitamin B12 deficiency",
    "Vitamin B2 deficiency",
    "Vitamin B3 deficiency",
    "Vitamin B9 deficiency",
    "Vitamin C deficiency",
    "Vitamin D deficiency",
    "Vitamin E deficiency",
    "Vitamin K deficiency",
    "Zinc deficiency",
    "Iron deficiency",
    "Biotin deficiency",
    "Protein deficiency",
]

df = pd.read_csv(CSV, dtype=str).fillna("")

print("=" * 70)
print("CONSOLIDATED MANIFEST VALIDATION")
print("=" * 70)

required = [
    "source_record_id", "target_class", "image_path",
    "expected_sha256", "actual_sha256",
    "image_verified", "training_approval_final"
]

missing_columns = [c for c in required if c not in df.columns]
if missing_columns:
    raise ValueError(f"Missing columns: {missing_columns}")

print("Rows:", len(df))
print("Unique source IDs:", df["source_record_id"].nunique())
print("Duplicate IDs:", int(df["source_record_id"].duplicated().sum()))

if len(df) != 50 or df["source_record_id"].nunique() != 50:
    raise ValueError("Manifest must contain exactly 50 unique records.")

# Class coverage
print("\nCLASS COVERAGE")
counts = df["target_class"].value_counts()

for cls in EXPECTED_CLASSES:
    print(f"{cls:32} {int(counts.get(cls, 0)):3}")

unexpected = sorted(set(df["target_class"]) - set(EXPECTED_CLASSES))
print("Unexpected classes:", unexpected)

# Physical image and SHA-256 validation
valid_files = 0
missing_files = []
invalid_files = []
hash_mismatches = []

for _, row in df.iterrows():
    source_id = row["source_record_id"]
    raw_path = row["image_path"].strip()

    if not raw_path:
        missing_files.append((source_id, "EMPTY_PATH"))
        continue

    path = Path(raw_path)
    if not path.is_absolute():
        path = ROOT / path

    if not path.is_file():
        missing_files.append((source_id, str(path)))
        continue

    try:
        with Image.open(path) as img:
            img.verify()

        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        expected = row["expected_sha256"].strip().lower()

        if not expected:
            invalid_files.append((source_id, "MISSING_EXPECTED_HASH"))
            continue

        if digest != expected:
            hash_mismatches.append((source_id, expected, digest))
            continue

        valid_files += 1

    except Exception as exc:
        invalid_files.append((source_id, str(exc)))

print("\nPHYSICAL IMAGE VALIDATION")
print("Valid files with matching SHA-256:", valid_files)
print("Missing files:", len(missing_files))
print("Invalid files:", len(invalid_files))
print("Hash mismatches:", len(hash_mismatches))

for item in missing_files:
    print("MISSING:", item)

for item in invalid_files:
    print("INVALID:", item)

for item in hash_mismatches:
    print("HASH MISMATCH:", item)

# Training gate
approval = df["training_approval_final"].str.strip().str.lower()
approved = int(approval.eq("yes").sum())

print("\nTRAINING GATE")
print("Approved records:", approved)
print("Not approved:", int(approval.eq("no").sum()))
print("Other/blank approval values:", int((~approval.isin(["yes", "no"])).sum()))

# Zinc mapping validation
zinc = df[df["source_record_id"].str.startswith("PMC")]
print("\nZINC VALIDATION")
print("Zinc records:", len(zinc))
print("Zinc target labels correct:",
      int(zinc["target_class"].eq("Zinc deficiency").sum()))
print("Zinc patient groups:", (
    zinc["source_patient_group"].nunique()
    if "source_patient_group" in df.columns else "COLUMN_MISSING"
))


print("\nFINAL RESULT")

technical_integrity_pass = (
    len(df) == 50
    and df["source_record_id"].nunique() == 50
    and valid_files == 50
    and not missing_files
    and not invalid_files
    and not hash_mismatches
    and approved == 0
    and int(approval.eq("no").sum()) == 50
    and not unexpected
)

if technical_integrity_pass:
    print("PASS: All 50 research image files are valid.")
    print("PASS: All 50 SHA-256 hashes match.")
    print("PASS: No missing, invalid or duplicate records.")
    print("PASS: All 14 target class names are valid.")
    print("PASS: No records are approved for training.")
    print("STOP: Training remains blocked pending clinical, patient and rights approval.")
else:
    print("REVIEW REQUIRED: One or more technical validation conditions did not pass.")

print("\nREAD-ONLY CHECK: No files or registers were modified.")
