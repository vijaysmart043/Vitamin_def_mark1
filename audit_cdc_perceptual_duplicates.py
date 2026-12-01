
from pathlib import Path
import cv2
import numpy as np
import pandas as pd

root = Path("dataset/external_sources")
integrity_file = Path(
    "research/metrics/new_cdc_candidate_image_integrity_audit.csv"
)

integrity = pd.read_csv(integrity_file, dtype=str).fillna("")
candidate_ids = set(integrity["phil_id"].astype(str))

def phash(path):
    image = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    if image is None:
        raise ValueError("Cannot read image")

    resized = cv2.resize(image, (32, 32))
    dct = cv2.dct(np.float32(resized))
    low = dct[:8, :8].flatten()

    median = np.median(low[1:])
    bits = low > median

    value = 0
    for bit in bits:
        value = (value << 1) | int(bit)

    return value

def hamming(a, b):
    return (a ^ b).bit_count()

files = [
    p for p in root.rglob("*")
    if p.is_file()
    and p.suffix.lower() in {".jpg", ".jpeg", ".png", ".tif", ".tiff"}
    and "PHIL_" in p.name.upper()
]

records = []
for path in files:
    try:
        name = path.name.upper()
        phil_id = name.split("PHIL_")[1].split("_")[0]
        records.append({
            "phil_id": phil_id,
            "path": str(path),
            "hash": phash(path),
            "is_new_candidate": phil_id in candidate_ids,
        })
    except Exception as exc:
        print("SKIPPED:", path, "|", exc)

pairs = []

for i, first in enumerate(records):
    for second in records[i + 1:]:
        # Only report pairs involving at least one new candidate.
        if not (
            first["is_new_candidate"]
            or second["is_new_candidate"]
        ):
            continue

        distance = hamming(first["hash"], second["hash"])

        if distance <= 12:
            pairs.append({
                "phil_id_1": first["phil_id"],
                "phil_id_2": second["phil_id"],
                "hamming_distance": distance,
                "candidate_1": first["is_new_candidate"],
                "candidate_2": second["is_new_candidate"],
                "path_1": first["path"],
                "path_2": second["path"],
            })

result = pd.DataFrame(pairs)

if not result.empty:
    result = result.sort_values("hamming_distance")

out = Path(
    "research/metrics/new_cdc_perceptual_duplicate_audit.csv"
)
out.parent.mkdir(parents=True, exist_ok=True)
result.to_csv(out, index=False, encoding="utf-8-sig")

print("\n========== PERCEPTUAL HASH AUDIT ==========")
print("PHIL images scanned:", len(records))
print("New candidate IDs:", len(candidate_ids))
print("Potentially similar pairs (distance <= 12):", len(result))

if result.empty:
    print("No potentially similar pairs detected.")
else:
    print(result.to_string(index=False))

print("\nSpecial comparison: PHIL 2435 vs PHIL 2436")
special = result[
    (
        (result["phil_id_1"] == "2435")
        & (result["phil_id_2"] == "2436")
    )
    |
    (
        (result["phil_id_1"] == "2436")
        & (result["phil_id_2"] == "2435")
    )
] if not result.empty else pd.DataFrame()

if special.empty:
    print("No close perceptual match detected.")
else:
    print(special.to_string(index=False))

print("\nSaved:", out)
print("NOTE: Similarity is a review flag, not proof of patient identity.")
