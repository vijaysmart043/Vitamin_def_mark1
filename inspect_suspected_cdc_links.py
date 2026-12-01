
import requests
import re
from html import unescape

ids = [800, 6903, 6899]

session = requests.Session()
session.headers.update({"User-Agent": "Mozilla/5.0"})

for pid in ids:
    url = f"https://wwwn.cdc.gov/phil/Details.aspx?pid={pid}"

    print("\n" + "=" * 65)
    print("INSPECTING PHIL:", pid)

    try:
        response = session.get(url, timeout=30)
        print("HTTP STATUS:", response.status_code)

        if response.status_code != 200:
            continue

        html = response.text

        title = re.search(
            r"<title[^>]*>(.*?)</title>",
            html,
            re.I | re.S
        )

        text = re.sub(
            r"<script.*?</script>|<style.*?</style>",
            " ",
            html,
            flags=re.I | re.S
        )
        text = re.sub(r"<[^>]+>", " ", text)
        text = unescape(text)
        text = re.sub(r"\s+", " ", text).strip()

        caption = re.search(
            r"Caption:\s*(.*?)\s*High Resolution:",
            text,
            re.I
        )

        print("TITLE:", title.group(1).strip() if title else "Unknown")
        print(
            "CAPTION:",
            caption.group(1).strip() if caption else "Not found"
        )
        print("PAGE TEXT:", text[:1800])

    except Exception as error:
        print("ERROR:", error)
