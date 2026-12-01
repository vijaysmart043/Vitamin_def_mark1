
import csv
from collections import defaultdict, Counter
from pathlib import Path

INPUT_FILE = Path("research/metrics/exact_duplicates.csv")
OUTPUT_FILE = Path("research/metrics/cross_class_duplicates.csv")

duplicate_groups = defaultdict(list)

with open(INPUT_FILE, "r", encoding="utf-8") as file:
    reader = csv.DictReader(file)

    for row in reader:
        image_path = row["Image Path"]
        file_hash = row["SHA256"]

        parts = image_path.replace("\\", "/").split("/")

        if len(parts) >= 3:
            class_name = parts[1]
            duplicate_groups[file_hash].append(
                (class_name, image_path)
            )

same_class_groups = 0
cross_class_groups = 0
cross_class_files = 0

class_unique_counts = Counter()
cross_class_report = []

for file_hash, files in duplicate_groups.items():

    classes = set(class_name for class_name, _ in files)

    if len(classes) == 1:
        same_class_groups += 1

    else:
        cross_class_groups += 1
        cross_class_files += len(files)

        for class_name, image_path in files:
            cross_class_report.append([
                file_hash,
                class_name,
                image_path
            ])

    # Count unique hashes represented in each class.
    for class_name in classes:
        class_unique_counts[class_name] += 1

with open(
    OUTPUT_FILE,
    "w",
    newline="",
    encoding="utf-8"
) as file:

    writer = csv.writer(file)
    writer.writerow([
        "SHA256",
        "Class",
        "Image Path"
    ])
    writer.writerows(cross_class_report)

print("\n========== DUPLICATE LABEL ANALYSIS ==========\n")

print(f"Duplicate groups within same class : {same_class_groups}")
print(f"Duplicate groups across classes    : {cross_class_groups}")
print(f"Files in cross-class groups        : {cross_class_files}")

print("\n========== UNIQUE IMAGES IN DUPLICATE GROUPS ==========\n")

for class_name, count in sorted(class_unique_counts.items()):
    print(f"{class_name:<45}: {count}")

print("\nCross-class report saved at:")
print(OUTPUT_FILE)

print("\n========== ANALYSIS COMPLETED ==========\n")
