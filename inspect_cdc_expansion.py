
import csv
import re
import requests
from pathlib import Path
from html import unescape

ids = [14662, 21255, 19452, 28700, 21257, 4001]

output_dir = Path("research/metrics/cdc_expansion")
output_dir.mkdir(parents=True, exist_ok=True)

session = requests.Session()
session.headers.update({"User-Agent": "Mozilla/5.0"})

results = []

for pid in ids:
    url = f"https://wwwn.cdc.gov/phil/Details.aspx?pid={pid}"

    print("\n" + "=" * 65)
    print("PHIL ID:", pid)

    try:
        response = session.get(url, timeout=30)
        response.raise_for_status()
        html = response.text

        title_match = re.search(
            r"<title[^>]*>(.*?)</title>",
            html,
            re.I | re.S
        )

        title = (
            unescape(title_match.group(1)).strip()
            if title_match else ""
        )

        text = re.sub(
            r"<script.*?</script>",
            " ",
            html,
            flags=re.I | re.S
        )
        text = re.sub(
            r"<style.*?</style>",
            " ",
            text,
            flags=re.I | re.S
        )
        text = re.sub(r"<[^>]+>", " ", text)
        text = unescape(text)
        text = re.sub(r"\s+", " ", text).strip()

        caption_match = re.search(
            r"Caption:\s*(.*?)\s*High Resolution:",
            text,
            re.I
        )

        caption = (
            caption_match.group(1).strip()
            if caption_match else "Caption not found"
        )

        print("STATUS:", response.status_code)
        print("TITLE:", title)
        print("CAPTION:", caption)
        print("PAGE TEXT:", text[:2200])

        results.append({
            "phil_id": pid,
            "http_status": response.status_code,
            "page_title": title,
            "caption": caption,
            "page_text": text,
            "source_url": url,
            "training_approved": "No"
        })

    except Exception as error:
        print("ERROR:", error)

        results.append({
            "phil_id": pid,
            "http_status": "ERROR",
            "page_title": "",
            "caption": "",
            "page_text": str(error),
            "source_url": url,
            "training_approved": "No"
        })

output = output_dir / "cdc_expansion_source_details.csv"

with output.open("w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=results[0].keys())
    writer.writeheader()
    writer.writerows(results)

print("\nEXPANSION SUMMARY")
print("Records:", len(results))
print(
    "Successful:",
    sum(str(r["http_status"]) == "200" for r in results)
)
print("Output:", output)
