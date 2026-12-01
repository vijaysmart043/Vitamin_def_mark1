
import hashlib
from pathlib import Path

import pandas as pd
from PIL import Image

candidate_file = Path("research/metrics/new_cdc_candidate_leads.csv")
canonical_file = Path("research/metrics/cdc_canonical_image_register.csv")
download_file = Path("research/metrics/new_cdc_candidate_download_manifest.csv")
existing_file = Path("dataset/external_sources/cdc_phil_review/PHIL_21275_lores.jpg")

candidates = pd.read_csv(candidate_file, dtype=str).fillna("")
canonical = pd.read_csv(canonical_file, dtype=str).fillna("")
downloads = pd.read_csv(download_file, dtype=str).fillna("")

def find_column(df, names):
    for name in names:
        if name in df.columns:
            return name
    return None

canonical_hash_col = find_column(canonical, ["sha256", "image_sha256"])
if not canonical_hash_col:
    raise ValueError(f"SHA-256 column not found: {list(canonical.columns)}")

known_hashes = {
    x.strip().lower()
    for x in canonical[canonical_hash_col].tolist()
    if x.strip() and x.strip().lower() != "nan"
}

rows = []

for _, candidate in candidates.iterrows():
    phil_id = candidate["phil_id"].strip()

    matching = downloads[
        downloads["phil_id"].astype(str).str.strip() == phil_id
    ]

    paths = []

    if not matching.empty:
        for value in matching["local_path"].tolist():
            if value.strip():
                paths.append(Path(value.strip()))

    if phil_id == "21275" and existing_file.exists():
        paths.append(existing_file)

    if not paths:
        rows.append({
            "phil_id": phil_id,
            "target_class": candidate["target_class"],
            "status": "NO_LOCAL_FILE",
        })
        continue

    for path in paths:
        row = {
            "phil_id": phil_id,
            "target_class": candidate["target_class"],
            "local_path": str(path),
        }

        try:
            if not path.exists():
                raise FileNotFoundError(path)

            digest = hashlib.sha256(path.read_bytes()).hexdigest()

            with Image.open(path) as image:
                image.verify()

            with Image.open(path) as image:
                width, height = image.size
                image_format = image.format

            row.update({
                "status": "VALID_IMAGE",
                "format": image_format,
                "width": width,
                "height": height,
                "file_size_bytes": path.stat().st_size,
                "sha256": digest,
                "matches_existing_canonical": digest in known_hashes,
            })

        except Exception as exc:
            row.update({
                "status": "INVALID_IMAGE",
                "error": str(exc),
            })

        rows.append(row)

result = pd.DataFrame(rows)

valid = result[result["status"] == "VALID_IMAGE"].copy()
if not valid.empty:
    duplicate_counts = valid.groupby("sha256")["phil_id"].transform("count")
    valid["candidate_duplicate_group_size"] = duplicate_counts
    result = result.merge(
        valid[["phil_id", "local_path", "candidate_duplicate_group_size"]],
        on=["phil_id", "local_path"],
        how="left"
    )

out = Path("research/metrics/new_cdc_candidate_image_integrity_audit.csv")
out.parent.mkdir(parents=True, exist_ok=True)
result.to_csv(out, index=False, encoding="utf-8-sig")

print("\n========== CANDIDATE IMAGE INTEGRITY ==========")
print("Candidate IDs:", candidates["phil_id"].nunique())
print("Local files inspected:", len(result))
print("Valid images:", (result["status"] == "VALID_IMAGE").sum())
print("Invalid images:", (result["status"] == "INVALID_IMAGE").sum())
print("Missing candidate IDs:",
      result.loc[result["status"] == "NO_LOCAL_FILE", "phil_id"].nunique())
print("Matches existing canonical hashes:",
      result.get("matches_existing_canonical", pd.Series(dtype=bool)).eq(True).sum())

if not valid.empty:
    print("Unique candidate image hashes:", valid["sha256"].nunique())
    print("Duplicate candidate hash groups:")
    duplicates = valid[valid.duplicated("sha256", keep=False)]
    if duplicates.empty:
        print("None")
    else:
        print(duplicates[["phil_id", "sha256"]].to_string(index=False))

print("\nRESULTS:")
print(result.to_string(index=False))
print("\nSaved:", out)
