
from pathlib import Path
import pandas as pd

INPUT = Path(
    "research/metrics/p1_evidence_review_packet.csv"
)

OUTPUT = Path(
    "research/metrics/p1_evidence_full_report.txt"
)

if not INPUT.exists():
    raise FileNotFoundError(INPUT)

df = pd.read_csv(INPUT, dtype=str).fillna("")

keywords = [
    "caption",
    "description",
    "evidence",
    "label",
    "diagnosis",
    "clinical",
    "target_class",
    "adjudication",
    "licence",
    "license",
    "copyright",
    "attribution",
    "credit",
    "patient",
    "relationship",
    "modality",
    "context",
    "figure",
    "url",
    "sha256",
    "local_path",
    "image_status"
]

lines = []

lines.append("P1 EVIDENCE REVIEW - COMPLETE REPORT")
lines.append("=" * 80)
lines.append(f"Total records: {len(df)}")

for _, row in df.iterrows():

    lines.append("\n" + "=" * 80)
    lines.append(
        f"SOURCE RECORD: {row.get('source_record_id', '')}"
    )

    for column in df.columns:

        if column == "source_record_id":
            continue

        if not any(
            word in column.lower()
            for word in keywords
        ):
            continue

        value = str(row[column]).strip()

        if value:
            lines.append(f"\n{column}:")
            lines.append(value)

lines.append("\n" + "=" * 80)
lines.append("REPORT COMPLETED")

OUTPUT.parent.mkdir(
    parents=True,
    exist_ok=True
)

OUTPUT.write_text(
    "\n".join(lines),
    encoding="utf-8"
)

print("REPORT GENERATED SUCCESSFULLY")
print("Records:", len(df))
print("Report:", OUTPUT)
print("Report size:", OUTPUT.stat().st_size, "bytes")
