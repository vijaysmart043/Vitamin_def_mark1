import zipfile
from pathlib import PurePosixPath
from collections import Counter

ZIP_PATH = "dataset/vitamin_deficiency_dataset.zip"

print("Starting dataset inspection...\n")

with zipfile.ZipFile(ZIP_PATH, "r") as archive:

    files = [
        item for item in archive.infolist()
        if not item.is_dir()
    ]

    extensions = Counter(
        PurePosixPath(item.filename).suffix.lower()
        for item in files
    )

    print("TOTAL FILES:", len(files))

    print("\nTOTAL UNCOMPRESSED SIZE:")
    total_size = sum(item.file_size for item in files)
    print(f"{total_size / (1024**3):.2f} GB")

    print("\nFILE FORMATS:")
    for extension, count in extensions.most_common():
        print(f"{extension or 'No extension'}: {count}")

    print("\nFIRST 40 FILE PATHS:")
    for item in files[:40]:
        print(item.filename)

    print("\nDATASET INSPECTION COMPLETED!")