from pathlib import Path
from urllib.request import Request, urlopen
import csv

records = [
    (1701, "Vitamin A", "Eye photograph"),
    (6180, "Vitamin B complex", "Protein and B deficiency overlap"),
    (19456, "Vitamin B12", "Tongue photograph"),
    (21280, "Vitamin B2", "Facial photograph"),
    (21252, "Vitamin B3", "Tongue photograph"),
    (14662, "Vitamin B3 and C", "Multi-label photograph"),
    (21275, "Vitamin D", "Rickets clinical image"),
    (21277, "Vitamin E", "Muscle histology"),
    (28716, "Vitamin K", "Clinical photograph"),
    (21239, "Iron", "Blood-cell microscopy"),
    (23681, "Protein", "Kwashiorkor clinical photograph"),
]

root = Path("dataset/external_sources/cdc_phil_review")
root.mkdir(parents=True, exist_ok=True)

manifest = []

for image_id, label, modality in records:
    filename = f"PHIL_{image_id}_lores.jpg"
    destination = root / filename

    url = (
        f"https://wwwn.cdc.gov/phil/"
        f"PHIL_Images/{image_id}/{image_id}_lores.jpg"
    )

    try:
        request = Request(
            url,
            headers={"User-Agent": "Mozilla/5.0"}
        )

        with urlopen(request, timeout=45) as response:
            data = response.read()

        if not data.startswith(b"\xff\xd8"):
            raise ValueError("Downloaded content is not a JPEG")

        destination.write_bytes(data)

        status = "Downloaded"
        print(f"OK: {image_id} - {label}")

    except Exception as error:
        status = f"Failed: {error}"
        print(f"FAILED: {image_id} - {error}")

    manifest.append({
        "phil_id": image_id,
        "target_association": label,
        "image_modality": modality,
        "filename": filename,
        "source_url": url,
        "license": "Check CDC record; public-domain attribution required",
        "download_status": status,
        "training_approval": "Pending review"
    })

with open(root / "cdc_manifest.csv", "w", newline="", encoding="utf-8") as file:
    writer = csv.DictWriter(file, fieldnames=manifest[0].keys())
    writer.writeheader()
    writer.writerows(manifest)

print("\nDownload process completed.")
print("Review folder:", root)
print("Manifest:", root / "cdc_manifest.csv")
print("Successful downloads:", sum(
    row["download_status"] == "Downloaded" for row in manifest
))
