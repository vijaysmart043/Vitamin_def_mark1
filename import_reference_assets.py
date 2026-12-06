"""Dry-run-first command for explicit reference-library imports."""

import argparse
import json
from pathlib import Path
import sys

from app.services.reference_library_import import import_reference_manifest
from reference_library_dry_run import (
    DEFAULT_EXTRACTED_ROOT,
    DEFAULT_ZIP_PATH,
)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=(
            "Validate an explicit reference manifest. Database and storage "
            "writes require the opt-in --execute flag."
        )
    )
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--zip-path", type=Path, default=DEFAULT_ZIP_PATH)
    parser.add_argument(
        "--extracted-root",
        type=Path,
        default=DEFAULT_EXTRACTED_ROOT,
    )
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Copy validated images and create pending reference records.",
    )
    args = parser.parse_args(argv)

    if args.execute:
        from app import create_app

        app = create_app()
        with app.app_context():
            report = import_reference_manifest(
                args.manifest,
                args.zip_path,
                args.extracted_root,
                execute=True,
            )
    else:
        report = import_reference_manifest(
            args.manifest,
            args.zip_path,
            args.extracted_root,
        )

    print(json.dumps(report, ensure_ascii=False, indent=2))
    if report["summary"]["blocked"]:
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
