import csv
import requests
from pathlib import Path

ids = [
    21280, 21282, 21284, 5788, 3990,
    3750, 3751, 3757, 21252,
    19448, 1699, 21277, 28716,
    19455, 19458, 16212, 16213,
    2656, 21239, 19461
]

output_dir = Path("dataset/external_sources/cdc_candidate_collection")
output_dir.mkdir(parents=True, exist_ok=True)

manifest_dir = Path("research/metrics/cdc_candidate_collection")
manifest_dir.mkdir(parents=True, exist_ok=True)

session = requests.Session()
session.headers.update({"User-Agent": "Mozilla/5.0"})

results = []

for pid in ids:
    url = f"https://wwwn.cdc.gov/phil/PHIL_Images/{pid}/{pid}_lores.jpg"
    output = output_dir / f"PHIL_{pid}_lores.jpg"

    try:
        response = session.get(url, timeout=40)
        response.raise_for_status()

        content_type = response.headers.get("Content-Type", "")

        if not content_type.lower().startswith("image/"):
            raise ValueError(f"Not an image: {content_type}")

        if not response.content.startswith(b"\xff\xd8\xff"):
            raise ValueError("Downloaded content is not a JPEG file")

        if len(response.content) < 1000:
            raise ValueError("File is unexpectedly small")

        output.write_bytes(response.content)

        print(f"DOWNLOADED: PHIL {pid} ({len(response.content)} bytes)")

        status = "Downloaded - pending source review"

    except Exception as error:
        print(f"FAILED: PHIL {pid} - {error}")
        status = f"Failed: {error}"

    results.append({
        "phil_id": pid,
        "source_url": url,
        "download_status": status,
        "local_path": str(output) if status.startswith("Downloaded") else "",
        "image_bytes": len(response.content) if status.startswith("Downloaded") else 0,
        "clinical_label_review": "Pending",
        "image_type_review": "Pending",
        "patient_identity_review": "Pending",
        "training_approved": "No"
    })

manifest = manifest_dir / "candidate_download_manifest.csv"

with manifest.open("w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=results[0].keys())
    writer.writeheader()
    writer.writerows(results)

downloaded = sum(
    row["download_status"].startswith("Downloaded")
    for row in results
)

print("\nDOWNLOAD SUMMARY")
print("Total candidates:", len(ids))
print("Downloaded:", downloaded)
print("Failed:", len(ids) - downloaded)
print("Manifest:", manifest)
print("Image directory:", output_dir)
