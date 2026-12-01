
import requests
import pandas as pd
import xml.etree.ElementTree as ET
from pathlib import Path

ARTICLES = [
    "PMC7260157",
    "PMC3519260",
    "PMC11979562",
]

BASE = "https://www.ebi.ac.uk/europepmc/webservices/rest"
XLINK = "{http://www.w3.org/1999/xlink}href"

OUTPUT = Path(
    "research/metrics/zinc_expansion/"
    "zinc_figure_access_licence_audit.csv"
)
OUTPUT.parent.mkdir(parents=True, exist_ok=True)

session = requests.Session()
session.headers.update({
    "User-Agent": "VitaminDeficiencyResearch/1.0"
})

records = []

for pmcid in ARTICLES:
    print(f"\n========== {pmcid} ==========")

    xml_url = f"{BASE}/{pmcid}/fullTextXML"

    try:
        response = session.get(xml_url, timeout=30)
        response.raise_for_status()
        root = ET.fromstring(response.content)

        title = " ".join(
            root.findtext(".//article-title", default="").split()
        )

        print("ARTICLE:", title)

        # Inspect licence and permissions text
        licence_elements = root.findall(".//license")
        licence_texts = []

        for element in licence_elements:
            text_value = " ".join(
                " ".join(element.itertext()).split()
            )
            href = element.attrib.get(XLINK, "")
            licence_texts.append(text_value)

            print("LICENCE URL:", href or "Not supplied")
            print("LICENCE TEXT:", text_value[:1200] or "Not supplied")

        if not licence_elements:
            print("LICENCE: No license element found in XML")

        figures = root.findall(".//fig")

        for figure in figures:
            label = figure.findtext("label", default="Unknown")
            caption = " ".join(
                " ".join(figure.find(".//caption").itertext()).split()
            ) if figure.find(".//caption") is not None else ""

            for graphic in figure.findall(".//graphic"):
                filename = graphic.attrib.get(XLINK, "")

                if not filename:
                    continue

                image_url = (
                    f"https://europepmc.org/articles/"
                    f"{pmcid}/bin/{filename}"
                )

                print(f"\n{label}: {filename}")
                print("CAPTION:", caption)

                try:
                    image_response = session.get(
                        image_url,
                        timeout=30,
                        stream=True
                    )

                    content_type = image_response.headers.get(
                        "Content-Type", ""
                    )

                    print("IMAGE HTTP:", image_response.status_code)
                    print("IMAGE CONTENT TYPE:", content_type)
                    print(
                        "IMAGE ACCESS:",
                        "POSSIBLE IMAGE"
                        if image_response.status_code == 200
                        and content_type.lower().startswith("image/")
                        else "NOT VERIFIED"
                    )

                    records.append({
                        "pmcid": pmcid,
                        "article_title": title,
                        "figure": label,
                        "image_filename": filename,
                        "caption": caption,
                        "image_url": image_url,
                        "image_http_status": image_response.status_code,
                        "image_content_type": content_type,
                        "licence_text": " | ".join(licence_texts),
                        "training_approval": "No",
                    })

                    image_response.close()

                except requests.RequestException as error:
                    print("IMAGE ACCESS ERROR:", error)

                    records.append({
                        "pmcid": pmcid,
                        "article_title": title,
                        "figure": label,
                        "image_filename": filename,
                        "caption": caption,
                        "image_url": image_url,
                        "image_http_status": "ERROR",
                        "image_content_type": "",
                        "licence_text": " | ".join(licence_texts),
                        "training_approval": "No",
                    })

    except Exception as error:
        print("ARTICLE ERROR:", error)

if records:
    df = pd.DataFrame(records)
    df.to_csv(OUTPUT, index=False)

    print("\n========== AUDIT SUMMARY ==========")
    print("Figure records:", len(df))
    print("\nHTTP STATUS:")
    print(df["image_http_status"].value_counts(dropna=False))
    print("\nCONTENT TYPES:")
    print(df["image_content_type"].value_counts(dropna=False))
    print("Training approval: NONE")
    print("Output:", OUTPUT)
else:
    print("\nNo figure records were audited.")
