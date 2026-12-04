from pathlib import Path
import json
import csv
import random
import math
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[3]
PHASE2 = ROOT / "research" / "phase2_synthetic"
OUTPUT = PHASE2 / "dataset" / "images"
LABEL_FILE = ROOT / "training" / "config" / "class_labels.json"

SEED = 42
IMAGES_PER_CLASS = 100
SIZE = 224

random.seed(SEED)

if OUTPUT.exists() and any(OUTPUT.rglob("*")):
    raise RuntimeError(
        f"Output directory is not empty: {OUTPUT}. "
        "Move existing files before regenerating."
    )

OUTPUT.mkdir(parents=True, exist_ok=True)

with LABEL_FILE.open(encoding="utf-8-sig") as f:
    classes = json.load(f)["classes"]

SHAPES = [
    "circle", "square", "triangle", "diamond",
    "pentagon", "hexagon", "star", "cross",
    "ring", "ellipse", "plus", "chevron",
    "trapezoid", "octagon"
]

def polygon_points(cx, cy, radius, sides, rotation=0):
    return [
        (
            cx + radius * math.cos(rotation + 2 * math.pi * i / sides),
            cy + radius * math.sin(rotation + 2 * math.pi * i / sides)
        )
        for i in range(sides)
    ]

def draw_shape(draw, shape, cx, cy, radius, color, angle):
    if shape == "circle":
        draw.ellipse((cx-radius, cy-radius, cx+radius, cy+radius), fill=color)
    elif shape == "ellipse":
        draw.ellipse((cx-radius, cy-radius*0.65, cx+radius, cy+radius*0.65), fill=color)
    elif shape == "square":
        draw.polygon(polygon_points(cx, cy, radius, 4, angle + math.pi/4), fill=color)
    elif shape == "triangle":
        draw.polygon(polygon_points(cx, cy, radius, 3, angle - math.pi/2), fill=color)
    elif shape == "diamond":
        draw.polygon(polygon_points(cx, cy, radius, 4, angle), fill=color)
    elif shape == "pentagon":
        draw.polygon(polygon_points(cx, cy, radius, 5, angle - math.pi/2), fill=color)
    elif shape == "hexagon":
        draw.polygon(polygon_points(cx, cy, radius, 6, angle), fill=color)
    elif shape == "octagon":
        draw.polygon(polygon_points(cx, cy, radius, 8, angle), fill=color)
    elif shape == "star":
        pts = []
        for i in range(10):
            r = radius if i % 2 == 0 else radius * 0.45
            a = angle - math.pi/2 + i * math.pi/5
            pts.append((cx + r*math.cos(a), cy + r*math.sin(a)))
        draw.polygon(pts, fill=color)
    elif shape == "cross":
        w = radius * 0.42
        pts = [
            (-w,-radius), (w,-radius), (w,-w),
            (radius,-w), (radius,w), (w,w),
            (w,radius), (-w,radius), (-w,w),
            (-radius,w), (-radius,-w), (-w,-w)
        ]
        rotated = []
        for x, y in pts:
            rotated.append((
                cx + x*math.cos(angle)-y*math.sin(angle),
                cy + x*math.sin(angle)+y*math.cos(angle)
            ))
        draw.polygon(rotated, fill=color)
    elif shape == "ring":
        draw.ellipse((cx-radius, cy-radius, cx+radius, cy+radius), fill=color)
        inner = radius * 0.48
        draw.ellipse((cx-inner, cy-inner, cx+inner, cy+inner), fill=(248,248,248))
    elif shape == "plus":
        w = radius * 0.25
        pts = [
            (-w,-radius),(w,-radius),(w,-w),(radius,-w),
            (radius,w),(w,w),(w,radius),(-w,radius),
            (-w,w),(-radius,w),(-radius,-w),(-w,-w)
        ]
        rotated = [
            (cx+x*math.cos(angle)-y*math.sin(angle),
             cy+x*math.sin(angle)+y*math.cos(angle))
            for x,y in pts
        ]
        draw.polygon(rotated, fill=color)
    elif shape == "chevron":
        pts = [(-radius,-radius*0.5),(0,0),(radius,-radius*0.5),
               (radius,radius*0.2),(0,radius*0.8),(-radius,radius*0.2)]
        rotated = [
            (cx+x*math.cos(angle)-y*math.sin(angle),
             cy+x*math.sin(angle)+y*math.cos(angle))
            for x,y in pts
        ]
        draw.polygon(rotated, fill=color)
    elif shape == "trapezoid":
        pts = polygon_points(cx, cy, radius, 4, angle)
        draw.polygon(pts, fill=color)

manifest_rows = []

partitions = (
    ["train"] * 70 +
    ["validation"] * 15 +
    ["test"] * 15
)

for class_index, class_name in enumerate(classes):
    shape = SHAPES[class_index]
    folder = OUTPUT / class_name.lower().replace(" ", "_")
    folder.mkdir(parents=True, exist_ok=True)

    for image_index in range(IMAGES_PER_CLASS):
        partition = partitions[image_index]
        rng = random.Random(SEED + class_index * 10000 + image_index)

        image = Image.new("RGB", (SIZE, SIZE), (248, 248, 248))
        draw = ImageDraw.Draw(image)

        base_color = tuple(rng.randint(35, 220) for _ in range(3))
        center_x = rng.randint(96, 128)
        center_y = rng.randint(96, 128)
        main_radius = rng.randint(36, 49)
        main_angle = rng.uniform(0, 2 * math.pi)

        draw_shape(
            draw, shape, center_x, center_y,
            main_radius, base_color, main_angle
        )

        # Repeated smaller motifs create controlled intra-class variation.
        for _ in range(rng.randint(3, 6)):
            x = rng.randint(15, 209)
            y = rng.randint(15, 209)
            radius = rng.randint(7, 17)
            color = tuple(rng.randint(30, 225) for _ in range(3))
            angle = rng.uniform(0, 2 * math.pi)

            draw_shape(draw, shape, x, y, radius, color, angle)

        filename = f"phase2_{class_index+1:02d}_{image_index+1:03d}.png"
        image_path = folder / filename
        image.save(image_path)

        manifest_rows.append({
            "image_path": str(image_path.relative_to(ROOT)),
            "target_class": class_name,
            "partition": partition,
            "synthetic_only": "TRUE",
            "clinical_meaning": "NONE",
            "seed": SEED + class_index * 10000 + image_index
        })

manifest_path = PHASE2 / "dataset" / "phase2_manifest.csv"
with manifest_path.open("w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=manifest_rows[0].keys())
    writer.writeheader()
    writer.writerows(manifest_rows)

print("PHASE 2 SYNTHETIC DATASET CREATED")
print("Classes:", len(classes))
print("Images per class:", IMAGES_PER_CLASS)
print("Total images:", len(manifest_rows))
print("Training:", sum(r["partition"] == "train" for r in manifest_rows))
print("Validation:", sum(r["partition"] == "validation" for r in manifest_rows))
print("Testing:", sum(r["partition"] == "test" for r in manifest_rows))
print("Manifest:", manifest_path)
print("Clinical meaning: NONE")
