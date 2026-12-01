import csv
import requests
from pathlib import Path

records = {
    2435: "https://wwwn.cdc.gov/phil///phil_images/20021118/22/PHIL_2435_lores.jpg",
    6902: "https://wwwn.cdc.gov/phil///PHIL_Images/20050210/b7796111f9474c618975dec6329256c3/6902_lores.jpg",
    6904: "https://wwwn.cdc.gov/phil///PHIL_Images/20050210/6f406b1291f84f839561124ec8f20757/6904_lores.jpg",
}

image_dir = Path("dataset/external_sources/cdc_verified_collection")
image_dir.mkdir(parents=True, exist_ok=True)

results = []

session = requests.Session()
session.headers.update({"User-Agent": "Mozilla/5.0"})

for phil_id, url in records.items():
    output = image_dir / f"PHIL_{phil_id}_lores.jpg"

    try:
        response = session.get(url, timeout=40)
        response.raise_for_status()

        content_type = response.headers.get("Content-Type", "")

        if not content_type.lower().startswith("image/"):
            raise ValueError(f"Unexpected content type: {content_type}")

        if len(response.content) < 1000:
            raise ValueError("Downloaded file is unexpectedly small")

        output.write_bytes(response.content)

        print(f"DOWNLOADED: {phil_id} ({len(response.content)} bytes)")

        results.append({
            "phil_id": phil_id,
            "image_url": url,
            "download_status": "Downloaded - pending review",
            "local_path": str(output),
            "image_bytes": len(response.content),
            "training_approved": "No"
        })

    except Exception as error:
        print(f"FAILED: {phil_id} - {error}")

        results.append({
            "phil_id": phil_id,
            "image_url": url,
            "download_status": f"Failed: {error}",
            "local_path": "",
            "image_bytes": 0,
            "training_approved": "No"
        })

manifest = Path("research/metrics/cdc_verified_collection/repaired_download_manifest.csv")
manifest.parent.mkdir(parents=True, exist_ok=True)

with manifest.open("w", newline="", encoding="utf-8") as file:
    writer = csv.DictWriter(file, fieldnames=results[0].keys())
    writer.writeheader()
    writer.writerows(results)

print("\nREPAIR SUMMARY")
print("Total:", len(results))
print("Downloaded:", sum(r["download_status"].startswith("Downloaded") for r in results))
print("Manifest:", manifest)
