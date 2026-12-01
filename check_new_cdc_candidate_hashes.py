
import pandas as pd
import hashlib
from pathlib import Path

root = Path("dataset/external_sources")
candidate_file = Path("research/metrics/new_cdc_candidate_leads.csv")
canonical_file = Path("research/metrics/cdc_canonical_image_register.csv")

if not candidate_file.exists():
    raise FileNotFoundError(candidate_file)

if not canonical_file.exists():
    raise FileNotFoundError(canonical_file)

candidates = pd.read_csv(candidate_file, dtype=str).fillna("")
canonical = pd.read_csv(canonical_file, dtype=str).fillna("")

def find_column(df, options):
    for option in options:
        if option in df.columns:
            return option
    return None

id_col = find_column(canonical, ["phil_id", "source_record_id", "source_id"])
hash_col = find_column(canonical, ["sha256", "image_sha256"])
path_col = find_column(canonical, ["canonical_path", "local_path", "image_path", "path"])

if not id_col or not hash_col:
    raise ValueError(
        "Cannot identify PHIL ID and SHA-256 columns in canonical register. "
        f"Columns: {list(canonical.columns)}"
    )

def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

files = [
    p for p in root.rglob("*")
    if p.is_file() and p.suffix.lower() in
    {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"}
] if root.exists() else []

file_hashes = {}
for p in files:
    try:
        file_hashes[p] = sha256(p)
    except OSError:
        pass

known_hashes = set(
    canonical[hash_col].astype(str).str.strip().str.lower()
) - {"", "nan"}

rows = []

for _, candidate in candidates.iterrows():
    phil_id = str(candidate["phil_id"]).strip()
    matches = [
        p for p in files
        if phil_id in p.name
    ]

    for p in matches:
        digest = file_hashes.get(p, "")
        rows.append({
            "phil_id": phil_id,
            "target_class": candidate["target_class"],
            "local_file": str(p),
            "sha256": digest,
            "hash_matches_existing_canonical": (
                digest.lower() in known_hashes if digest else False
            ),
            "status": "LOCAL_FILE_FOUND",
        })

    if not matches:
        rows.append({
            "phil_id": phil_id,
            "target_class": candidate["target_class"],
            "local_file": "",
            "sha256": "",
            "hash_matches_existing_canonical": False,
            "status": "NO_LOCAL_FILE",
        })

result = pd.DataFrame(rows)

out = Path("research/metrics/new_cdc_candidate_hash_audit.csv")
out.parent.mkdir(parents=True, exist_ok=True)
result.to_csv(out, index=False, encoding="utf-8-sig")

print("NEW CDC CANDIDATE HASH AUDIT")
print("Candidate IDs:", candidates["phil_id"].nunique())
print("Local image files:", (result["status"] == "LOCAL_FILE_FOUND").sum())
print("Missing candidate files:", (result["status"] == "NO_LOCAL_FILE").sum())
print("Matches to existing canonical hashes:",
      result["hash_matches_existing_canonical"].sum())

print("\nRESULTS:")
print(result.to_string(index=False))
print("\nSaved:", out)
