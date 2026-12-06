import csv
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from PIL import Image

from reference_library_dry_run import (
    build_audit_report,
    write_audit_reports,
)


class ReferenceLibraryDryRunTests(unittest.TestCase):
    def _jpeg_bytes(self, color="red"):
        output = io.BytesIO()
        Image.new("RGB", (20, 16), color).save(output, format="JPEG")
        return output.getvalue()

    def _webp_bytes(self, color="red"):
        output = io.BytesIO()
        Image.new("RGB", (20, 16), color).save(output, format="WEBP")
        return output.getvalue()

    def _image_bytes(self, format_name, color="red"):
        output = io.BytesIO()
        Image.new("RGB", (20, 16), color).save(output, format=format_name)
        return output.getvalue()

    def _write_zip(self, path, entries):
        with zipfile.ZipFile(path, "w") as archive:
            for name, content in entries:
                archive.writestr(name, content)

    def _assert_duplicate_stats_are_consistent(self, summary):
        self.assertEqual(
            summary["unique_sha256"],
            summary["singleton_hashes"] + summary["duplicate_groups"],
        )
        self.assertEqual(
            summary["hashed_occurrences"],
            summary["singleton_hashes"] + summary["duplicate_occurrences"],
        )
        self.assertEqual(
            summary["duplicate_occurrences"],
            summary["duplicate_groups"] + summary["extra_duplicate_copies"],
        )

    def test_reports_one_unique_image_as_a_singleton(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            zip_path = root / "kaggle.zip"
            extracted = root / "extracted"
            extracted.mkdir()
            self._write_zip(
                zip_path,
                [("dataset/Label/only.jpg", self._jpeg_bytes())],
            )

            report = build_audit_report(zip_path, extracted)

        summary = report["summary"]
        self.assertEqual(summary["unique_sha256"], 1)
        self.assertEqual(summary["singleton_hashes"], 1)
        self.assertEqual(summary["duplicate_groups"], 0)
        self.assertEqual(summary["duplicate_occurrences"], 0)
        self.assertEqual(summary["extra_duplicate_copies"], 0)
        self._assert_duplicate_stats_are_consistent(summary)

    def test_accepts_webp_content_independent_of_filename_extension(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            zip_path = root / "kaggle.zip"
            extracted = root / "extracted"
            extracted.mkdir()
            webp_bytes = self._webp_bytes()
            self._write_zip(zip_path, [
                ("dataset/Label/image.jpeg", webp_bytes),
                ("dataset/Label/image.png", webp_bytes),
            ])

            report = build_audit_report(zip_path, extracted)

        records = report["records"]
        self.assertEqual(len(records), 2)
        self.assertEqual(
            {record["filename_extension"] for record in records},
            {".jpeg", ".png"},
        )
        self.assertEqual(
            {record["detected_format"] for record in records},
            {"WEBP"},
        )
        self.assertTrue(all(
            record["integrity_status"] == "VALID"
            for record in records
        ))

    def test_preserves_extension_and_reports_corrupt_image(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            zip_path = root / "kaggle.zip"
            extracted = root / "extracted"
            extracted.mkdir()
            self._write_zip(
                zip_path,
                [("dataset/Label/corrupt.jpeg", b"not an image")],
            )

            report = build_audit_report(zip_path, extracted)

        record = report["records"][0]
        self.assertEqual(record["filename_extension"], ".jpeg")
        self.assertEqual(record["detected_format"], "")
        self.assertEqual(
            record["integrity_status"],
            "NON_IMAGE",
        )

    def test_classifies_corrupt_truncated_and_unsupported_images_separately(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            zip_path = root / "kaggle.zip"
            extracted = root / "extracted"
            extracted.mkdir()
            corrupt_png = bytearray(self._image_bytes("PNG"))
            corrupt_png[45] ^= 0xFF
            jpeg = self._jpeg_bytes()
            self._write_zip(zip_path, [
                ("dataset/Label/corrupt.png", bytes(corrupt_png)),
                ("dataset/Label/truncated.jpg", jpeg[:len(jpeg) // 2]),
                ("dataset/Label/unsupported.bmp", self._image_bytes("BMP")),
                ("dataset/Label/not-image.jpg", b"not an image"),
            ])

            report = build_audit_report(zip_path, extracted)

        statuses = {
            record["source_path"]: record["integrity_status"]
            for record in report["records"]
        }
        self.assertEqual(
            statuses["dataset/Label/corrupt.png"],
            "CORRUPT_IMAGE",
        )
        self.assertEqual(
            statuses["dataset/Label/truncated.jpg"],
            "TRUNCATED_IMAGE",
        )
        self.assertEqual(
            statuses["dataset/Label/unsupported.bmp"],
            "UNSUPPORTED_FORMAT",
        )
        self.assertEqual(
            statuses["dataset/Label/not-image.jpg"],
            "NON_IMAGE",
        )

    def test_reports_two_identical_copies_as_one_duplicate_group(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            zip_path = root / "kaggle.zip"
            extracted = root / "extracted"
            extracted.mkdir()
            image_bytes = self._jpeg_bytes()
            self._write_zip(zip_path, [
                ("dataset/Label/first.jpg", image_bytes),
                ("dataset/Label/second.jpg", image_bytes),
            ])

            report = build_audit_report(zip_path, extracted)

        summary = report["summary"]
        self.assertEqual(summary["unique_sha256"], 1)
        self.assertEqual(summary["singleton_hashes"], 0)
        self.assertEqual(summary["duplicate_groups"], 1)
        self.assertEqual(summary["duplicate_occurrences"], 2)
        self.assertEqual(summary["extra_duplicate_copies"], 1)
        self._assert_duplicate_stats_are_consistent(summary)

    def test_reports_three_copies_and_one_unrelated_image(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            zip_path = root / "kaggle.zip"
            extracted = root / "extracted"
            extracted.mkdir()
            repeated_bytes = self._jpeg_bytes()
            self._write_zip(zip_path, [
                ("dataset/Label/copy-1.jpg", repeated_bytes),
                ("dataset/Label/copy-2.jpg", repeated_bytes),
                ("dataset/Label/copy-3.jpg", repeated_bytes),
                ("dataset/Label/unrelated.jpg", self._jpeg_bytes("blue")),
            ])

            report = build_audit_report(zip_path, extracted)

        summary = report["summary"]
        self.assertEqual(summary["unique_sha256"], 2)
        self.assertEqual(summary["singleton_hashes"], 1)
        self.assertEqual(summary["duplicate_groups"], 1)
        self.assertEqual(summary["duplicate_occurrences"], 3)
        self.assertEqual(summary["extra_duplicate_copies"], 2)
        self._assert_duplicate_stats_are_consistent(summary)

    def test_scans_sources_hashes_duplicates_and_flags_label_conflicts(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            zip_path = root / "kaggle.zip"
            extracted = root / "extracted"
            extracted.mkdir()
            image_bytes = self._jpeg_bytes()
            self._write_zip(zip_path, [
                ("dataset/Label A/one.jpg", image_bytes),
                ("dataset/Label B/copy.jpg", image_bytes),
                ("dataset/Label A/broken.jpg", b"not an image"),
                ("../outside/unsafe.jpg", image_bytes),
            ])
            (extracted / "Label A").mkdir()
            (extracted / "Other Label").mkdir()
            (extracted / "Label A" / "copy.jpg").write_bytes(image_bytes)
            (extracted / "Other Label" / "same.png").write_bytes(image_bytes)

            report = build_audit_report(zip_path, extracted)

        summary = report["summary"]
        self.assertEqual(summary["image_occurrences"], 6)
        self.assertEqual(summary["hashed_occurrences"], 4)
        self.assertEqual(summary["hashed_file_occurrences"], 5)
        self.assertEqual(summary["duplicate_groups"], 1)
        self.assertEqual(summary["singleton_hashes"], 0)
        self.assertEqual(summary["duplicate_occurrences"], 4)
        self.assertEqual(summary["extra_duplicate_copies"], 3)
        self.assertEqual(summary["cross_folder_label_conflict_groups"], 1)
        self._assert_duplicate_stats_are_consistent(summary)
        self.assertEqual(report["database_writes"], 0)
        conflict = report["cross_folder_label_conflicts"][0]
        self.assertEqual(conflict["occurrences"], 4)
        self.assertEqual(
            set(conflict["source_labels_unverified"]),
            {"Label A", "Label B", "Other Label"},
        )

        records = report["records"]
        unsafe = next(row for row in records if row["source_path"].startswith("../"))
        broken = next(row for row in records if row["source_path"].endswith("broken.jpg"))
        self.assertEqual(unsafe["integrity_status"], "UNSAFE_PATH")
        self.assertEqual(broken["integrity_status"], "NON_IMAGE")
        self.assertTrue(all(
            "body_area" not in row and "target_class" not in row
            for row in records
        ))

    def test_reports_export_csv_and_json_without_overwriting(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            zip_path = root / "kaggle.zip"
            extracted = root / "extracted"
            extracted.mkdir()
            self._write_zip(
                zip_path,
                [("dataset/Unverified Folder/example.jpg", self._jpeg_bytes())],
            )
            report = build_audit_report(zip_path, extracted)
            output_dir = root / "reports"
            csv_path, json_path = write_audit_reports(report, output_dir)

            with csv_path.open(encoding="utf-8-sig", newline="") as file:
                rows = list(csv.DictReader(file))
            stored_report = json.loads(json_path.read_text(encoding="utf-8"))

            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["filename_extension"], ".jpg")
            self.assertEqual(
                rows[0]["source_label_unverified"],
                "Unverified Folder",
            )
            self.assertEqual(
                stored_report["records"][0]["source_label_unverified"],
                "Unverified Folder",
            )
            self.assertNotIn("body_area", rows[0])
            self.assertEqual(stored_report["reference_approvals"], 0)
            self.assertEqual(stored_report["training_approvals"], 0)
            with self.assertRaises(FileExistsError):
                write_audit_reports(report, output_dir)

    def test_rejects_missing_sources(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with self.assertRaises(FileNotFoundError):
                build_audit_report(root / "missing.zip", root / "missing")


if __name__ == "__main__":
    unittest.main()
