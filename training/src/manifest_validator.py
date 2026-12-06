"""Validate an explicitly approved patient-group-aware training manifest."""

from pathlib import Path
import hashlib
from io import BytesIO
import pandas as pd

try:
    from .dataset_identity import compute_split_identity, sha256_bytes
except ImportError:
    from dataset_identity import compute_split_identity, sha256_bytes


REQUIRED_COLUMNS = {
    "source_family",
    "source_record_id",
    "image_path",
    "target_class",
    "patient_group_id",
    "partition",
    "modality",
    "sha256",
    "licence_clearance",
    "training_approval",
    "final_target_approved",
    "synthetic_only",
}

VALID_PARTITIONS = {"train", "validation", "test"}


def validate_manifest(manifest_path, class_names, approved_identity=None):
    path = Path(manifest_path)

    if not path.is_file():
        raise FileNotFoundError("Approved split manifest is missing.")

    manifest_bytes = path.read_bytes()
    if not manifest_bytes:
        raise ValueError("Training manifest is empty.")
    manifest_sha256 = sha256_bytes(manifest_bytes)
    df = pd.read_csv(
        BytesIO(manifest_bytes),
        dtype=str,
        keep_default_na=False,
    )

    missing = REQUIRED_COLUMNS - set(df.columns)
    if missing:
        raise ValueError(
            f"Missing required columns: {sorted(missing)}"
        )

    if df.empty:
        raise ValueError("Training manifest is empty.")

    if df[list(REQUIRED_COLUMNS)].apply(
        lambda column: column.str.strip().eq("")
    ).any().any():
        raise ValueError("Manifest contains empty required fields.")

    if df.duplicated(["source_family", "source_record_id"]).any():
        raise ValueError("Duplicate approval records detected.")
    if not set(df["partition"]).issubset(VALID_PARTITIONS):
        raise ValueError("Invalid partition value.")

    if not set(df["target_class"]).issubset(set(class_names)):
        raise ValueError("Unknown or unapproved target class.")

    for column in (
        "licence_clearance",
        "training_approval",
        "final_target_approved"
    ):
        if not df[column].str.lower().eq("true").all():
            raise ValueError(
                f"Not all records have {column}=true."
            )

    if not df["synthetic_only"].str.lower().eq("false").all():
        raise ValueError(
            "The authorized image manifest must exclude synthetic data."
        )

    dataset_version = path.name
    split_identity = compute_split_identity(
        df.to_dict(orient="records"),
        dataset_version,
    )
    if approved_identity is not None and any(
        approved_identity.get(key) != value
        for key, value in (
            ("dataset_version", dataset_version),
            ("dataset_manifest_sha256", manifest_sha256),
            ("split_identity", split_identity),
        )
    ):
        raise ValueError(
            "Training manifest does not match its approved identity."
        )

    if df.duplicated(["image_path"]).any():
        raise ValueError("Duplicate image paths detected.")

    if df.duplicated(["patient_group_id", "image_path"]).any():
        raise ValueError("Duplicate patient/image records detected.")

    partition_groups = {
        partition: set(
            df.loc[df["partition"] == partition, "patient_group_id"]
        )
        for partition in VALID_PARTITIONS
    }

    for first, second in (
        ("train", "validation"),
        ("train", "test"),
        ("validation", "test")
    ):
        overlap = partition_groups[first] & partition_groups[second]
        if overlap:
            raise ValueError(
                f"Patient leakage between {first} and {second}: "
                f"{len(overlap)} groups."
            )

    for _, record in df.iterrows():
        image_path = Path(record["image_path"])

        if not image_path.is_file():
            raise FileNotFoundError(
                f"Approved image missing: {image_path}"
            )

        digest = hashlib.sha256(image_path.read_bytes()).hexdigest()

        if digest.lower() != record["sha256"].lower():
            raise ValueError(
                f"SHA-256 mismatch: {image_path}"
            )

    for partition in VALID_PARTITIONS:
        subset = df[df["partition"] == partition]
        if subset.empty:
            raise ValueError(f"Partition is empty: {partition}")

        missing_classes = set(class_names) - set(subset["target_class"])
        if missing_classes:
            raise ValueError(
                f"{partition} is missing classes: "
                f"{sorted(missing_classes)}"
            )

    print("APPROVED MANIFEST VALIDATION: PASSED")
    print("Records:", len(df))
    print("Patient groups:", df["patient_group_id"].nunique())

    for partition in sorted(VALID_PARTITIONS):
        subset = df[df["partition"] == partition]
        print(
            f"{partition}: {len(subset)} images, "
            f"{subset['patient_group_id'].nunique()} patient groups"
        )

    return df
