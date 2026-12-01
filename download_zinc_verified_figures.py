
import requests
import pandas as pd
import hashlib
from pathlib import Path
from PIL import Image
from io import BytesIO

FIGURES = [
    {
        "pmcid": "PMC7260157",
        "filename": "JGF2-21-82-g001.jpg",
        "licence": "CC BY 4.0",
        "patient_group": "ZINC_PATIENT_7260157",
        "clinical_context": "Acquired zinc deficiency in adult male",
    },
    {
        "pmcid": "PMC3519260",
        "filename": "IJD-57-492-g001.jpg",
        "licence": "CC BY-NC-SA 3.0",
        "patient_group": "ZINC_PATIENT_3519260",
        "clinical_context": "Acquired zinc deficiency in adult female",
    },
    {
        "pmcid": "PMC3519260",
        "filename": "IJD-57-492-g002.jpg",
        "licence": "CC BY-NC-SA 3.0",
        "patient_group": "ZINC_PATIENT_3519260",
        "clinical_context": "Same patient after zinc treatment",
    },
    {
        "pmcid": "PMC11979562",
        "filename": "DDG-23-509-g002.jpg",
        "licence": "CC BY-NC 4.0",
        "patient_group": "ZINC_PATIENT_11979562",
        "clinical_context": "Zinc deficiency dermatitis in premature infant",
    },
    {
        "pmcid": "PMC11979562",
        "filename": "DDG-23-509-g001.jpg",
        "licence": "CC BY-NC 4.0",
        "patient_group": "ZINC_PATIENT_11979562",
        "clinical_context": "Same infant after zinc treatment",
    },
]

BASE_URL = "https://europepmc.org/api/fulltextRepo"

OUTPUT_DIR = Path(
    "dataset/external_sources/zinc_expansion"
)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

MANIFEST = Path(
    "research/metrics/zinc_expansion/"
    "zinc_downloaded_figure_manifest.csv"
)
MANIFEST.parent.mkdir(parents=True, exist_ok=True)

session = requests.Session()
session.headers.update({
    "User-Agent": "VitaminDeficiencyResearch/1.0"
})

records = []

for item in FIGURES:
    pmcid = item["pmcid"]
    filename = item["filename"]

    print(f"\n========== {pmcid} ==========")
    print("FILE:", filename)

    params = {
        "pmcId": pmcid,
        "type": "FILE",
        "fileName": filename,
        "mimeType": "image/jpeg",
        "version": "1",
    }

    record = {
        **item,
        "http_status": "",
        "content_type": "",
        "image_width": "",
        "image_height": "",
        "file_size_bytes": "",
        "sha256": "",
        "download_status": "FAILED",
        "training_approval": "No",
    }

    try:
        response = session.get(
            BASE_URL,
            params=params,
            timeout=60,
        )

        record["http_status"] = response.status_code
        record["content_type"] = response.headers.get(
            "Content-Type", ""
        )

        response.raise_for_status()

        if not record["content_type"].lower().startswith("image/jpeg"):
            raise ValueError("Response is not a JPEG image")

        image_bytes = response.content

        if not image_bytes.startswith(b"\xff\xd8\xff"):
            raise ValueError("JPEG signature verification failed")

        image = Image.open(BytesIO(image_bytes))
        image.verify()

        image = Image.open(BytesIO(image_bytes))
        width, height = image.size

        output_name = f"{pmcid}_{filename}"
        output_path = OUTPUT_DIR / output_name
        output_path.write_bytes(image_bytes)

        sha256 = hashlib.sha256(image_bytes).hexdigest()

        record.update({
            "image_width": width,
            "image_height": height,
            "file_size_bytes": len(image_bytes),
            "sha256": sha256,
            "download_status": "SUCCESS",
            "local_path": str(output_path),
        })

        print("STATUS: SUCCESS")
        print("DIMENSIONS:", width, "x", height)
        print("SIZE:", len(image_bytes), "bytes")
        print("SHA256:", sha256)
        print("SAVED:", output_path)

    except Exception as error:
        print("DOWNLOAD ERROR:", error)
        record["error"] = str(error)

    records.append(record)

df = pd.DataFrame(records)
df.to_csv(MANIFEST, index=False)

print("\n========== DOWNLOAD SUMMARY ==========")
print("Total figure records:", len(df))
print("Successful:", (df["download_status"] == "SUCCESS").sum())
print("Failed:", (df["download_status"] != "SUCCESS").sum())
print("Unique hashes:", df["sha256"].replace("", pd.NA).nunique())
print("Training approval: NONE")
print("Manifest:", MANIFEST)
