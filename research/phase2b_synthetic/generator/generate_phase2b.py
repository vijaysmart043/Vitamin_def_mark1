from pathlib import Path
import json
import csv
import math
import random
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[3]
BASE = ROOT / "research" / "phase2b_synthetic"
OUTPUT = BASE / "dataset" / "images"
REPORTS = BASE / "reports"
LABEL_FILE = BASE / "class_labels.json"

SEED = 42
SIZE = 224
IMAGES_PER_CLASS = 100

MOTIFS = [
    "circle", "square", "triangle", "diamond",
    "pentagon", "hexagon", "star", "diagonal_cross",
    "ring", "ellipse", "plus", "chevron",
    "trapezoid", "octagon"
]

def rotate_points(cx, cy, points, angle):
    c, s = math.cos(angle), math.sin(angle)
    return [
        (cx + x*c - y*s, cy + x*s + y*c)
        for x, y in points
    ]

def regular_polygon(cx, cy, radius, sides, rotation=0):
    return [
        (
            cx + radius * math.cos(rotation + 2*math.pi*i/sides),
            cy + radius * math.sin(rotation + 2*math.pi*i/sides)
        )
        for i in range(sides)
    ]

def draw_motif(draw, motif, cx, cy, r, color, angle):
    outline = (25, 25, 25)
    width = 4

    if motif == "circle":
        draw.ellipse((cx-r, cy-r, cx+r, cy+r),
                     fill=color, outline=outline, width=width)

    elif motif == "ellipse":
        draw.ellipse((cx-r, cy-r*0.52, cx+r, cy+r*0.52),
                     fill=color, outline=outline, width=width)

    elif motif == "ring":
        draw.ellipse((cx-r, cy-r, cx+r, cy+r),
                     fill=color, outline=outline, width=width)
        inner = r * 0.48
        draw.ellipse((cx-inner, cy-inner, cx+inner, cy+inner),
                     fill=(248, 248, 248), outline=outline, width=3)

    elif motif == "square":
        points = [(-0.72*r,-0.72*r), (0.72*r,-0.72*r),
                  (0.72*r,0.72*r), (-0.72*r,0.72*r)]
        draw.polygon(rotate_points(cx, cy, points, angle),
                     fill=color, outline=outline, width=width)

    elif motif == "diamond":
        points = [(0,-r), (r,0), (0,r), (-r,0)]
        draw.polygon(rotate_points(cx, cy, points, angle),
                     fill=color, outline=outline, width=width)

    elif motif == "triangle":
        points = regular_polygon(cx, cy, r, 3, -math.pi/2 + angle)
        draw.polygon(points, fill=color, outline=outline, width=width)

    elif motif == "pentagon":
        points = regular_polygon(cx, cy, r, 5, -math.pi/2 + angle)
        draw.polygon(points, fill=color, outline=outline, width=width)

    elif motif == "hexagon":
        points = regular_polygon(cx, cy, r, 6, angle)
        draw.polygon(points, fill=color, outline=outline, width=width)

    elif motif == "octagon":
        points = regular_polygon(cx, cy, r, 8, math.pi/8 + angle)
        draw.polygon(points, fill=color, outline=outline, width=width)

    elif motif == "star":
        points = []
        for i in range(10):
            radius = r if i % 2 == 0 else r * 0.43
            a = -math.pi/2 + angle + i*math.pi/5
            points.append((cx + radius*math.cos(a),
                           cy + radius*math.sin(a)))
        draw.polygon(points, fill=color, outline=outline, width=width)

    elif motif == "diagonal_cross":
        points = [
            (-r*.25,-r), (r*.25,-r), (r,r*.25),
            (r,r*.75), (r*.25,r*.75), (-r*.25,-r*.25),
            (-r*.75,r*.25), (-r*.75,-r*.25)
        ]
        draw.polygon(rotate_points(cx, cy, points, angle),
                     fill=color, outline=outline, width=width)

    elif motif == "plus":
        w = r * 0.28
        points = [
            (-w,-r), (w,-r), (w,-w), (r,-w),
            (r,w), (w,w), (w,r), (-w,r),
            (-w,w), (-r,w), (-r,-w), (-w,-w)
        ]
        draw.polygon(rotate_points(cx, cy, points, angle),
                     fill=color, outline=outline, width=width)

    elif motif == "chevron":
        points = [
            (-r,-r*.55), (-r*.45,-r*.55),
            (0,0), (r*.45,-r*.55),
            (r,-r*.55), (0,r*.65)
        ]
        draw.polygon(rotate_points(cx, cy, points, angle),
                     fill=color, outline=outline, width=width)

    elif motif == "trapezoid":
        points = [
            (-r*.58,-r*.72), (r*.58,-r*.72),
            (r,-r*.15), (r*.82,r*.72),
            (-r*.82,r*.72), (-r,-r*.15)
        ]
        draw.polygon(rotate_points(cx, cy, points, angle),
                     fill=color, outline=outline, width=width)

