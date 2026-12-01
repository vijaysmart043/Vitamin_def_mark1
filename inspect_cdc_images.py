from pathlib import Path
from PIL import Image, ImageOps, ImageDraw
import csv
import math

root = Path("dataset/external_sources/cdc_phil_review")
output = Path("research/graphs")
output.mkdir(parents=True, exist_ok=True)

files = sorted(root.glob("PHIL_*_lores.jpg"))

cell_w, cell_h = 320, 270
thumb_w, thumb_h = 300, 210
columns = 3
rows = math.ceil(len(files) / columns)

sheet = Image.new(
    "RGB",
    (columns * cell_w, rows * cell_h),
    "white"
)

draw = ImageDraw.Draw(sheet)
metadata = []

for index, path in enumerate(files):
    try:
        with Image.open(path) as img:
            img.verify()

        with Image.open(path) as img:
            width, height = img.size
            thumb = ImageOps.contain(
                img.convert("RGB"),
                (thumb_w, thumb_h)
            )

        x = (index % columns) * cell_w
        y = (index // columns) * cell_h

        px = x + (cell_w - thumb.width) // 2
        py = y + 5

        sheet.paste(thumb, (px, py))

        phil_id = path.stem.split("_")[1]
        draw.text(
            (x + 10, y + 220),
            f"CDC PHIL ID: {phil_id}",
            fill="black"
        )
        draw.text(
            (x + 10, y + 240),
            f"Dimensions: {width} x {height}",
            fill="black"
        )

        metadata.append({
            "filename": path.name,
            "width": width,
            "height": height,
            "status": "Valid image"
        })

    except Exception as error:
        metadata.append({
            "filename": path.name,
            "width": "",
            "height": "",
            "status": str(error)
        })

sheet.save(output / "cdc_phil_contact_sheet.jpg", quality=90)

with open(output / "cdc_image_metadata.csv", "w", newline="") as f:
    writer = csv.DictWriter(f, fieldnames=metadata[0].keys())
    writer.writeheader()
    writer.writerows(metadata)

print("Images inspected:", len(files))
print("Contact sheet: research/graphs/cdc_phil_contact_sheet.jpg")
print("Metadata: research/graphs/cdc_image_metadata.csv")
