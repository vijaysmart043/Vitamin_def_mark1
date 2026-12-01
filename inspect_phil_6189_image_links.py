
import requests
import re
from html import unescape

url = "https://wwwn.cdc.gov/phil/Details.aspx?pid=6189"

response = requests.get(
    url,
    headers={"User-Agent": "AcademicResearchImageAudit/1.0"},
    timeout=45
)
response.raise_for_status()

html = response.text

print("HTTP STATUS:", response.status_code)
print("PAGE TITLE:", re.findall(
    r"<title[^>]*>(.*?)</title>", html, re.I | re.S
))

# Display image-related URLs and HTML attributes.
patterns = [
    r'''(?:src|href)\s*=\s*["']([^"']+)["']''',
    r'''(?:src|href)\s*=\s*([^>\s]+)'''
]

found = set()

for pattern in patterns:
    for value in re.findall(pattern, html, re.I):
        value = unescape(value).strip()

        if any(term in value.lower() for term in [
            "phil_images", "6189", ".jpg", ".jpeg", ".png"
        ]):
            found.add(value)

print("\nIMAGE-RELATED LINKS:")
for item in sorted(found):
    print(item)

print("\nPAGE CONTAINS PHIL ID:", "6189" in html)
