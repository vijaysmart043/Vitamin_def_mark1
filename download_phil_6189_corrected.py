
import requests
import hashlib
from pathlib import Path
from PIL import Image
from io import BytesIO

url = (
    "https://wwwn.cdc.gov/phil///PHIL_Images/"
    "20040914/bf2ea0dd18eb41579d917828f121f147/"
    "6189_lores.jpg"
)

destination = Path(
    "dataset/external_sources/cdc_candidate_downloads/"
    "PHIL_6189_lores.jpg"
)
destination.parent.mkdir(parents=True, exist_ok=True)

response = requests.get(
    url,
    headers={"User-Agent": "AcademicResearchImageAudit/1.0"},
    timeout=45
)
response.raise_for_status()

content = response.content

if not content.startswith(b"\xff\xd8\xff"):
    raise ValueError("Downloaded content is not a JPEG.")

with Image.open(BytesIO(content)) as image:
    image.verify()

with Image.open(BytesIO(content)) as image:
    print("Format:", image.format)
    print("Dimensions:", image.size)

destination.write_bytes(content)

print("Download: SUCCESS")
print("File:", destination)
print("Size:", len(content), "bytes")
print("SHA-256:", hashlib.sha256(content).hexdigest())
