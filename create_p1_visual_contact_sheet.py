
from pathlib import Path
import pandas as pd
from PIL import Image, ImageDraw, ImageFont
import math

CHECKLIST = Path(
    "research/metrics/p1_visual_review_checklist.csv"
)

OUTPUT = Path(
    "research/metrics/p1_visual_review_contact_sheet.jpg"
)

df = pd.read_csv(CHECKLIST, dtype=str).fillna("")

if len(df) != 8:
    raise ValueError("Expected exactly 8 P1 records.")

CELL_W = 480
IMAGE_H = 310
LABEL_H = 75
COLS = 2
ROWS = math.ceil(len(df) / COLS)

sheet = Image.new(
    "RGB",
    (COLS * CELL_W, ROWS * (IMAGE_H + LABEL_H)),
    "white"
)

draw = ImageDraw.Draw(sheet)

try:
    font = ImageFont.truetype("arial.ttf", 20)
    small_font = ImageFont.truetype("arial.ttf", 15)
except OSError:
    font = ImageFont.load_default()
    small_font = ImageFont.load_default()

for index, row in df.iterrows():
    path = Path(row["image_path"])

    if not path.is_file():
        raise FileNotFoundError(path)

    with Image.open(path) as original:
        img = original.convert("RGB")
        img.thumbnail((CELL_W - 20, IMAGE_H - 20))

    x = (index % COLS) * CELL_W
    y = (index // COLS) * (IMAGE_H + LABEL_H)

    px = x + (CELL_W - img.width) // 2
    py = y + (IMAGE_H - img.height) // 2

    sheet.paste(img, (px, py))

    draw.rectangle(
        [x, y + IMAGE_H, x + CELL_W, y + IMAGE_H + LABEL_H],
        fill="#eeeeee"
    )

    draw.text(
        (x + 10, y + IMAGE_H + 7),
        str(row["source_record_id"]),
        fill="black",
        font=font
    )

    draw.text(
        (x + 10, y + IMAGE_H + 39),
        str(row["target_class"]),
        fill="black",
        font=small_font
    )

sheet.save(OUTPUT, quality=92)

print("CONTACT SHEET CREATED")
print("Images:", len(df))
print("Output:", OUTPUT.resolve())
print("Open this file locally to inspect the images.")
