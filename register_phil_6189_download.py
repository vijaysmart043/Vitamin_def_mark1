
import pandas as pd
from pathlib import Path
import hashlib

manifest = Path(
    "research/metrics/new_cdc_candidate_download_manifest.csv"
)
image = Path(
    "dataset/external_sources/cdc_candidate_downloads/PHIL_6189_lores.jpg"
)

if not image.exists():
    raise FileNotFoundError(image)

digest = hashlib.sha256(image.read_bytes()).hexdigest()

df = pd.read_csv(manifest, dtype=str).fillna("")
df = df[df["phil_id"] != "6189"].copy()

record = {
    "phil_id": "6189",
    "download_status": "SUCCESS",
    "http_status": "200",
    "content_type": "image/jpeg",
    "file_size_bytes": str(image.stat().st_size),
    "sha256": digest,
    "local_path": str(image),
    "source_url": (
        "https://wwwn.cdc.gov/phil///PHIL_Images/"
        "20040914/bf2ea0dd18eb41579d917828f121f147/"
        "6189_lores.jpg"
    ),
}

df = pd.concat([df, pd.DataFrame([record])], ignore_index=True)
df.to_csv(manifest, index=False, encoding="utf-8-sig")

print("PHIL 6189 manifest corrected.")
print("Manifest records:", len(df))
print("Successful downloads:", (df["download_status"] == "SUCCESS").sum())
print("Failed downloads:", (df["download_status"] == "FAILED").sum())
print("SHA-256:", digest)