if OUTPUT.exists() and any(OUTPUT.rglob("*")):
    raise RuntimeError(
        f"Output is not empty: {OUTPUT}. "
        "Existing data will not be overwritten."
    )

with LABEL_FILE.open(encoding="utf-8-sig") as f:
    classes = json.load(f)["classes"]

if len(classes) != 14 or len(MOTIFS) != len(classes):
    raise ValueError("Expected exactly 14 classes and 14 motifs.")

if len(set(MOTIFS)) != 14:
    raise ValueError("Motif definitions must be unique.")

OUTPUT.mkdir(parents=True, exist_ok=True)
REPORTS.mkdir(parents=True, exist_ok=True)

partitions = (
    ["train"] * 70 +
    ["validation"] * 15 +
    ["test"] * 15
)

manifest = []
contact_images = []

for class_index, class_name in enumerate(classes):
    motif = MOTIFS[class_index]
    folder = OUTPUT / class_name.lower().replace(" ", "_")
    folder.mkdir(parents=True, exist_ok=True)

    for image_index in range(IMAGES_PER_CLASS):
        rng = random.Random(
            SEED + class_index * 10000 + image_index
        )

        image = Image.new("RGB", (SIZE, SIZE), (248, 248, 248))
        draw = ImageDraw.Draw(image)

        cx = rng.randint(108, 116)
        cy = rng.randint(108, 116)
        radius = rng.randint(72, 82)

        # Small controlled rotation preserves motif identity.
        angle = math.radians(rng.uniform(-5, 5))

        color = tuple(rng.randint(65, 190) for _ in range(3))

        draw_motif(draw, motif, cx, cy, radius, color, angle)

        filename = (
            f"phase2b_{class_index+1:02d}_"
            f"{image_index+1:03d}.png"
        )

        image_path = folder / filename
        image.save(image_path)

        if image_index == 0:
            contact_images.append((class_name, image.copy()))

        manifest.append({
            "image_path": image_path.relative_to(ROOT).as_posix(),
            "target_class": class_name,
            "motif": motif,
            "partition": partitions[image_index],
            "synthetic_only": "TRUE",
            "clinical_meaning": "NONE",
            "seed": SEED + class_index * 10000 + image_index
        })

manifest_path = BASE / "dataset" / "phase2b_manifest.csv"

with manifest_path.open("w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=manifest[0].keys())
    writer.writeheader()
    writer.writerows(manifest)

# Generate a labelled contact sheet for visual inspection.
thumb_size = 180
sheet = Image.new("RGB", (thumb_size*4, 215*4), "white")
sheet_draw = ImageDraw.Draw(sheet)

for i, (name, img) in enumerate(contact_images):
    x = (i % 4) * thumb_size
    y = (i // 4) * 215
    img.thumbnail((150, 150))
    sheet.paste(img, (x + 15, y + 5))
    sheet_draw.text((x + 8, y + 165), name[:24], fill="black")

contact_path = REPORTS / "phase2b_contact_sheet.png"
sheet.save(contact_path)

print("PHASE 2B DATASET CREATED")
print("Classes:", len(classes))
print("Unique motifs:", len(set(MOTIFS)))
print("Images:", len(manifest))
print("Training:", sum(r["partition"] == "train" for r in manifest))
print("Validation:", sum(r["partition"] == "validation" for r in manifest))
print("Testing:", sum(r["partition"] == "test" for r in manifest))
print("Manifest:", manifest_path)
print("Contact sheet:", contact_path)
print("Synthetic only: TRUE")
print("Clinical meaning: NONE")
