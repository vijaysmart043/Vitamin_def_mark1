import hashlib
import json
import os
from pathlib import Path

import pandas as pd
from PIL import Image

from app import create_app
from app.extensions import db
from app.models import DatasetRecord


ROOT = Path(__file__).resolve().parent

MANIFEST = (
    ROOT / "research" / "metrics"
    / "consolidated_training_candidate_manifest.csv"
)

CANDIDATES = {
    "19452": {
        "filename": "PHIL_19452_lores.jpg",
        "sha256": "75583b2fa1de93d6f9b0c4009a185d23e6b10acd8aadce712ba70bfc5cf41444",
        "target_class": "Vitamin C deficiency",
        "modality": "RIB_HISTOPATHOLOGY",
    },
    "21255": {
        "filename": "PHIL_21255_lores.jpg",
        "sha256": "b7f6738eaebd052e56b5a0dc8bd225bce009277cb148c6ca45c97513cd17c0cb",
        "target_class": "Vitamin B3 deficiency",
        "modality": "SPINAL_CORD_HISTOPATHOLOGY",
    },
    "28700": {
        "filename": "PHIL_28700_lores.jpg",
        "sha256": "a495bec4e4bdbb8a5b2fc7a6477c6230190b0ca74acd8624a35ef4b4c8e9d732",
        "target_class": "Vitamin B3 deficiency",
        "modality": "GROSS_PATHOLOGY",
    },
}

