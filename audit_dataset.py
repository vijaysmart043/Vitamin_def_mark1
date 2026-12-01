
import zipfile
import hashlib
import csv
import io
from pathlib import Path
from collections import Counter, defaultdict

from PIL import Image

ZIP_PATH = Path("dataset/vitamin_deficiency_dataset.zip")
OUTPUT_DIR = Path("research/metrics")

# Images smaller than this will be flagged for review.
MIN_WIDTH = 100
MIN_HEIGHT = 100

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png"}

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

class_counts = Counter()
duplicate_groups = defaultdict(list)
unreadable_images = []
small_images = []

total_images = 0
valid_images = 0
total_uncompressed_size = 0

print("\n========== DATASET INTEGRITY AUDIT ==========\n")

if not ZIP_PATH.exists():
    raise FileNotFoundError(f"Dataset ZIP not found: {ZIP_PATH}")

with zipfile.ZipFile(ZIP_PATH, "r") as archive:

    image_files = [
        item for item in archive.infolist()
        if not item.is_dir()
        and Path(item.filename).suffix.lower() in IMAGE_EXTENSIONS
    ]

    total_images = len(image_files)

    print(f"Images found: {total_images}")
    print("Starting image inspection...\n")

    for index, item in enumerate(image_files, start=1):

        parts = item.filename.replace("\\", "/").split("/")

        if len(parts) < 3:
            continue

        class_name = parts[1]
        class_counts[class_name] += 1
        total_uncompressed_size += item.file_size

        try:
            # Read image bytes once.
            image_bytes = archive.read(item)

            # Calculate exact file hash.
            file_hash = hashlib.sha256(image_bytes).hexdigest()
            duplicate_groups[file_hash].append(item.filename)

            # Verify that the image is readable.
            with Image.open(io.BytesIO(image_bytes)) as img:
                img.verify()

            # Reopen to read dimensions after verification.
            with Image.open(io.BytesIO(image_bytes)) as img:
                width, height = img.size
                image_format = img.format

            valid_images += 1

            if width < MIN_WIDTH or height < MIN_HEIGHT:
                small_images.append([
                    item.filename, width, height
                ])

        except Exception as error:
            unreadable_images.append([
                item.filename, str(error)
            ])

        if index % 500 == 0:
            print(f"Inspected {index}/{total_images} images...")

# Keep only groups containing duplicate files.
exact_duplicates = {
    file_hash: filenames
    for file_hash, filenames in duplicate_groups.items()
    if len(filenames) > 1
}

# Save duplicate report.
with open(
    OUTPUT_DIR / "exact_duplicates.csv",
    "w",
    newline="",
    encoding="utf-8"
) as file:
    writer = csv.writer(file)
    writer.writerow(["SHA256", "Image Path"])

    for file_hash, filenames in exact_duplicates.items():
        for filename in filenames:
            writer.writerow([file_hash, filename])

# Save unreadable image report.
with open(
    OUTPUT_DIR / "unreadable_images.csv",
    "w",
    newline="",
    encoding="utf-8"
) as file:
    writer = csv.writer(file)
    writer.writerow(["Image Path", "Error"])

    writer.writerows(unreadable_images)

# Save small image report.
with open(
    OUTPUT_DIR / "small_images.csv",
    "w",
    newline="",
    encoding="utf-8"
) as file:
    writer = csv.writer(file)
    writer.writerow(["Image Path", "Width", "Height"])

    writer.writerows(small_images)

# Print summary.
duplicate_file_count = sum(
    len(files) for files in exact_duplicates.values()
)

duplicate_extra_count = sum(
    len(files) - 1 for files in exact_duplicates.values()
)

print("\n========== AUDIT SUMMARY ==========\n")
print(f"Total images found       : {total_images}")
print(f"Valid images             : {valid_images}")
print(f"Unreadable images        : {len(unreadable_images)}")
print(f"Small images flagged     : {len(small_images)}")
print(f"Duplicate groups         : {len(exact_duplicates)}")
print(f"Files in duplicate groups: {duplicate_file_count}")
print(f"Extra duplicate copies   : {duplicate_extra_count}")
print(f"Class folders            : {len(class_counts)}")

print("\n========== CLASS COUNTS ==========\n")

for class_name, count in sorted(class_counts.items()):
    print(f"{class_name:<45}: {count}")

print("\nReports saved in:", OUTPUT_DIR)
print("\n========== AUDIT COMPLETED ==========\n")
