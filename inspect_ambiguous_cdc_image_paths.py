
from pathlib import Path
import hashlib
import pandas as pd

root = Path("dataset/external_sources")
audit_path = Path(
    "research/metrics/cdc_image_path_resolution_audit.csv"
)

audit = pd.read_csv(audit_path, dtype=str).fillna("")
ambiguous = audit[
    audit["file_match_status"] == "MULTIPLE_MATCHES"
]

print("\n========== AMBIGUOUS CDC IMAGE REVIEW ==========")

for _, row in ambiguous.iterrows():
    phil_id = row["phil_id"]

    print(f"\nPHIL ID: {phil_id}")

    paths = [
        Path(p.strip())
        for p in row["matched_paths"].split("|")
        if p.strip()
    ]

    for path in paths:
        if not path.exists():
            print("FILE NOT FOUND:", path)
            continue

        sha = hashlib.sha256(path.read_bytes()).hexdigest()

        print("PATH:", path)
        print("SIZE:", path.stat().st_size)
        print("SHA256:", sha)

        try:
            from PIL import Image
            with Image.open(path) as img:
                print("DIMENSIONS:", img.size)
                print("FORMAT:", img.format)
        except Exception as exc:
            print("IMAGE READ ERROR:", exc)

        print("-" * 50)

print("\nAMBIGUOUS RECORDS INSPECTED:", len(ambiguous))
