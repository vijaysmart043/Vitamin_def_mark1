import hashlib
import json


SPLIT_IDENTITY_FIELDS = (
    "source_family",
    "source_record_id",
    "patient_group_id",
    "partition",
)


def sha256_bytes(value):
    return hashlib.sha256(value).hexdigest()


def compute_split_identity(records, dataset_version):
    split_records = sorted(
        [
            str(record[field]).strip()
            for field in SPLIT_IDENTITY_FIELDS
        ]
        for record in records
    )
    identity = {
        "dataset_version": dataset_version,
        "split_records": split_records,
    }
    canonical = json.dumps(
        identity,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode("utf-8")
    return sha256_bytes(canonical)
