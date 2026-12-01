
import pandas as pd
from pathlib import Path

path = Path("research/metrics/patient_level_split_register.csv")
df = pd.read_csv(path, dtype=str).fillna("")

print("\n========== IMAGE PATH VERIFICATION ==========")

checked = 0
exists = 0
missing = 0
empty = 0

for _, row in df.iterrows():
    record = row.get("source_record_id", "")
    family = row.get("source_family", "")

    local_path = row.get("local_path", "").strip()
    image_path = row.get("image_path", "").strip()

    candidates = [p for p in [local_path, image_path] if p]

    if not candidates:
        empty += 1
        print(f"MISSING PATH | {family} | {record}")
        continue

    checked += 1
    found = False

    for candidate in candidates:
        p = Path(candidate)

        if p.exists() and p.is_file():
            found = True
            print(f"FILE EXISTS | {family} | {record} | {p}")
            break

    if found:
        exists += 1
    else:
        missing += 1
        print(f"FILE NOT FOUND | {family} | {record} | {candidates}")

print("\n========== SUMMARY ==========")
print("Records:", len(df))
print("Records with paths checked:", checked)
print("Files found:", exists)
print("Paths pointing to missing files:", missing)
print("Records without a path:", empty)

print("\n========== STATUS CROSS-CHECK ==========")

print(
    pd.crosstab(
        df["effective_download_status"],
        df["source_family"]
    ).to_string()
)

print("\nIMAGE PATH VERIFICATION COMPLETE")
