
import requests
import csv
import re
from html.parser import HTMLParser
from pathlib import Path

PHIL_IDS = [20259, 23680, 23681, 23682, 23683]

OUTPUT_DIR = Path("research/metrics/protein_expansion")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

class TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        text = data.strip()
        if text:
            self.parts.append(text)

def clean_text(html):
    parser = TextExtractor()
    parser.feed(html)
    return re.sub(r"\s+", " ", " ".join(parser.parts))

results = []

for phil_id in PHIL_IDS:
    url = f"https://wwwn.cdc.gov/PHIL/Details.aspx?pid={phil_id}"

    print(f"\nInspecting PHIL {phil_id}...")

    try:
        response = requests.get(
            url,
            timeout=30,
            headers={"User-Agent": "AcademicResearch/1.0"}
        )

        response.raise_for_status()
        page_text = clean_text(response.text)

        # Extract a bounded section around the caption.
        caption = ""
        match = re.search(
            r"Caption:\s*(.*?)\s*High Resolution:",
            page_text,
            re.IGNORECASE
        )

        if match:
            caption = match.group(1).strip()

        provider = ""
        provider_match = re.search(
            r"Content Provider\(s\):\s*(.*?)\s*Creation Date:",
            page_text,
            re.IGNORECASE
        )
        if provider_match:
            provider = provider_match.group(1).strip()

        copyright_text = ""
        copyright_match = re.search(
            r"Copyright Restrictions:\s*(.*?)\s*Add to My Pictures",
            page_text,
            re.IGNORECASE
        )
        if copyright_match:
            copyright_text = copyright_match.group(1).strip()

        results.append({
            "phil_id": phil_id,
            "http_status": response.status_code,
            "source_url": url,
            "caption": caption,
            "content_provider": provider,
            "copyright_text": copyright_text,
            "patient_group": (
                "PATIENT_GROUP_23680_23683"
                if phil_id in [23680, 23681, 23682, 23683]
                else "PATIENT_20259"
            ),
            "training_approval": "No"
        })

        print("HTTP:", response.status_code)
        print("CAPTION:", caption[:700] if caption else "NOT EXTRACTED")
        print("PROVIDER:", provider or "NOT EXTRACTED")
        print("COPYRIGHT:", copyright_text[:300] or "NOT EXTRACTED")

    except Exception as error:
        print("FAILED:", error)

        results.append({
            "phil_id": phil_id,
            "http_status": "FAILED",
            "source_url": url,
            "caption": "",
            "content_provider": "",
            "copyright_text": "",
            "patient_group": "",
            "training_approval": "No"
        })

output = OUTPUT_DIR / "cdc_protein_expansion_candidates.csv"

with open(output, "w", newline="", encoding="utf-8-sig") as file:
    writer = csv.DictWriter(file, fieldnames=results[0].keys())
    writer.writeheader()
    writer.writerows(results)

print("\n========== PROTEIN EXPANSION SUMMARY ==========")
print("Records inspected:", len(results))
print("Successful pages:", sum(
    str(row["http_status"]) == "200" for row in results
))
print("Saved:", output)
print("IMPORTANT: No images have been approved for training.")
