from io import BytesIO
import importlib.util
import json
import os
from pathlib import Path

import pandas as pd

try:
    from .dataset_identity import compute_split_identity, sha256_bytes
except ImportError:
    from dataset_identity import compute_split_identity, sha256_bytes


ROOT = Path(__file__).resolve().parents[2]

SOURCE = (
    ROOT
    / "research"
    / "metrics"
    / "final_record_adjudication_register_reconciled_v1.csv"
)
AUDIT = ROOT / "research" / "metrics" / "dataset_eligibility_audit_v1.csv"
CONFIG = ROOT / "training" / "config" / "model_config.json"
SPLIT_MANIFEST = (
    ROOT / "training" / "data" / "approved_split_manifest.csv"
)
APPROVAL_BINDING = (
    ROOT / "training" / "config" / "approval_binding.json"
)
APPROVAL_SIGNATURE = (
    ROOT / "training" / "config" / "approval_binding.sig"
)
APPROVAL_PUBLIC_KEY_ENV = "VITASCAN_APPROVAL_PUBLIC_KEY_PATH"

SOURCE_COLUMNS = {
    "source_family",
    "source_record_id",
    "training_approval_final",
    "admin_training_approved",
    "dataset_partition",
}
AUDIT_COLUMNS = {
    "source_family",
    "source_record_id",
    "eligibility_status",
    "blocker_count",
    "exclusion_reasons",
}
MANIFEST_COLUMNS = {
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
BINDING_COLUMNS = {
    "binding_version",
    "dataset_version",
    "dataset_manifest_sha256",
    "split_identity",
    "source_register_sha256",
    "audit_register_sha256",
}
VALID_PARTITIONS = {"train", "validation", "test"}
MAX_METADATA_BYTES = 16 * 1024 * 1024


def _read_bytes(path):
    content = path.read_bytes()
    if not content or len(content) > MAX_METADATA_BYTES:
        raise ValueError("metadata file size is invalid")
    return content


def _approval_signature_blocker(signature_bytes):
    if len(signature_bytes) != 64:
        return "APPROVAL_SIGNATURE_INVALID"

    public_key_value = os.environ.get(
        APPROVAL_PUBLIC_KEY_ENV,
        "",
    ).strip()
    if not public_key_value:
        return "APPROVAL_PUBLIC_KEY_NOT_CONFIGURED"

    public_key_path = Path(public_key_value)
    if not public_key_path.is_absolute():
        return "APPROVAL_PUBLIC_KEY_PATH_INVALID"

    try:
        trusted_root = ROOT.resolve(strict=True)
        resolved_key_path = public_key_path.resolve(strict=True)
        resolved_key_path.relative_to(trusted_root)
    except ValueError:
        pass
    except (OSError, RuntimeError):
        return "APPROVAL_PUBLIC_KEY_UNAVAILABLE"
    else:
        return "APPROVAL_PUBLIC_KEY_NOT_EXTERNAL"

    if not resolved_key_path.is_file():
        return "APPROVAL_PUBLIC_KEY_UNAVAILABLE"

    try:
        cryptography_spec = importlib.util.find_spec("cryptography")
    except (ImportError, ValueError):
        cryptography_spec = None
    if cryptography_spec is None:
        return "ED25519_VERIFIER_UNAVAILABLE"

    return "ED25519_VERIFIER_NOT_IMPLEMENTED"


def _read_csv(path, required_columns):
    content = _read_bytes(path)
    frame = pd.read_csv(
        BytesIO(content),
        dtype=str,
        keep_default_na=False,
    )
    if frame.empty:
        raise ValueError("approval table has no records")
    if required_columns - set(frame.columns):
        raise ValueError("approval table is missing required columns")
    return content, frame


def _record_keys(frame):
    return list(
        zip(
            frame["source_family"].str.strip(),
            frame["source_record_id"].str.strip(),
        )
    )


def _validate_registers(source, audit):
    for frame, columns in (
        (source, SOURCE_COLUMNS),
        (audit, AUDIT_COLUMNS - {"exclusion_reasons"}),
    ):
        for column in columns:
            values = frame[column]
            if values.str.strip().eq("").any():
                raise ValueError("approval table contains empty fields")

    source_keys = _record_keys(source)
    audit_keys = _record_keys(audit)
    if len(set(source_keys)) != len(source_keys):
        raise ValueError("source approval keys are duplicated")
    if len(set(audit_keys)) != len(audit_keys):
        raise ValueError("audit approval keys are duplicated")
    if set(source_keys) != set(audit_keys):
        raise ValueError("source and audit approval records differ")

    if not source["training_approval_final"].eq("Yes").all():
        raise ValueError("final training approval is incomplete")
    if not (
        source["admin_training_approved"]
        .str.strip()
        .str.lower()
        .eq("true")
        .all()
    ):
        raise ValueError("administrative training approval is incomplete")
    if not source["dataset_partition"].isin(VALID_PARTITIONS).all():
        raise ValueError("source dataset partitions are invalid")

    if not audit["eligibility_status"].eq(
        "ELIGIBLE_FOR_SPLIT_REVIEW_NOT_TRAINING"
    ).all():
        raise ValueError("audit contains ineligible records")
    blocker_counts = pd.to_numeric(audit["blocker_count"], errors="raise")
    if not blocker_counts.eq(0).all():
        raise ValueError("audit blockers remain")
    if audit["exclusion_reasons"].str.strip().ne("").any():
        raise ValueError("audit exclusions remain")

    return dict(zip(source_keys, source["dataset_partition"]))


def _validate_split_manifest(manifest, source_partitions):
    if MANIFEST_COLUMNS - set(manifest.columns):
        raise ValueError("split manifest is missing required columns")
    if manifest.empty:
        raise ValueError("split manifest has no records")

    for column in MANIFEST_COLUMNS:
        if manifest[column].str.strip().eq("").any():
            raise ValueError("split manifest contains empty fields")

    if not manifest["partition"].isin(VALID_PARTITIONS).all():
        raise ValueError("split manifest partitions are invalid")
    if not manifest["licence_clearance"].str.strip().str.lower().eq(
        "true"
    ).all():
        raise ValueError("split manifest licence approval is incomplete")
    if not manifest["training_approval"].str.strip().str.lower().eq(
        "true"
    ).all():
        raise ValueError("split manifest training approval is incomplete")
    if not manifest["final_target_approved"].str.strip().str.lower().eq(
        "true"
    ).all():
        raise ValueError("split manifest target approval is incomplete")
    if not manifest["synthetic_only"].str.strip().str.lower().eq(
        "false"
    ).all():
        raise ValueError("split manifest contains synthetic records")

    keys = _record_keys(manifest)
    if len(set(keys)) != len(keys):
        raise ValueError("split manifest approval keys are duplicated")
    if not set(keys).issubset(source_partitions):
        raise ValueError("split manifest contains unapproved records")
    if any(
        source_partitions[key] != partition
        for key, partition in zip(keys, manifest["partition"])
    ):
        raise ValueError("split manifest partitions differ from approvals")
    if set(manifest["partition"]) != VALID_PARTITIONS:
        raise ValueError("split manifest must contain every partition")


def _authorization_context():
    required_paths = (
        SOURCE,
        AUDIT,
        CONFIG,
        SPLIT_MANIFEST,
        APPROVAL_BINDING,
        APPROVAL_SIGNATURE,
    )
    if any(not path.is_file() for path in required_paths):
        return None, ["REQUIRED_AUTHORIZATION_FILE_MISSING"]

    failures = []
    try:
        config_bytes = _read_bytes(CONFIG)
        config = json.loads(config_bytes)
        if not isinstance(config, dict):
            return None, ["MODEL_CONFIGURATION_INVALID"]
        if config.get("training_status") != "APPROVED":
            failures.append("CONFIGURATION_TRAINING_STATUS_NOT_APPROVED")
        governance = config.get("data_governance")
        if (
            not isinstance(governance, dict)
            or governance.get("allow_unapproved_records") is not False
        ):
            failures.append("UNAPPROVED_RECORD_POLICY_NOT_FAIL_CLOSED")
        if failures:
            return None, failures

        source_bytes, source = _read_csv(SOURCE, SOURCE_COLUMNS)
        audit_bytes, audit = _read_csv(AUDIT, AUDIT_COLUMNS)
        manifest_bytes, manifest = _read_csv(
            SPLIT_MANIFEST,
            MANIFEST_COLUMNS,
        )
        binding_bytes = _read_bytes(APPROVAL_BINDING)
        binding = json.loads(binding_bytes)
        if not isinstance(binding, dict) or set(binding) != BINDING_COLUMNS:
            return None, ["APPROVAL_BINDING_SCHEMA_INVALID"]
        if (
            type(binding.get("binding_version")) is not int
            or binding["binding_version"] != 1
        ):
            return None, ["APPROVAL_BINDING_VERSION_INVALID"]

        source_partitions = _validate_registers(source, audit)
        _validate_split_manifest(manifest, source_partitions)

        dataset_version = SPLIT_MANIFEST.name
        dataset_hash = sha256_bytes(manifest_bytes)
        split_identity = compute_split_identity(
            manifest.to_dict(orient="records"),
            dataset_version,
        )
        expected_binding = {
            "dataset_version": dataset_version,
            "dataset_manifest_sha256": dataset_hash,
            "split_identity": split_identity,
            "source_register_sha256": sha256_bytes(source_bytes),
            "audit_register_sha256": sha256_bytes(audit_bytes),
        }
        if any(
            binding.get(key) != value
            for key, value in expected_binding.items()
        ):
            return None, ["APPROVAL_BINDING_MISMATCH"]

        signature_bytes = _read_bytes(APPROVAL_SIGNATURE)
        signature_blocker = _approval_signature_blocker(signature_bytes)
        if signature_blocker:
            return None, [signature_blocker]

        return {
            **expected_binding,
            "approval_binding_sha256": sha256_bytes(binding_bytes),
        }, []
    except (
        OSError,
        UnicodeError,
        json.JSONDecodeError,
        pd.errors.EmptyDataError,
        pd.errors.ParserError,
        TypeError,
        ValueError,
        OverflowError,
        RecursionError,
    ):
        return None, ["AUTHORIZATION_METADATA_INVALID"]


def check_training_authorization():
    identity, failures = _authorization_context()
    return identity is not None, failures


def get_approved_dataset_identity():
    identity, failures = _authorization_context()
    if identity is None:
        raise RuntimeError(
            "TRAINING BLOCKED — DATASET AUTHORIZATION REQUIREMENTS NOT MET: "
            + ", ".join(failures)
        )
    return identity


def require_training_authorization():
    return get_approved_dataset_identity()


if __name__ == "__main__":
    authorized, failures = check_training_authorization()

    print("===== TRAINING AUTHORIZATION GUARD =====")
    print("Authorization:", "GRANTED" if authorized else "BLOCKED")

    for failure in failures:
        print("BLOCKER:", failure)

    print("Images loaded: NO")
    print("Models initialized: NO")
    print("Training started: NO")

    if authorized:
        print("GUARD RESULT: PASS")
    else:
        print("GUARD RESULT: BLOCKED AS EXPECTED")
