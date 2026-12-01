import re
import requests
from urllib.parse import urljoin
from html import unescape

ids = [2435, 6902, 6904]

for pid in ids:
    page_url = f"https://wwwn.cdc.gov/phil/Details.aspx?pid={pid}"

    print(f"\n{'=' * 50}")
    print(f"PHIL ID: {pid}")

    try:
        response = requests.get(
            page_url,
            timeout=30,
            headers={"User-Agent": "Mozilla/5.0"}
        )

        print("HTTP status:", response.status_code)

        html = response.text

        # Find image and link references in the CDC page.
        references = re.findall(
            r"""(?:src|href)\s*=\s*["']([^"']+)["']""",
            html,
            re.IGNORECASE
        )

        matches = set()

        for reference in references:
            reference = unescape(reference)

            if any(word in reference.lower() for word in [
                "phil_images", "philimage", "2435", "6902", "6904"
            ]):
                matches.add(urljoin(page_url, reference))

        if matches:
            for link in sorted(matches):
                print("FOUND:", link)
        else:
            print("No matching image references found.")

    except Exception as error:
        print("ERROR:", error)
