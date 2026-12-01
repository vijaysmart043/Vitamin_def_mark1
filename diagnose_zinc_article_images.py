
import requests
import re
import csv
from pathlib import Path
from html.parser import HTMLParser
from urllib.parse import urljoin

ARTICLES = {
    "PMC7260157": "https://pmc.ncbi.nlm.nih.gov/articles/PMC7260157/",
    "PMC3519260": "https://pmc.ncbi.nlm.nih.gov/articles/PMC3519260/",
    "PMC11979562": "https://pmc.ncbi.nlm.nih.gov/articles/PMC11979562/"
}

OUTPUT_DIR = Path("research/metrics/zinc_expansion")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

OUTPUT_FILE = OUTPUT_DIR / "zinc_html_image_diagnostics.csv"


class ImageReferenceParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.references = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)

        if tag.lower() in ["img", "source"]:
            for key in ["src", "data-src", "srcset", "data-original"]:
                value = attrs.get(key)

                if value:
                    self.references.append({
                        "tag": tag,
                        "attribute": key,
                        "value": value
                    })

        if tag.lower() == "a":
            href = attrs.get("href", "")

            if any(word in href.lower() for word in [
                "fig", "image", ".jpg", ".jpeg", ".png", ".gif"
            ]):
                self.references.append({
                    "tag": tag,
                    "attribute": "href",
                    "value": href
                })


rows = []

for pmcid, url in ARTICLES.items():
    print(f"\n========== {pmcid} ==========")

    try:
        response = requests.get(
            url,
            timeout=40,
            headers={
                "User-Agent": "AcademicResearch/1.0",
                "Accept": "text/html"
            }
        )

        print("HTTP:", response.status_code)
        print("CONTENT TYPE:", response.headers.get("Content-Type"))
        print("HTML SIZE:", len(response.text))

        response.raise_for_status()

        parser = ImageReferenceParser()
        parser.feed(response.text)

        unique = set()

        for item in parser.references:
            absolute_url = urljoin(url, item["value"])

            key = (
                item["tag"],
                item["attribute"],
                absolute_url
            )

            if key in unique:
                continue

            unique.add(key)

            row = {
                "pmcid": pmcid,
                "tag": item["tag"],
                "attribute": item["attribute"],
                "reference": item["value"],
                "absolute_url": absolute_url
            }

            rows.append(row)

            print(
                item["tag"],
                item["attribute"],
                "=>",
                absolute_url
            )

        print("IMAGE REFERENCES FOUND:", len(unique))

    except Exception as error:
        print("FAILED:", error)

with open(
    OUTPUT_FILE,
    "w",
    newline="",
    encoding="utf-8-sig"
) as file:
    fields = [
        "pmcid",
        "tag",
        "attribute",
        "reference",
        "absolute_url"
    ]

    writer = csv.DictWriter(file, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)

print("\n========== DIAGNOSTIC SUMMARY ==========")
print("Total references:", len(rows))
print("Output:", OUTPUT_FILE)
