
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent
METRICS = ROOT / "research" / "metrics"

missing_ids = ["19452", "21255", "28700"]

final = pd.read_csv(
    METRICS / "final_record_adjudication_register.csv",
    dtype=str
).fillna("")

canonical = pd.read_csv(
    METRICS / "cdc_canonical_image_register.csv",
    dtype=str
).fillna("")

print("=" * 75)
print("MISSING IMAGE RECORD INSPECTION")

for record_id in missing_ids:
    print("\n" + "-" * 65)
    print("PHIL:", record_id)

    row = final[final["source_record_id"] == record_id]
    can = canonical[canonical["phil_id"] == record_id]

    if not row.empty:
        cols = [
            "source_record_id",
            "source_family",
            "clinical_proposed_target_class",
            "clinical_evidence_category",
            "clinical_review_decision",
            "assigned_modality_group",
            "physical_file_verified",
            "verified_local_image_path",
            "canonical_path",
            "path_status",
            "final_image_status",
            "outstanding_review_items",
        ]
        cols = [c for c in cols if c in row.columns]
        print("\nFINAL REGISTER:")
        print(row[cols].to_string(index=False))
    else:
        print("No final adjudication record.")

    if not can.empty:
        print("\nCANONICAL REGISTER:")
        print(can.to_string(index=False))
    else:
        print("\nNo canonical image record.")

    print("\nFILES FOUND IN DATASET:")
    matches = []

    for path in (ROOT / "dataset").rglob("*"):
        if path.is_file() and record_id in path.name:
            matches.append(path.relative_to(ROOT))

    if matches:
        for path in matches:
            print(path)
    else:
        print("No matching local files found.")

print("\nINSPECTION COMPLETE — NO FILES MODIFIED")
