
import csv
import hashlib
import requests
from pathlib import Path
from PIL import Image, UnidentifiedImageError
from io import BytesIO

INPUT_CSV = Path(
    "research/metrics/protein_expansion/"
    "cdc_protein_image_urls.csv"
)

IMAGE_DIR = Path(
    "dataset/external_sources/cdc_protein_expansion"
)
IMAGE_DIR.mkdir(parents=True, exist_ok=True)

AUDIT_DIR = Path("research/metrics/protein_expansion")
AUDIT_DIR.mkdir(parents=True, exist_ok=True)

AUDIT_CSV = AUDIT_DIR / "cdc_protein_image_integrity_audit.csv"

with open(INPUT_CSV, "r", encoding="utf-8-sig") as file:
    records = list(csv.DictReader(file))

results = []

for record in records:
    phil_id = record["phil_id"]
    url = record["image_url"]

    print(f"\nDownloading PHIL {phil_id}...")

    result = {
        "phil_id": phil_id,
        "source_url": url,
        "http_status": "",
        "download_status": "FAILED",
        "file_path": "",
        "file_size_bytes": "",
        "format": "",
        "width": "",
        "height": "",
        "sha256": "",
        "training_approval": "No"
    }

    try:
        response = requests.get(
            url,
            timeout=60,
            headers={"User-Agent": "AcademicResearch/1.0"}
        )

        result["http_status"] = response.status_code
        response.raise_for_status()

        image_bytes = response.content

        # Verify that the response is an actual JPEG.
        if not image_bytes.startswith(b"\xff\xd8\xff"):
            raise ValueError(
                "Downloaded content does not have JPEG signature."
            )

        # Verify image decoding and dimensions.
        image = Image.open(BytesIO(image_bytes))
        image.verify()

        image = Image.open(BytesIO(image_bytes))
        image.load()

        if image.format != "JPEG":
            raise ValueError(
                f"Expected JPEG, received {image.format}"
            )

        if image.width <= 0 or image.height <= 0:
            raise ValueError("Invalid image dimensions.")

        output_path = IMAGE_DIR / f"PHIL_{phil_id}.jpg"
        output_path.write_bytes(image_bytes)

        sha256 = hashlib.sha256(image_bytes).hexdigest()

        result.update({
            "download_status": "SUCCESS",
            "file_path": str(output_path),
            "file_size_bytes": len(image_bytes),
            "format": image.format,
            "width": image.width,
            "height": image.height,
            "sha256": sha256
        })

        print("HTTP:", response.status_code)
        print("FORMAT:", image.format)
        print("DIMENSIONS:", image.width, "x", image.height)
        print("SIZE:", len(image_bytes), "bytes")
        print("SHA256:", sha256)
        print("SAVED:", output_path)

    except Exception as error:
        result["error"] = str(error)
        print("FAILED:", error)

    results.append(result)

fieldnames = list(results[0].keys()) if results else []

with open(AUDIT_CSV, "w", newline="", encoding="utf-8-sig") as file:
    writer = csv.DictWriter(file, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(results)

successful = [
    item for item in results
    if item["download_status"] == "SUCCESS"
]

print("\n========== PROTEIN IMAGE AUDIT ==========")
print("Records:", len(results))
print("Successful downloads:", len(successful))
print("Failed downloads:", len(results) - len(successful))
print(
    "Unique SHA-256 hashes:",
    len(set(item["sha256"] for item in successful))
)
print("Audit:", AUDIT_CSV)
print("Training approval: NONE")
