import pandas as pd
from pathlib import Path
from PIL import Image, ImageDraw
import math

source = Path("research/metrics/deduplicated_kaggle_review.csv")
output_dir = Path("research/graphs/kaggle_candidate_contact_sheets")
output_dir.mkdir(parents=True, exist_ok=True)

df = pd.read_csv(source)

classes = [
    "Vitamin A deficiency",
    "Vitamin D deficiency"
]

for label in classes:
    subset = df[df["labels"] == label].copy()
    subset = subset.sort_values("sha256").head(24)

    cell_w, cell_h = 220, 190
    columns = 4
    rows = math.ceil(len(subset) / columns)

    sheet = Image.new(
        "RGB",
        (columns * cell_w, rows * cell_h),
        "white"
    )

    draw = ImageDraw.Draw(sheet)

    for index, (_, record) in enumerate(subset.iterrows()):
        filepath = str(record["filepaths"]).split(" | ")[0]

        try:
            img = Image.open(filepath).convert("RGB")
            img.thumbnail((cell_w - 12, cell_h - 42))

            x = (index % columns) * cell_w
            y = (index // columns) * cell_h

            px = x + (cell_w - img.width) // 2
            py = y + 5

            sheet.paste(img, (px, py))

            filename = Path(filepath).name[:28]
            draw.text(
                (x + 5, y + cell_h - 30),
                filename,
                fill="black"
            )

        except Exception as error:
            print("Could not open:", filepath, error)

    safe_name = label.lower().replace(" ", "_")
    destination = output_dir / f"{safe_name}_contact_sheet.jpg"

    sheet.save(destination, quality=90)

    print(f"{label}: {len(subset)} images")
    print("Saved:", destination)

print("\nContact sheet generation completed.")
