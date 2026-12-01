
import requests
import time
import pandas as pd
from pathlib import Path

ARTICLES = {
    "PMC7260157": ["JGF2-21-82-g001.jpg"],
    "PMC3519260": [
        "IJD-57-492-g001.jpg",
        "IJD-57-492-g002.jpg",
    ],
    "PMC11979562": [
        "DDG-23-509-g002.jpg",
        "DDG-23-509-g001.jpg",
    ],
}

BASE_URL = "https://europepmc.org/api/fulltextRepo"

session = requests.Session()
session.headers.update({
    "User-Agent": "VitaminDeficiencyResearch/1.0"
})

results = []

for pmcid, filenames in ARTICLES.items():
    print(f"\n========== {pmcid} ==========")

    for filename in filenames:
        params = {
            "pmcId": pmcid,
            "type": "FILE",
            "fileName": filename,
            "mimeType": "image/jpeg",
            "version": "1",
        }

        print("\nFILE:", filename)

        try:
            response = None

            for attempt in range(1, 4):
                try:
                    response = session.get(
                        BASE_URL,
                        params=params,
                        timeout=30,
                        stream=True,
                    )
                    break
                except requests.RequestException as error:
                    print(f"Attempt {attempt} failed:", error)
                    if attempt < 3:
                        time.sleep(3)

            if response is None:
                raise RuntimeError("All connection attempts failed")

            content_type = response.headers.get(
                "Content-Type", ""
            )

            print("HTTP:", response.status_code)
            print("CONTENT TYPE:", content_type)
            print("FINAL URL:", response.url)

            verified = (
                response.status_code == 200
                and content_type.lower().startswith("image/")
            )

            print(
                "RESULT:",
                "IMAGE RESPONSE VERIFIED"
                if verified else "NOT VERIFIED"
            )

            results.append({
                "pmcid": pmcid,
                "filename": filename,
                "http_status": response.status_code,
                "content_type": content_type,
                "verified_image_response": verified,
                "training_approval": "No",
            })

            response.close()

        except Exception as error:
            print("ERROR:", error)

            results.append({
                "pmcid": pmcid,
                "filename": filename,
                "http_status": "ERROR",
                "content_type": "",
                "verified_image_response": False,
                "training_approval": "No",
            })

output = Path(
    "research/metrics/zinc_expansion/"
    "zinc_asset_api_test.csv"
)
output.parent.mkdir(parents=True, exist_ok=True)

pd.DataFrame(results).to_csv(output, index=False)

print("\n========== FINAL SUMMARY ==========")
print("Files tested:", len(results))
print(
    "Verified image responses:",
    sum(r["verified_image_response"] for r in results)
)
print("Training approval: NONE")
print("Output:", output)
