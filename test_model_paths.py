import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import model_service
from app.model_service import ModelUnavailableError


class ModelArtifactPathTests(unittest.TestCase):
    def setUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.root = Path(self.temporary_directory.name)
        self.project_root = self.root / "project"
        self.models_directory = self.project_root / "models"
        self.models_directory.mkdir(parents=True)
        self.artifact = self.models_directory / "fixture.keras"
        self.artifact.write_bytes(b"temporary dummy artifact")
        for attribute, path in (
            ("PROJECT_ROOT", self.project_root),
            ("MODEL_DIR", self.models_directory),
        ):
            patcher = patch.object(model_service, attribute, path)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_legitimate_model_path_is_accepted(self):
        resolved = model_service._resolve_model_artifact(
            "models/fixture.keras",
            "model",
        )
        self.assertEqual(resolved, self.artifact.resolve())

    def test_absolute_and_traversal_paths_are_rejected(self):
        for path in (
            str(self.artifact.resolve()),
            "models/../outside.keras",
            "C:models/fixture.keras",
        ):
            with self.subTest(path=path):
                with self.assertRaises(ModelUnavailableError):
                    model_service._resolve_model_artifact(path, "model")

    def test_file_symlink_outside_models_is_rejected_when_supported(self):
        outside = self.root / "outside.keras"
        outside.write_bytes(b"temporary dummy artifact")
        link = self.models_directory / "linked.keras"
        try:
            link.symlink_to(outside)
        except OSError as exc:
            self.skipTest(
                "file symlink creation failed with {}: {}".format(
                    type(exc).__name__,
                    exc,
                )
            )
        self.addCleanup(link.unlink, missing_ok=True)

        with self.assertRaises(ModelUnavailableError):
            model_service._resolve_model_artifact(
                "models/linked.keras",
                "model",
            )

    def _create_junction(self, junction, target):
        if os.name != "nt":
            self.skipTest("Windows junctions are only supported on Windows.")
        result = subprocess.run(
            [
                "cmd.exe",
                "/c",
                "mklink",
                "/J",
                str(junction),
                str(target),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            self.skipTest(
                "The environment cannot create a junction: "
                + result.stderr.strip()
            )
        self.addCleanup(junction.rmdir)

    def test_child_junction_outside_models_is_rejected(self):
        outside = self.root / "outside"
        outside.mkdir()
        (outside / "fixture.keras").write_bytes(b"temporary dummy artifact")
        junction = self.models_directory / "linked"
        self._create_junction(junction, outside)

        with self.assertRaises(ModelUnavailableError):
            model_service._resolve_model_artifact(
                "models/linked/fixture.keras",
                "model",
            )

    def test_models_root_junction_outside_project_is_rejected(self):
        outside = self.root / "outside"
        outside.mkdir()
        (outside / "fixture.keras").write_bytes(b"temporary dummy artifact")
        self.artifact.unlink()
        self.models_directory.rmdir()
        self._create_junction(self.models_directory, outside)

        with self.assertRaises(ModelUnavailableError):
            model_service._resolve_model_artifact(
                "models/fixture.keras",
                "model",
            )


if __name__ == "__main__":
    unittest.main()
