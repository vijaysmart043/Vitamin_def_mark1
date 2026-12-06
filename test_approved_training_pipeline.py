import contextlib
import io
import sys
import unittest
from pathlib import Path


TRAINING_SRC = (
    Path(__file__).resolve().parent
    / "training"
    / "src"
)
sys.path.insert(0, str(TRAINING_SRC))
try:
    from approved_training_pipeline import _validate_manifest_or_exit
finally:
    sys.path.remove(str(TRAINING_SRC))


class ApprovedTrainingPipelineErrorTests(unittest.TestCase):
    def test_validation_errors_block_without_disclosing_paths(self):
        private_path = "temporary-private-path/approved-image.png"
        output = io.StringIO()

        def fail_validation(*args, **kwargs):
            raise FileNotFoundError(private_path)

        with contextlib.redirect_stdout(output):
            with self.assertRaises(SystemExit) as error:
                _validate_manifest_or_exit(
                    fail_validation,
                    "approved_split_manifest.csv",
                    ["Fixture class"],
                    {"dataset_version": "fixture"},
                )

        self.assertEqual(error.exception.code, 2)
        self.assertNotIn(private_path, output.getvalue())
        self.assertIn("FileNotFoundError", output.getvalue())
        self.assertIn("PIPELINE STATUS: BLOCKED", output.getvalue())
        self.assertIn("Images loaded: NO", output.getvalue())
        self.assertIn("Models initialized: NO", output.getvalue())
        self.assertIn("Training started: NO", output.getvalue())


if __name__ == "__main__":
    unittest.main()
