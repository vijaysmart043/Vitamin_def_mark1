
import pandas as pd
import requests
import re
from pathlib import Path
from html import unescape
from urllib.parse import urljoin

files = [
    Path("research/metrics/modality_audit/cdc_master_modality_inventory.csv"),
    Path("research/metrics/cdc_expansion/cdc_expansion_source_details.csv")
]

frames = []

for file in files:
    if not file.exists():
        print("MISSING FILE:", file)
        raise SystemExit(1)

    df = pd.read_csv(file)

    if "phil_id" not in df.columns:
        print("Missing phil_id column:", file)
        raise SystemExit(1)

    frames.append(df)

combined = pd.concat(frames, ignore_index=True)
combined["phil_id"] = pd.to_numeric(
    combined["phil_id"], errors="coerce"
)

combined = combined.dropna(subset=["phil_id"])
combined["phil_id"] = combined["phil_id"].astype(int)
combined = combined.drop_duplicates(subset=["phil_id"])

session = requests.Session()
session.headers.update({"User-Agent": "Mozilla/5.0"})

results = []

for pid in combined["phil_id"].tolist():
    url = f"https://wwwn.cdc.gov/phil/Details.aspx?pid={pid}"

    print("\nChecking PHIL:", pid)

    try:
        response = session.get(url, timeout=30)
        response.raise_for_status()
        html = response.text

        # Find references to other CDC PHIL records.
        linked_ids = set()

        patterns = [
            r"Details\.aspx\?pid=(\d+)",
            r"PHIL\s*(?:ID|ID#)\s*#?\s*(\d+)",
            r"PHIL_Images/(\d+)"
        ]

        for pattern in patterns:
            for match in re.findall(pattern, html, re.I):
                linked_ids.add(int(match))

        linked_ids.discard(pid)

        # Extract readable page text.
        text = re.sub(
            r"<script.*?</script>",
            " ",
            html,
            flags=re.I | re.S
        )
        text = re.sub(
            r"<style.*?</style>",
            " ",
            text,
            flags=re.I | re.S
        )
        text = re.sub(r"<[^>]+>", " ", text)
        text = unescape(text)
        text = re.sub(r"\s+", " ", text).strip()

        # Extract explicit references from captions/page text.
        mentions = re.findall(
            r"(?:see|refer to|also see|same patient|this child).*?"
            r"(?:PHIL\s*)?(?:ID|ID#)?\s*#?\s*(\d{3,6})",
            text,
            re.I
        )

        for item in mentions:
            if int(item) != pid:
                linked_ids.add(int(item))

        results.append({
            "phil_id": pid,
            "http_status": response.status_code,
            "linked_phil_ids": ";".join(
                str(x) for x in sorted(linked_ids)
            ),
            "relationship_text_found": (
                "Yes" if linked_ids else "No"
            ),
            "page_text": text[:5000],
            "source_url": url,
            "patient_overlap_status": "Manual review required"
        })

        if linked_ids:
            print("POTENTIAL RELATED IDS:", sorted(linked_ids))
        else:
            print("No related PHIL IDs detected automatically.")

    except Exception as error:
        print("ERROR:", error)

        results.append({
            "phil_id": pid,
            "http_status": "ERROR",
            "linked_phil_ids": "",
            "relationship_text_found": "Unknown",
            "page_text": str(error),
            "source_url": url,
            "patient_overlap_status": "Manual review required"
        })

output = Path(
    "research/metrics/cdc_expansion/"
    "cdc_all_records_relationship_audit.csv"
)

pd.DataFrame(results).to_csv(output, index=False)

print("\n========== AUDIT SUMMARY ==========")
print("Unique records:", len(results))
print(
    "Successful pages:",
    sum(str(x["http_status"]) == "200" for x in results)
)
print(
    "Records with potential related IDs:",
    sum(x["relationship_text_found"] == "Yes" for x in results)
)
print("Output:", output)
print("IMPORTANT: Automatic links are not proof of same-patient identity.")
