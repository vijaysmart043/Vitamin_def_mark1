
import requests
import hashlib
import pandas as pd
from pathlib import Path

ids = [
    "6189", "21264", "18894", "3996",
    "2436", "21271", "21272", "21273",
    "21274", "21276"
]

out_dir = Path("dataset/external_sources/cdc_candidate_downloads")
out_dir.mkdir(parents=True, exist_ok=True)

session = requests.Session()
session.headers.update({
    "User-Agent": "AcademicResearchImageAudit/1.0"
})

results = []

for phil_id in ids:
    url = (
        f"https://wwwn.cdc.gov/phil///PHIL_Images/"
        f"{phil_id}/{phil_id}_lores.jpg"
    )

    destination = out_dir / f"PHIL_{phil_id}_lores.jpg"

    try:
        response = session.get(url, timeout=45)
        response.raise_for_status()

        content = response.content
        content_type = response.headers.get("Content-Type", "")

        if not content.startswith(b"\xff\xd8\xff"):
            raise ValueError(
                f"Response is not a valid JPEG: {content_type}"
            )

        digest = hashlib.sha256(content).hexdigest()
        destination.write_bytes(content)

        results.append({
            "phil_id": phil_id,
            "download_status": "SUCCESS",
            "http_status": response.status_code,
            "content_type": content_type,
            "file_size_bytes": len(content),
            "sha256": digest,
            "local_path": str(destination),
            "source_url": url,
        })

        print(f"SUCCESS: PHIL {phil_id} | {len(content):,} bytes")

    except Exception as exc:
        results.append({
            "phil_id": phil_id,
            "download_status": "FAILED",
            "http_status": "",
            "content_type": "",
            "file_size_bytes": "",
            "sha256": "",
            "local_path": "",
            "source_url": url,
            "error": str(exc),
        })

        print(f"FAILED: PHIL {phil_id} | {exc}")

report = pd.DataFrame(results)
report_path = Path(
    "research/metrics/new_cdc_candidate_download_manifest.csv"
)
report_path.parent.mkdir(parents=True, exist_ok=True)
report.to_csv(report_path, index=False, encoding="utf-8-sig")

print("\n========== DOWNLOAD SUMMARY ==========")
print("Requested:", len(ids))
print("Successful:", (report["download_status"] == "SUCCESS").sum())
print("Failed:", (report["download_status"] == "FAILED").sum())
print("Unique successful hashes:",
      report.loc[
          report["download_status"] == "SUCCESS", "sha256"
      ].nunique())
print("Manifest:", report_path)
