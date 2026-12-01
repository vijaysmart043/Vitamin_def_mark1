
import requests
import re
import csv
from pathlib import Path
from html import unescape
from urllib.parse import urljoin

PHIL_IDS = [20259, 23680, 23681, 23682, 23683]

OUTPUT = Path(
    "research/metrics/protein_expansion/"
    "cdc_protein_image_urls.csv"
)
OUTPUT.parent.mkdir(parents=True, exist_ok=True)

rows = []

for phil_id in PHIL_IDS:
    page_url = (
        f"https://wwwn.cdc.gov/PHIL/Details.aspx?pid={phil_id}"
    )

    print(f"\nPHIL {phil_id}")

    try:
        response = requests.get(
            page_url,
            timeout=30,
            headers={"User-Agent": "AcademicResearch/1.0"}
        )
        response.raise_for_status()

        html = response.text

        # Extract image source attributes from the page.
        matches = re.findall(
            r"""(?:src|data-src)\s*=\s*["']([^"']+)["']""",
            html,
            flags=re.IGNORECASE
        )

        image_urls = []

        for item in matches:
            item = unescape(item).replace("&amp;", "&")
            absolute_url = urljoin(page_url, item)

            if "PHIL_Images" in absolute_url:
                if absolute_url not in image_urls:
                    image_urls.append(absolute_url)

        if not image_urls:
            print("No PHIL_Images URL found in image attributes.")

        for image_url in image_urls:
            print(image_url)

            rows.append({
                "phil_id": phil_id,
                "page_url": page_url,
                "image_url": image_url,
                "training_approval": "No"
            })

    except Exception as error:
        print("FAILED:", error)

with open(OUTPUT, "w", newline="", encoding="utf-8-sig") as file:
    writer = csv.DictWriter(
        file,
        fieldnames=[
            "phil_id",
            "page_url",
            "image_url",
            "training_approval"
        ]
    )
    writer.writeheader()
    writer.writerows(rows)

print("\n========== IMAGE URL EXTRACTION ==========")
print("Image URLs found:", len(rows))
print("Saved:", OUTPUT)

