import requests
import re
from html import unescape
from urllib.parse import urljoin

ids = [
    21280, 21282, 21284, 5788, 3990,
    3750, 3751, 3757, 21252,
    19448, 1699, 21277, 28716,
    19455, 19458, 16212, 16213,
    2656, 21239, 19461
]

session = requests.Session()
session.headers.update({"User-Agent": "Mozilla/5.0"})

for pid in ids:
    page_url = f"https://wwwn.cdc.gov/phil/Details.aspx?pid={pid}"

    print(f"\n{'=' * 55}")
    print(f"PHIL ID: {pid}")

    try:
        response = session.get(page_url, timeout=30)
        print("HTTP:", response.status_code)

        references = re.findall(
            r"""(?:src|href)\s*=\s*["']([^"']+)["']""",
            response.text,
            re.IGNORECASE
        )

        found = set()

        for reference in references:
            reference = unescape(reference)

            if "phil_images" in reference.lower():
                found.add(urljoin(page_url, reference))

        if found:
            for url in sorted(found):
                print("IMAGE URL:", url)
        else:
            print("IMAGE URL: Not found")

    except Exception as error:
        print("ERROR:", error)
