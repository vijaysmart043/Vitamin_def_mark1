
import requests
import pandas as pd
import xml.etree.ElementTree as ET
from pathlib import Path
import time

ARTICLES = [
    "PMC7260157",
    "PMC3519260",
    "PMC11979562",
]

BASE = "https://www.ebi.ac.uk/europepmc/webservices/rest"
XLINK = "{http://www.w3.org/1999/xlink}href"

OUTPUT = Path(
    "research/metrics/zinc_expansion/"
    "zinc_final_licence_provenance_audit.csv"
)
OUTPUT.parent.mkdir(parents=True, exist_ok=True)

session = requests.Session()
session.headers.update({
    "User-Agent": "VitaminDeficiencyResearch/1.0"
})

records = []

for pmcid in ARTICLES:
    print(f"\n========== {pmcid} ==========")

    root = None

    for attempt in range(1, 4):
        try:
            response = session.get(
                f"{BASE}/{pmcid}/fullTextXML",
                timeout=40
            )
            response.raise_for_status()
            root = ET.fromstring(response.content)
            break
        except Exception as error:
            print(f"Attempt {attempt} failed:", error)
            if attempt < 3:
                time.sleep(3)

    if root is None:
        print("ARTICLE XML: NOT RETRIEVED")
        records.append({
            "pmcid": pmcid,
            "xml_status": "FAILED",
            "training_approval": "No",
        })
        continue

    def clean(element):
        if element is None:
            return ""
        return " ".join(" ".join(element.itertext()).split())

    title = clean(root.find(".//article-title"))
    copyright_statement = clean(
        root.find(".//copyright-statement")
    )
    copyright_year = clean(root.find(".//copyright-year"))
    copyright_holder = clean(root.find(".//copyright-holder"))

    print("TITLE:", title)
    print("COPYRIGHT STATEMENT:", copyright_statement or "Not found")
    print("COPYRIGHT YEAR:", copyright_year or "Not found")
    print("COPYRIGHT HOLDER:", copyright_holder or "Not found")

    licences = []

    for licence in root.findall(".//license"):
        licence_url = licence.attrib.get(XLINK, "")
        licence_text = clean(licence)

        licences.append({
            "url": licence_url,
            "text": licence_text,
        })

        print("\nLICENCE URL:", licence_url or "Not supplied")
        print("LICENCE TEXT:", licence_text[:1500] or "Not supplied")

    figures = root.findall(".//fig")

    for figure in figures:
        label = clean(figure.find("label"))
        caption = clean(figure.find("caption"))
        figure_credit = clean(figure.find("attrib"))

        for graphic in figure.findall(".//graphic"):
            filename = graphic.attrib.get(XLINK, "")

            records.append({
                "pmcid": pmcid,
                "article_title": title,
                "figure": label,
                "image_filename": filename,
                "caption": caption,
                "figure_specific_credit": figure_credit,
                "copyright_statement": copyright_statement,
                "copyright_year": copyright_year,
                "copyright_holder": copyright_holder,
                "licence_urls": " | ".join(
                    item["url"] for item in licences
                ),
                "licence_text": " | ".join(
                    item["text"] for item in licences
                ),
                "xml_status": "SUCCESS",
                "training_approval": "No",
            })

            print("\nFIGURE:", label)
            print("FILE:", filename)
            print("CAPTION:", caption)
            print(
                "FIGURE CREDIT:",
                figure_credit or "No separate figure credit found"
            )

    if not figures:
        print("WARNING: No figure elements found")

df = pd.DataFrame(records)
df.to_csv(OUTPUT, index=False)

print("\n========== FINAL AUDIT ==========")
print("Figure records:", len(df))
print("Articles retrieved:", df["pmcid"].nunique() if not df.empty else 0)
print("Training approval: NONE")
print("Output:", OUTPUT)
