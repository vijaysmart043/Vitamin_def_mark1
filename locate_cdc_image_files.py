
from pathlib import Path
import pandas as pd

root = Path("dataset/external_sources")
register_path = Path("research/metrics/patient_level_split_register.csv")

df = pd.read_csv(register_path, dtype=str).fillna("")
cdc = df[df["source_family"] == "CDC PHIL"].copy()

extensions = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}

# Index all existing image files under external_sources.
image_files = [
    p for p in root.rglob("*")
    if p.is_file() and p.suffix.lower() in extensions
]

print("IMAGE FILES DISCOVERED:", len(image_files))

results = []

for _, row in cdc.iterrows():
    phil_id = str(row.get("source_record_id", "")).strip()

    matches = [
        p for p in image_files
        if phil_id in p.stem
    ]

    if len(matches) == 1:
        status = "ONE_MATCH"
        selected = str(matches[0])
    elif len(matches) > 1:
        status = "MULTIPLE_MATCHES"
        selected = " | ".join(str(p) for p in matches)
    else:
        status = "NO_MATCH"
        selected = ""

    results.append({
        "phil_id": phil_id,
        "effective_download_status": row.get(
            "effective_download_status", ""
        ),
        "file_match_status": status,
        "match_count": len(matches),
        "matched_paths": selected
    })

    print(
        f"{phil_id}: {status} "
        f"({len(matches)} match(es))"
    )

out = pd.DataFrame(results)

output_path = Path(
    "research/metrics/cdc_image_path_resolution_audit.csv"
)
output_path.parent.mkdir(parents=True, exist_ok=True)
out.to_csv(output_path, index=False)

print("\n========== SUMMARY ==========")
print(out["file_match_status"].value_counts().to_string())
print("\nOUTPUT:", output_path)
print("\nNo files were moved, renamed, or modified.")
