
import zipfile
from collections import Counter

ZIP_PATH = "dataset/vitamin_deficiency_dataset.zip"

class_counts = Counter()
extensions = {".jpg", ".jpeg", ".png"}

with zipfile.ZipFile(ZIP_PATH, "r") as archive:

    for item in archive.infolist():

        if item.is_dir():
            continue

        parts = item.filename.replace("\\", "/").split("/")

        if len(parts) >= 3:
            class_name = parts[1]
            extension = "." + parts[-1].split(".")[-1].lower()

            if extension in extensions:
                class_counts[class_name] += 1

print("\n========== DATASET CLASS DISTRIBUTION ==========\n")

total = 0

for class_name, count in sorted(class_counts.items()):
    print(f"{class_name:<40} : {count:>6} images")
    total += count

print("\n===============================================")
print(f"TOTAL CLASSES : {len(class_counts)}")
print(f"TOTAL IMAGES  : {total}")
print("===============================================")