IMAGE_DIR = (
    ROOT / "dataset" / "external_sources"
    / "cdc_recovered_candidates"
)


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main():
    if not MANIFEST.is_file():
        raise FileNotFoundError(MANIFEST)

    df = pd.read_csv(MANIFEST, dtype=str).fillna("")

    required = {
        "source_record_id",
        "source_family",
        "target_class",
        "modality",
        "image_path",
        "expected_sha256",
        "actual_sha256",
        "image_verified",
        "training_approval_final",
    }

    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Manifest columns missing: {sorted(missing)}")

    if df["source_record_id"].duplicated().any():
        raise ValueError("Duplicate source IDs detected. Stopping.")

    verified_files = {}

    # Verify every candidate before modifying anything.
    for source_id, info in CANDIDATES.items():
        image_path = IMAGE_DIR / info["filename"]

        if not image_path.is_file():
            raise FileNotFoundError(image_path)

        with Image.open(image_path) as image:
            if image.format != "JPEG":
                raise ValueError(f"{image_path.name} is not JPEG")
            image.verify()

        actual_hash = sha256_file(image_path)

        if actual_hash != info["sha256"]:
            raise ValueError(
                f"SHA-256 mismatch for {image_path.name}"
            )

        verified_files[source_id] = image_path

    # Validate manifest identity and expected class/modality.
    for source_id, info in CANDIDATES.items():
        matches = df.index[
            df["source_record_id"].str.strip() == source_id
        ].tolist()

        if len(matches) != 1:
            raise ValueError(
                f"Expected exactly one manifest row for {source_id}; "
                f"found {len(matches)}"
            )

        index = matches[0]
        row = df.loc[index]

        if row["source_family"].strip() != "CDC PHIL":
            raise ValueError(f"Unexpected source family for {source_id}")

        if row["target_class"].strip() != info["target_class"]:
            raise ValueError(f"Target class mismatch for {source_id}")

        if row["modality"].strip() != info["modality"]:
            raise ValueError(f"Modality mismatch for {source_id}")

        if row["training_approval_final"].strip().lower() in {
            "yes", "true", "approved"
        }:
            raise ValueError(
                f"{source_id} is already marked approved. Stopping."
            )

    app = create_app()

    with app.app_context():
        records = {}

        # Check all database records before modifying any.
        for source_id, info in CANDIDATES.items():
            image_id = f"CDC PHIL-{source_id}"

            record = DatasetRecord.query.filter_by(
                image_id=image_id
            ).first()

            if record is None:
                raise ValueError(f"Database record not found: {image_id}")

            if record.target_class != info["target_class"]:
                raise ValueError(f"Database class mismatch: {image_id}")

            if record.training_approved:
                raise ValueError(
                    f"{image_id} is already approved. Stopping."
                )

            records[source_id] = record

        # Prepare the updated manifest.
        for source_id, info in CANDIDATES.items():
            index = df.index[
                df["source_record_id"].str.strip() == source_id
            ][0]

            relative_path = (
                Path("dataset")
                / "external_sources"
                / "cdc_recovered_candidates"
                / info["filename"]
            ).as_posix()

            digest = info["sha256"]

            updates = {
                "image_path": relative_path,
                "expected_sha256": digest,
                "actual_sha256": digest,
                "file_exists": "True",
                "image_valid": "True",
                "sha256_matches": "True",
                "image_verified": "True",
                "image_error": "",
                "image_source_url": (
                    f"https://wwwn.cdc.gov/phil/Details.aspx?pid={source_id}"
                ),
                "direct_image_url": (
                    f"https://wwwn.cdc.gov/phil/PHIL_Images/"
                    f"{source_id}/{source_id}_lores.jpg"
                ),
                "clinical_and_rights_reviewed": "False",
                "training_approved": "False",
                "training_approval_final": "No",
                "final_training_decision": "NOT_APPROVED_PENDING_REVIEW",
            }

            for column, value in updates.items():
                if column not in df.columns:
                    df[column] = ""
                df.at[index, column] = value

        # Write a temporary CSV before committing the database.
        temp_manifest = MANIFEST.with_suffix(".recovery.tmp")
        df.to_csv(temp_manifest, index=False, encoding="utf-8-sig")

        try:
            for source_id, info in CANDIDATES.items():
                record = records[source_id]
                image_path = verified_files[source_id]

                relative_path = image_path.relative_to(ROOT).as_posix()
                digest = info["sha256"]

                metadata = json.loads(
                    record.research_metadata_json or "{}"
                )

                # Update technical provenance only.
                metadata.update({
                    "image_path": relative_path,
                    "expected_sha256": digest,
                    "actual_sha256": digest,
                    "file_exists": "True",
                    "image_valid": "True",
                    "sha256_matches": "True",
                    "image_verified": "True",
                    "image_error": "",
                    "image_source_url": (
                        f"https://wwwn.cdc.gov/phil/Details.aspx?pid={source_id}"
                    ),
                    "direct_image_url": (
                        f"https://wwwn.cdc.gov/phil/PHIL_Images/"
                        f"{source_id}/{source_id}_lores.jpg"
                    ),
                    "clinical_and_rights_reviewed": "False",
                    "training_approved": "False",
                    "training_approval_final": "No",
                    "final_training_decision": "NOT_APPROVED_PENDING_REVIEW",
                })

                record.image_path = relative_path
                record.source_url = (
                    f"https://wwwn.cdc.gov/phil/Details.aspx?pid={source_id}"
                )
                record.research_metadata_json = json.dumps(
                    metadata,
                    ensure_ascii=False
                )

                # Deliberately preserve:
                # record.licence
                # record.review_status
                # record.training_approved
                # admin_review and final_training_review metadata

            db.session.commit()

        except Exception:
            db.session.rollback()
            if temp_manifest.exists():
                temp_manifest.unlink()
            raise

        os.replace(temp_manifest, MANIFEST)

        print("=" * 70)
        print("CDC IMAGE RECOVERY UPDATE")
        print("=" * 70)

        for source_id in CANDIDATES:
            record = records[source_id]
            print(f"\n{record.image_id}")
            print("Database ID:", record.id)
            print("Image path:", record.image_path)
            print("Review status:", record.review_status)
            print("Training approved:", record.training_approved)
            print("Source URL:", record.source_url)

        print("\nManifest updated:", MANIFEST)
        print("Existing records updated:", len(records))
        print("New records inserted: 0")
        print("Training approvals granted: 0")
        print("Clinical/rights decisions changed: 0")
        print("\nRECOVERY UPDATE COMPLETE")


if __name__ == "__main__":
    main()
