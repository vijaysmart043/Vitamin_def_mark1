
import csv
from collections import defaultdict, Counter
from pathlib import Path
from itertools import combinations

INPUT_FILE = Path("research/metrics/cross_class_duplicates.csv")
OUTPUT_FILE = Path("research/metrics/class_conflict_summary.csv")

groups = defaultdict(list)

with open(INPUT_FILE, "r", encoding="utf-8") as file:
    reader = csv.DictReader(file)

    for row in reader:
        groups[row["SHA256"]].append({
            "class": row["Class"],
            "path": row["Image Path"]
        })

pair_counts = Counter()
class_conflict_counts = Counter()

for file_hash, records in groups.items():

    classes = sorted(set(record["class"] for record in records))

    for class_name in classes:
        class_conflict_counts[class_name] += 1

    for class_a, class_b in combinations(classes, 2):
        pair_counts[(class_a, class_b)] += 1

print("\n========== MOST COMMON CLASS CONFLICTS ==========\n")

for (class_a, class_b), count in pair_counts.most_common():
    print(f"{count:>5} | {class_a}  <-->  {class_b}")

print("\n========== CLASSES INVOLVED IN CONFLICTS ==========\n")

for class_name, count in class_conflict_counts.most_common():
    print(f"{count:>5} | {class_name}")

with open(
    OUTPUT_FILE,
    "w",
    newline="",
    encoding="utf-8"
) as file:

    writer = csv.writer(file)
    writer.writerow(["Class A", "Class B", "Conflicting Image Groups"])

    for (class_a, class_b), count in pair_counts.most_common():
        writer.writerow([class_a, class_b, count])

print("\nReport saved at:", OUTPUT_FILE)
print("\n========== ANALYSIS COMPLETED ==========\n")
