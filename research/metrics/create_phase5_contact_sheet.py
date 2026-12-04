from pathlib import Path
from PIL import Image, ImageOps, ImageDraw
import re

root = Path("dataset/external_sources")
ids = ["1699", "1701", "2435", "3750", "3751", "3757",
       "3990", "5788", "19448", "21252", "21280", "28716"]

files = {}
for path in root.rglob("PHIL_*_lores.jpg"):
    match = re.fullmatch(r"PHIL_(\d+)_lores\.jpg", path.name)
    if match and match.group(1) in ids:
        files.setdefault(match.group(1), path)

thumb_w, thumb_h = 300, 230
label_h = 45
sheet = Image.new("RGB", (thumb_w * 3, (thumb_h + label_h) * 4), "white")
draw = ImageDraw.Draw(sheet)

for index, phil_id in enumerate(ids):
    x = (index % 3) * thumb_w
    y = (index // 3) * (thumb_h + label_h)

    path = files.get(phil_id)
    if not path:
        draw.text((x + 10, y + 10), f"PHIL {phil_id}: NOT FOUND", fill="red")
        continue

    with Image.open(path) as img:
        original_size = img.size
        img = ImageOps.contain(img.convert("RGB"), (thumb_w - 10, thumb_h - 10))
        sheet.paste(img, (x + (thumb_w - img.width)//2,
                          y + (thumb_h - img.height)//2))

    draw.text((x + 8, y + thumb_h),
              f"PHIL {phil_id} | {original_size}", fill="black")

output = Path("research/metrics/phase5_cdc_contact_sheet.jpg")
output.parent.mkdir(parents=True, exist_ok=True)
sheet.save(output, quality=90)
print("CONTACT SHEET:", output.resolve())
print("UNIQUE IDS FOUND:", len(files))
