
import zipfile
import random
from io import BytesIO
from pathlib import Path

import matplotlib.pyplot as plt
from PIL import Image

ZIP_PATH = "dataset/vitamin_deficiency_dataset.zip"
OUTPUT_PATH = "research/dataset_sample_grid.png"

SAMPLES_PER_CLASS = 5
random.seed(42)

image_extensions = {".jpg", ".jpeg", ".png"}

with zipfile.ZipFile(ZIP_PATH, "r") as archive:

    class_images = {}

    for filename in archive.namelist():

        if filename.endswith("/"):
            continue

        parts = filename.replace("\\", "/").split("/")

        if len(parts) < 3:
            continue

        class_name = parts[1]
        extension = Path(filename).suffix.lower()

        if extension in image_extensions:
            class_images.setdefault(class_name, []).append(filename)

    class_names = sorted(class_images.keys())

    fig, axes = plt.subplots(
        len(class_names),
        SAMPLES_PER_CLASS,
        figsize=(18, 30)
    )

    for row, class_name in enumerate(class_names):

        selected_images = random.sample(
            class_images[class_name],
            min(SAMPLES_PER_CLASS, len(class_images[class_name]))
        )

        for col in range(SAMPLES_PER_CLASS):

            ax = axes[row, col]
            ax.axis("off")

            if col >= len(selected_images):
                continue

            filename = selected_images[col]

            try:
                image_data = archive.read(filename)

                image = Image.open(
                    BytesIO(image_data)
                ).convert("RGB")

                image.thumbnail((250, 250))

                ax.imshow(image)
                ax.set_title(
                    Path(filename).name[:25],
                    fontsize=7
                )

            except Exception as error:
                ax.set_title("Image error", fontsize=8)
                print(f"Could not read: {filename}")
                print(error)

        axes[row, 0].set_ylabel(
            class_name,
            fontsize=9,
            rotation=0,
            labelpad=100,
            va="center"
        )

    plt.tight_layout()

    Path("research").mkdir(exist_ok=True)

    plt.savefig(
        OUTPUT_PATH,
        dpi=150,
        bbox_inches="tight"
    )

    plt.close()

    print("\nImage inspection grid created successfully!")
    print(f"Saved at: {OUTPUT_PATH}")
    print(f"Classes inspected: {len(class_names)}")
