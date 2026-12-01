import csv
import re
import requests
from pathlib import Path
from html import unescape

ids = [
    21280, 21282, 21284, 5788, 3990,
    3750, 3751, 3757, 21252,
    19448, 1699, 21277, 28716,
    19455, 19458, 16212, 16213,
    2656, 21239, 19461
]

output_dir = Path("research/metrics/cdc_candidate_collection")
output_dir.mkdir(parents=True, exist_ok=True)

session = requests.Session()
session.headers.update({"User-Agent": "Mozilla/5.0"})

results = []

for pid in ids:
    url = f"https://wwwn.cdc.gov/phil/Details.aspx?pid={pid}"

    print(f"\n{'=' * 55}")
    print(f"PHIL ID: {pid}")

    try:
        response = session.get(url, timeout=30)
        response.raise_for_status()

        html = response.text

        title_match = re.search(
            r"<title[^>]*>(.*?)</title>",
            html,
            re.IGNORECASE | re.DOTALL
        )

        title = unescape(title_match.group(1)).strip() if title_match else ""

        # Convert page HTML into readable text.
        text = re.sub(r"<script.*?</script>", " ", html, flags=re.I | re.S)
        text = re.sub(r"<style.*?</style>", " ", text, flags=re.I | re.S)
        text = re.sub(r"<[^>]+>", " ", text)
        text = unescape(text)
        text = re.sub(r"\s+", " ", text).strip()

        image_match = re.search(
            r"""(?:src|href)\s*=\s*["']([^"']*PHIL_Images[^"']*)["']""",
            html,
            re.I
        )

        image_url = image_match.group(1) if image_match else ""

        print("TITLE:", title)
        print("PAGE TEXT:", text[:1800])
        print("IMAGE URL:", image_url or "Not found")

        results.append({
            "phil_id": pid,
            "http_status": response.status_code,
            "page_title": title,
            "page_text": text,
            "image_url": image_url,
            "manual_clinical_review": "Pending",
            "manual_patient_review": "Pending",
            "training_approved": "No"
        })

    except Exception as error:
        print("ERROR:", error)

        results.append({
            "phil_id": pid,
            "http_status": "ERROR",
            "page_title": "",
            "page_text": str(error),
            "image_url": "",
            "manual_clinical_review": "Pending",
            "manual_patient_review": "Pending",
            "training_approved": "No"
        })

manifest = output_dir / "cdc_candidate_source_details.csv"

with manifest.open("w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=results[0].keys())
    writer.writeheader()
    writer.writerows(results)

print("\nSOURCE DETAIL AUDIT")
print("Records inspected:", len(results))
print("Successful pages:", sum(str(r["http_status"]) == "200" for r in results))
print("Output:", manifest)
