import csv
import requests
from pathlib import Path

records = [
    {
        "phil_id": 1701,
        "documented_subject": "Vitamin A deficiency - xerophthalmia",
        "target_class": "Vitamin A deficiency",
        "multi_label": "No",
        "patient_group": "Unknown",
        "source_url": "https://wwwn.cdc.gov/phil/Details.aspx?pid=1701"
    },
    {
        "phil_id": 6180,
        "documented_subject": "Kwashiorkor with Vitamin B deficiency",
        "target_class": "Protein deficiency",
        "multi_label": "Yes - Protein and B complex",
        "patient_group": "Same patient as PHIL 6188",
        "source_url": "https://wwwn.cdc.gov/phil/Details.aspx?pid=6180"
    },
    {
        "phil_id": 2435,
        "documented_subject": "Nutritional rickets",
        "target_class": "Vitamin D deficiency",
        "multi_label": "No",
        "patient_group": "Unknown",
        "source_url": "https://wwwn.cdc.gov/phil/Details.aspx?pid=2435"
    },
    {
        "phil_id": 21260,
        "documented_subject": "Kwashiorkor - flag sign",
        "target_class": "Protein deficiency",
        "multi_label": "No",
        "patient_group": "Unknown",
        "source_url": "https://wwwn.cdc.gov/phil/Details.aspx?pid=21260"
    },
    {
        "phil_id": 21259,
        "documented_subject": "Kwashiorkor - skin manifestations",
        "target_class": "Protein deficiency",
        "multi_label": "No",
        "patient_group": "Unknown",
        "source_url": "https://wwwn.cdc.gov/phil/Details.aspx?pid=21259"
    },
    {
        "phil_id": 6902,
        "documented_subject": "Kwashiorkor - pedal edema",
        "target_class": "Protein deficiency",
        "multi_label": "No",
        "patient_group": "Same patient as PHIL 6901",
        "source_url": "https://wwwn.cdc.gov/phil/Details.aspx?pid=6902"
    },
    {
        "phil_id": 6904,
        "documented_subject": "Kwashiorkor - flag sign",
        "target_class": "Protein deficiency",
        "multi_label": "No",
        "patient_group": "Unknown",
        "source_url": "https://wwwn.cdc.gov/phil/Details.aspx?pid=6904"
    },
    {
        "phil_id": 6898,
        "documented_subject": "Kwashiorkor - flag sign",
        "target_class": "Protein deficiency",
        "multi_label": "No",
        "patient_group": "Unknown",
        "source_url": "https://wwwn.cdc.gov/phil/Details.aspx?pid=6898"
    }
]

download_dir = Path(
    "dataset/external_sources/cdc_verified_collection"
)
download_dir.mkdir(parents=True, exist_ok=True)

manifest_path = Path(
    "research/metrics/cdc_verified_collection/verified_source_manifest.csv"
)
manifest_path.parent.mkdir(parents=True, exist_ok=True)

session = requests.Session()
session.headers.update({
    "User-Agent": "AcademicResearchDatasetAudit/1.0"
})

for record in records:
    image_id = record["phil_id"]
    image_url = (
        f"https://wwwn.cdc.gov/phil/PHIL_Images/"
        f"{image_id}/{image_id}_lores.jpg"
    )

    filename = f"PHIL_{image_id}_lores.jpg"
    destination = download_dir / filename

    try:
        response = session.get(
            image_url,
            timeout=45
        )
        response.raise_for_status()

        if not response.headers.get("Content-Type", "").startswith("image/"):
            raise ValueError("Response is not identified as an image")

        destination.write_bytes(response.content)

        record["download_status"] = "Downloaded - pending review"
        record["local_path"] = str(destination)
        record["image_bytes"] = len(response.content)

        print(f"DOWNLOADED: {image_id}")

    except Exception as error:
        record["download_status"] = f"Failed: {error}"
        record["local_path"] = ""
        record["image_bytes"] = 0

        print(f"FAILED: {image_id} - {error}")

    record["copyright_review"] = "Pending individual record verification"
    record["clinical_label_review"] = "Pending"
    record["training_approved"] = "No"

with manifest_path.open("w", newline="", encoding="utf-8-sig") as file:
    writer = csv.DictWriter(file, fieldnames=records[0].keys())
    writer.writeheader()
    writer.writerows(records)

print("\nCOLLECTION SUMMARY")
print("Total source records:", len(records))
print(
    "Downloaded:",
    sum(r["download_status"].startswith("Downloaded") for r in records)
)
print("Manifest:", manifest_path)
print("Images:", download_dir)
