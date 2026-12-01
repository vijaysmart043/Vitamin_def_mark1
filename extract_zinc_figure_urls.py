
import requests
import re
import csv
from pathlib import Path
from html import unescape
from urllib.parse import urljoin

ARTICLES = {
    "PMC7260157": {
        "target": "Acquired zinc deficiency",
        "license": "CC BY 4.0",
        "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC7260157/"
    },
    "PMC3519260": {
        "target": "Acquired zinc deficiency",
        "license": "CC BY-NC-SA 3.0",
        "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC3519260/"
    },
    "PMC11979562": {
        "target": "Transient zinc deficiency associated with prematurity",
        "license": "CC BY-NC 4.0",
        "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC11979562/"
    }
}

OUTPUT_DIR = Path("research/metrics/zinc_expansion")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

OUTPUT_FILE = OUTPUT_DIR / "zinc_candidate_figure_urls.csv"

headers = {
    "User-Agent": "AcademicResearch/1.0"
}

rows = []

for pmcid, article in ARTICLES.items():
    print(f"\nInspecting {pmcid}")
    print("Title:", article["target"])
    print("Licence:", article["license"])

    try:
        response = requests.get(
            article["url"],
            headers=headers,
            timeout=40
        )
        response.raise_for_status()

        html = unescape(response.text)

        # Find direct PMC figure-image URLs.
        matches = re.findall(
            r"""https?://cdn\.ncbi\.nlm\.nih\.gov/pmc/blobs/[^"' <>\)]+""",
            html,
            flags=re.IGNORECASE
        )

        # Also inspect relative figure-image paths.
        relative_matches = re.findall(
            r"""["']([^"']*/pmc/blobs/[^"']+\.(?:jpg|jpeg|png))["']""",
            html,
            flags=re.IGNORECASE
        )

        image_urls = []

        for item in matches + relative_matches:
            item = item.rstrip(";,")
            absolute_url = urljoin(article["url"], item)

            if re.search(r"\.(jpg|jpeg|png)$", absolute_url, re.I):
                if absolute_url not in image_urls:
                    image_urls.append(absolute_url)

        if not image_urls:
            print("No direct figure URLs extracted.")

        for image_url in image_urls:
            print(image_url)

            rows.append({
                "pmcid": pmcid,
                "article_title": article["target"],
                "license": article["license"],
                "article_url": article["url"],
                "figure_image_url": image_url,
                "training_approval": "No"
            })

        print("Figure image URLs found:", len(image_urls))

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
        "article_title",
        "license",
        "article_url",
        "figure_image_url",
        "training_approval"
    ]

    writer = csv.DictWriter(file, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)

print("\n========== ZINC FIGURE EXTRACTION ==========")
print("Articles inspected:", len(ARTICLES))
print("Figure URLs found:", len(rows))
print("Output:", OUTPUT_FILE)
print("Images downloaded: 0")
print("Training approval: NONE")
