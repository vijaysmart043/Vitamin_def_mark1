
import requests
import csv
import xml.etree.ElementTree as ET
from pathlib import Path

ARTICLES = [
    "PMC7260157",
    "PMC3519260",
    "PMC11979562"
]

OUTPUT_DIR = Path("research/metrics/zinc_expansion")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

OUTPUT_FILE = OUTPUT_DIR / "zinc_europepmc_figure_inventory.csv"

XML_URL = (
    "https://www.ebi.ac.uk/europepmc/webservices/rest/"
)

XHTML = "http://www.w3.org/1999/xhtml"
XLINK = "http://www.w3.org/1999/xlink"

rows = []

for pmcid in ARTICLES:
    print(f"\n========== {pmcid} ==========")

    url = f"{XML_URL}{pmcid}/fullTextXML"

    try:
        response = requests.get(
            url,
            timeout=60,
            headers={"User-Agent": "AcademicResearch/1.0"}
        )

        print("HTTP:", response.status_code)
        print("CONTENT TYPE:", response.headers.get("Content-Type"))
        print("RESPONSE SIZE:", len(response.content))

        response.raise_for_status()

        root = ET.fromstring(response.content)

        title_element = root.find(".//article-title")
        title = (
            " ".join(title_element.itertext()).strip()
            if title_element is not None else ""
        )

        print("ARTICLE TITLE:", title or "NOT FOUND")

        figures = root.findall(".//fig")

        print("FIGURE ELEMENTS:", len(figures))

        for index, figure in enumerate(figures, start=1):
            label_element = figure.find("label")
            caption_element = figure.find("caption")

            label = (
                " ".join(label_element.itertext()).strip()
                if label_element is not None else f"Figure {index}"
            )

            caption = (
                " ".join(caption_element.itertext()).strip()
                if caption_element is not None else ""
            )

            graphics = figure.findall(".//graphic")

            if not graphics:
                print(label, "| NO GRAPHIC URL")

            for graphic in graphics:
                image_href = graphic.attrib.get(
                    f"{{{XLINK}}}href", ""
                )

                row = {
                    "pmcid": pmcid,
                    "article_title": title,
                    "figure_label": label,
                    "figure_caption": caption,
                    "image_filename": image_href,
                    "article_xml_url": url,
                    "training_approval": "No"
                }

                rows.append(row)

                print("\n", label)
                print("CAPTION:", caption[:1000])
                print("IMAGE FILE:", image_href or "NOT FOUND")

        if not figures:
            print("No figure elements found in XML.")

    except Exception as error:
        print("FAILED:", repr(error))

with open(
    OUTPUT_FILE,
    "w",
    newline="",
    encoding="utf-8-sig"
) as file:
    fields = [
        "pmcid",
        "article_title",
        "figure_label",
        "figure_caption",
        "image_filename",
        "article_xml_url",
        "training_approval"
    ]

    writer = csv.DictWriter(file, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)

print("\n========== EUROPE PMC SUMMARY ==========")
print("Articles inspected:", len(ARTICLES))
print("Figure image records:", len(rows))
print("Output:", OUTPUT_FILE)
print("Images downloaded: 0")
print("Training approval: NONE")
