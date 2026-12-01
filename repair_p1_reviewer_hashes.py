
from pathlib import Path
import pandas as pd

REVIEW_FILE = Path(
    "research/metrics/p1_manual_reviewer_register.csv"
)

SOURCE_FILES = [
    Path("research/metrics/cross_source_master_inventory.csv"),
    Path("research/metrics/final_source_image_integrity_audit.csv"),
]

BACKUP_FILE = REVIEW_FILE.with_name(
    "p1_manual_reviewer_register_before_hash_repair.csv"
)

TARGET_IDS = [
    "PMC7260157_FIG1",
    "PMC3519260_FIG1",
    "PMC3519260_FIG2",
    "PMC11979562_FIG1",
    "PMC11979562_FIG2",
]

if not REVIEW_FILE.exists():
    raise FileNotFoundError(REVIEW_FILE)

review = pd.read_csv(
    REVIEW_FILE, dtype=str
).fillna("")

if not BACKUP_FILE.exists():
    review.to_csv(
        BACKUP_FILE,
        index=False,
        encoding="utf-8-sig"
    )

source_hashes = {}

for source_file in SOURCE_FILES:
    if not source_file.exists():
        raise FileNotFoundError(source_file)

    source = pd.read_csv(
        source_file, dtype=str
    ).fillna("")

    id_col = "source_record_id"
    hash_col = "sha256"

    if id_col not in source.columns:
        raise ValueError(f"Missing {id_col}: {source_file}")

    if hash_col not in source.columns:
        raise ValueError(f"Missing {hash_col}: {source_file}")

    for target in TARGET_IDS:
        matches = source[
            source[id_col].str.strip() == target
        ]

        values = set(
            matches[hash_col].str.strip()
        ) - {""}

        if len(values) > 1:
            raise ValueError(
                f"Conflicting hashes for {target} in {source_file}"
            )

        if values:
            value = next(iter(values))

            if target in source_hashes:
                if source_hashes[target] != value:
                    raise ValueError(
                        f"Source files disagree for {target}"
                    )
            else:
                source_hashes[target] = value

missing = set(TARGET_IDS) - set(source_hashes)

if missing:
    raise ValueError(
        f"Missing authoritative hashes: {sorted(missing)}"
    )

for target, digest in source_hashes.items():
    mask = review["source_record_id"].str.strip() == target

    if mask.sum() != 1:
        raise ValueError(
            f"Expected exactly one reviewer row for {target}"
        )

    existing = review.loc[mask, "sha256"].iloc[0].strip()

    if existing and existing != digest:
        raise ValueError(
            f"Existing hash conflict for {target}"
        )

    review.loc[mask, "sha256"] = digest

review.to_csv(
    REVIEW_FILE,
    index=False,
    encoding="utf-8-sig"
)

print("\n========== HASH REPAIR ==========")
print("Recovered hashes:", len(source_hashes))
print("Backup:", BACKUP_FILE)

for target, digest in source_hashes.items():
    print(target, "|", digest)

print("\nTOTAL POPULATED HASHES:",
      (review["sha256"].str.strip() != "").sum(),
      "/", len(review))

print("TRAINING APPROVAL:",
      review["training_approval"].value_counts().to_dict())

print("\nHASH REPAIR COMPLETED")
