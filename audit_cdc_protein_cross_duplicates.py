
import csv
import hashlib
from pathlib import Path

import cv2
import numpy as np

NEW_DIR = Path("dataset/external_sources/cdc_protein_expansion")
CDC_ROOT = Path("dataset/external_sources")

OUTPUT_DIR = Path("research/metrics/protein_expansion")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

OUTPUT_CSV = OUTPUT_DIR / "cdc_protein_cross_duplicate_audit.csv"

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
HAMMING_THRESHOLD = 6


def sha256_file(path):
    digest = hashlib.sha256()

    with open(path, "rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)

    return digest.hexdigest()


def perceptual_hash(path):
    image = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)

    if image is None:
        raise ValueError("OpenCV could not decode image")

    resized = cv2.resize(image, (32, 32))
    transformed = cv2.dct(np.float32(resized))
    low_frequency = transformed[:8, :8].flatten()

    median = np.median(low_frequency[1:])
    bits = low_frequency > median

    value = 0
    for bit in bits:
        value = (value << 1) | int(bit)

    return value


def hamming_distance(first, second):
    return (first ^ second).bit_count()


new_files = sorted(
    p for p in NEW_DIR.rglob("*")
    if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
)

all_files = sorted(
    p for p in CDC_ROOT.rglob("*")
    if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
)

print("NEW PROTEIN IMAGES:", len(new_files))
print("ALL CDC-SOURCE IMAGE FILES:", len(all_files))

hash_cache = {}
phash_cache = {}
errors = []

for path in all_files:
    try:
        hash_cache[path] = sha256_file(path)
        phash_cache[path] = perceptual_hash(path)
    except Exception as error:
        errors.append((str(path), str(error)))

results = []

for new_path in new_files:
    if new_path not in hash_cache:
        continue

    for other_path in all_files:
        if new_path == other_path:
            continue

        # Compare each new image against existing images.
        # Do not report a pair twice if both are in the new batch.
        if other_path in new_files and str(other_path) < str(new_path):
            continue

        exact_match = (
            hash_cache[new_path] == hash_cache[other_path]
        )

        distance = hamming_distance(
            phash_cache[new_path],
            phash_cache[other_path]
        )

        if exact_match or distance <= HAMMING_THRESHOLD:
            results.append({
                "new_image": str(new_path),
                "comparison_image": str(other_path),
                "exact_sha256_match": exact_match,
                "perceptual_hamming_distance": distance,
                "review_required": "Yes"
            })

with open(OUTPUT_CSV, "w", newline="", encoding="utf-8-sig") as file:
    fields = [
        "new_image",
        "comparison_image",
        "exact_sha256_match",
        "perceptual_hamming_distance",
        "review_required"
    ]

    writer = csv.DictWriter(file, fieldnames=fields)
    writer.writeheader()
    writer.writerows(results)

exact_count = sum(
    row["exact_sha256_match"] for row in results
)

near_count = sum(
    not row["exact_sha256_match"] for row in results
)

print("\n========== CROSS-DUPLICATE AUDIT ==========")
print("New images checked:", len(new_files))
print("CDC images scanned:", len(all_files))
print("Exact duplicate pairs:", exact_count)
print("Potential near-duplicate pairs:", near_count)
print("Unreadable/error files:", len(errors))
print("Audit saved:", OUTPUT_CSV)

if errors:
    print("\nERROR DETAILS:")
    for path, error in errors:
        print(path, "->", error)

if results:
    print("\nMATCHES REQUIRING REVIEW:")
    for row in results:
        print(
            row["new_image"],
            "<->",
            row["comparison_image"],
            "| exact:",
            row["exact_sha256_match"],
            "| distance:",
            row["perceptual_hamming_distance"]
        )

print("\nIMPORTANT:")
print("Perceptual matches are review candidates, not proof")
print("of identical patients or identical clinical content.")
print("No training approval is granted by this audit.")
