
from pathlib import Path
from datetime import datetime
import shutil
import pandas as pd

# ============================================================
# 1. CONFIGURATION
# ============================================================

ROOT = Path("research/metrics")

FILES = {
    "cdc": ROOT / "cdc_consolidated_inventory_v2.csv",
    "master": ROOT / "cross_source_master_inventory.csv",
    "split": ROOT / "patient_level_split_register_v2.csv",
    "final": ROOT / "final_record_adjudication_register.csv",
}

CANDIDATE_FILE = ROOT / "new_cdc_candidate_leads.csv"
RELATION_FILE = ROOT / "new_cdc_candidate_relationship_adjudication.csv"
INTEGRITY_FILE = ROOT / "new_cdc_candidate_image_integrity_audit.csv"
DOWNLOAD_FILE = ROOT / "new_cdc_candidate_download_manifest.csv"

EXPECTED_NEW = 11

EXPECTED_COUNTS = {
    "cdc": 54,
    "master": 59,
    "split": 59,
    "final": 59,
}

POSSIBLE_LINK_GROUP = "POSSIBLE_LINK_PHIL_2435_2436"


# ============================================================
# 2. GENERAL HELPERS
# ============================================================

def require_columns(df, columns, name):
    missing = [c for c in columns if c not in df.columns]

    if missing:
        raise ValueError(
            f"{name}: missing columns: {missing}"
        )


def add_row(existing_df, values):
    """
    Create a row using only columns present in the
    destination register.
    """

    return {
        column: str(values.get(column, ""))
        for column in existing_df.columns
    }


def validate_cdc_ids(df, name):
    require_columns(df, ["phil_id"], name)

    ids = df["phil_id"].astype(str).str.strip()

    if ids.eq("").any():
        raise ValueError(
            f"{name}: blank PHIL identifiers detected."
        )

    if ids.duplicated().any():
        duplicates = ids[ids.duplicated(keep=False)].tolist()

        raise ValueError(
            f"{name}: duplicate PHIL IDs: {duplicates}"
        )


def source_key_series(df, name):
    require_columns(
        df,
        ["source_family", "source_record_id"],
        name
    )

    family = df["source_family"].astype(str).str.strip()
    record = df["source_record_id"].astype(str).str.strip()

    if family.eq("").any() or record.eq("").any():
        raise ValueError(
            f"{name}: missing source-family or source-record ID."
        )

    return family + "|" + record


def validate_source_keys(df, name):
    keys = source_key_series(df, name)

    if keys.duplicated().any():
        duplicates = keys[
            keys.duplicated(keep=False)
        ].tolist()

        raise ValueError(
            f"{name}: duplicate source keys: {duplicates}"
        )


def get_patient_confidence(status):
    mapping = {
        "UNCONFIRMED":
            "SINGLE_CASE_RECORDED_INDEPENDENCE_UNPROVEN",

        "UNKNOWN":
            "UNKNOWN_PATIENT_IDENTITY",

        "POSSIBLE_LINK":
            "POSSIBLE_LINK_CONSERVATIVE_GROUP",

        "ONE_PATIENT_MULTIPLE_VIEWS":
            "CONFIRMED_SAME_PATIENT_RELATIONSHIP",
    }

    return mapping.get(
        status,
        "UNKNOWN_PATIENT_IDENTITY"
    )


def get_split_eligibility(status):
    mapping = {
        "UNCONFIRMED":
            "HOLD_INDEPENDENCE_UNPROVEN",

        "UNKNOWN":
            "HOLD_PATIENT_IDENTITY_UNKNOWN",

        "POSSIBLE_LINK":
            "HOLD_POSSIBLE_PATIENT_LINK",

        "ONE_PATIENT_MULTIPLE_VIEWS":
            "HOLD_MULTIPLE_VIEWS_ONE_PATIENT",
    }

    return mapping.get(
        status,
        "HOLD_REVIEW_REQUIRED"
    )


def get_patient_reason(status, reason):
    if status == "ONE_PATIENT_MULTIPLE_VIEWS":
        return (
            "Multiple views of one patient. "
            "These images must not be counted as independent patients. "
            + reason
        )

    return (
        "Patient independence is not established. "
        + reason
    )


def get_modality_group(modality):
    value = str(modality).lower()

    if "clinical" in value:
        return "CLINICAL_PHOTOGRAPH"

    if "histopathology" in value:
        return "HISTOPATHOLOGY"

    if "bone section" in value:
        return "BONE_HISTOPATHOLOGY"

    if "x-ray" in value or "xray" in value:
        return "RADIOGRAPH"

    if "radiograph" in value:
        return "RADIOGRAPH"

    if "microscopy" in value or "microscope" in value:
        return "MICROSCOPY"

    return "MODALITY_REVIEW_REQUIRED"


# ============================================================
# 3. CHECK FILE AVAILABILITY
# ============================================================

required_files = [
    *FILES.values(),
    CANDIDATE_FILE,
    RELATION_FILE,
    INTEGRITY_FILE,
    DOWNLOAD_FILE,
]

for file_path in required_files:
    if not file_path.exists():
        raise FileNotFoundError(
            f"Required file not found: {file_path}"
        )


# ============================================================
# 4. LOAD INPUT REGISTERS
# ============================================================

print("\n========== LOADING INPUT REGISTERS ==========")

candidates = pd.read_csv(
    CANDIDATE_FILE,
    dtype=str
).fillna("")

relations = pd.read_csv(
    RELATION_FILE,
    dtype=str
).fillna("")

integrity = pd.read_csv(
    INTEGRITY_FILE,
    dtype=str
).fillna("")

downloads = pd.read_csv(
    DOWNLOAD_FILE,
    dtype=str
).fillna("")

require_columns(
    candidates,
    [
        "phil_id",
        "target_class",
        "modality",
        "source_evidence",
        "source_url",
    ],
    "Candidates"
)

require_columns(
    relations,
    [
        "phil_id",
        "relationship_status",
        "patient_group_decision",
        "decision_reason",
        "training_approved",
    ],
    "Relationships"
)

require_columns(
    integrity,
    [
        "phil_id",
        "status",
        "local_path",
        "sha256",
        "width",
        "height",
        "file_size_bytes",
    ],
    "Integrity"
)

require_columns(
    downloads,
    ["phil_id"],
    "Downloads"
)

if len(candidates) != EXPECTED_NEW:
    raise ValueError(
        f"Expected 11 candidates, found {len(candidates)}."
    )

candidate_ids = set(
    candidates["phil_id"].astype(str).str.strip()
)

if len(candidate_ids) != EXPECTED_NEW:
    raise ValueError("Duplicate candidate IDs.")

if candidate_ids != set(
    relations["phil_id"].astype(str).str.strip()
):
    raise ValueError(
        "Candidate and relationship IDs do not match."
    )

if candidate_ids != set(
    integrity["phil_id"].astype(str).str.strip()
):
    raise ValueError(
        "Candidate and integrity IDs do not match."
    )

if not integrity["status"].str.upper().eq("VALID_IMAGE").all():
    raise ValueError(
        "At least one candidate image is not marked VALID_IMAGE."
    )

if relations["training_approved"].str.lower().eq("yes").any():
    raise ValueError(
        "A candidate unexpectedly has training approval."
    )

print("Candidate records:", len(candidates))
print("Relationship records:", len(relations))
print("Verified image records:", len(integrity))


# ============================================================
# 5. LOAD EXISTING FOUR REGISTERS
# ============================================================

registers = {}

for name, file_path in FILES.items():

    registers[name] = pd.read_csv(
        file_path,
        dtype=str
    ).fillna("")

    print(
        f"Loaded {name}: {len(registers[name])} records"
    )


# ============================================================
# 6. VALIDATE EACH REGISTER USING ITS REAL SCHEMA
# ============================================================

print("\n========== VALIDATING EXISTING REGISTERS ==========")

# CDC inventory uses phil_id.
validate_cdc_ids(registers["cdc"], "CDC inventory")

# The other three use composite source identifiers.
for name in ("master", "split", "final"):
    validate_source_keys(registers[name], name)

# Validate original row counts to prevent accidental reruns.
original_counts = {
    "cdc": 43,
    "master": 48,
    "split": 48,
    "final": 48,
}

for name, expected in original_counts.items():

    actual = len(registers[name])

    if actual != expected:
        raise ValueError(
            f"{name}: expected original count {expected}, "
            f"found {actual}. Stop to avoid duplicate integration."
        )

# Ensure no candidate already exists.
existing_cdc_ids = set(
    registers["cdc"]["phil_id"].astype(str).str.strip()
)

overlap = existing_cdc_ids.intersection(candidate_ids)

if overlap:
    raise ValueError(
        f"Candidates already exist in CDC inventory: {sorted(overlap)}"
    )

for name in ("master", "split", "final"):

    existing_keys = set(
        source_key_series(registers[name], name)
    )

    candidate_keys = {
        "CDC PHIL|" + phil
        for phil in candidate_ids
    }

    overlap = existing_keys.intersection(candidate_keys)

    if overlap:
        raise ValueError(
            f"{name}: candidate records already exist: {sorted(overlap)}"
        )

print("Existing register validation: PASS")


# ============================================================
# 7. PREPARE LOOKUP TABLES
# ============================================================

relation_lookup = (
    relations.set_index("phil_id").to_dict("index")
)

integrity_lookup = (
    integrity.set_index("phil_id").to_dict("index")
)

download_lookup = (
    downloads.set_index("phil_id").to_dict("index")
)

new_rows = {
    "cdc": [],
    "master": [],
    "split": [],
    "final": [],
}


# ============================================================
# 8. BUILD THE 11 NEW RECORDS
# ============================================================

print("\n========== BUILDING CANDIDATE RECORDS ==========")

for _, candidate in candidates.iterrows():

    phil = candidate["phil_id"].strip()
    target = candidate["target_class"].strip()
    modality = candidate["modality"].strip()
    evidence = candidate["source_evidence"].strip()
    source_url = candidate["source_url"].strip()

    rel = relation_lookup[phil]
    img = integrity_lookup[phil]
    download = download_lookup.get(phil, {})

    relationship_status = rel[
        "relationship_status"
    ].strip()

    patient_group = rel[
        "patient_group_decision"
    ].strip()

    relationship_reason = rel[
        "decision_reason"
    ].strip()

    local_path = img["local_path"].strip()
    sha256 = img["sha256"].strip()

    if not local_path:
        raise ValueError(
            f"PHIL {phil}: missing local image path."
        )

    if not Path(local_path).is_file():
        raise FileNotFoundError(
            f"PHIL {phil}: image file not found: {local_path}"
        )

    if not sha256:
        raise ValueError(
            f"PHIL {phil}: missing SHA-256."
        )

    if not relationship_status:
        raise ValueError(
            f"PHIL {phil}: missing patient relationship status."
        )

    if not patient_group:
        raise ValueError(
            f"PHIL {phil}: missing patient group decision."
        )

    patient_reason = get_patient_reason(
        relationship_status,
        relationship_reason
    )

    confidence = get_patient_confidence(
        relationship_status
    )

    split_eligibility = get_split_eligibility(
        relationship_status
    )

    modality_group = get_modality_group(modality)

    # Conservative grouping of PHIL 2435 and 2436.
    split_group = patient_group

    if phil == "2436":
        split_group = POSSIBLE_LINK_GROUP

    # No licence clearance is claimed here.
    rights_status = (
        "CDC PHIL public-domain notice recorded; "
        "individual attribution and reuse signoff pending."
    )

    attribution = (
        "Credit CDC Public Health Image Library (PHIL). "
        "Check the individual PHIL page for photographer credit "
        "and include the source link."
    )

    download_status = (
        download.get("download_status", "").strip().upper()
    )

    if download_status == "SUCCESS":
        image_status = "Downloaded and integrity verified"
    else:
        image_status = "Existing local file; integrity verified"

    # --------------------------------------------------------
    # A. CDC INVENTORY ROW
    # --------------------------------------------------------

    cdc_values = {
        "phil_id": phil,

        "collection": "New CDC candidate collection",
        "source_label": target,
        "label_type": "Provisional CDC source-associated label",
        "modality_candidate": modality,
        "patient_group": patient_group,
        "source_description": evidence,
        "copyright_status": rights_status,
        "attribution": attribution,

        "training_decision": "HOLD",
        "training_approved": "No",
        "manual_review_required": "Yes",
        "patient_review": relationship_status,
        "patient_relationship_evidence": patient_reason,
        "training_approval": "No",

        "modality_collection": "New CDC candidate collection",
        "modality_source_label": target,
        "modality_label_type": "Provisional source-associated label",
        "modality_modality_candidate": modality,
        "modality_patient_group": patient_group,
        "modality_source_description": evidence,
        "modality_copyright_status": rights_status,
        "modality_attribution": attribution,
        "modality_training_decision": "HOLD",
        "modality_training_approved": "No",
        "modality_manual_review_required": "Yes",

        "clinical_source_label": target,
        "clinical_proposed_target_class": target,
        "clinical_evidence_category": (
            "CDC caption/source association; clinical review pending"
        ),
        "clinical_modality": modality,
        "clinical_review_decision": "HOLD",
        "clinical_clinical_review_reason": evidence,
        "clinical_cdc_caption_excerpt": evidence,
        "clinical_patient_group": patient_group,
        "clinical_source_url": source_url,
        "clinical_training_approved": "No",

        # Expansion page fields are left blank because this
        # integration does not independently fetch page HTML.
        "expansion_http_status": "",
        "expansion_page_title": "",
        "expansion_caption": "",
        "expansion_page_text": "",
        "expansion_source_url": source_url,
        "expansion_training_approved": "No",

        "adjudication_source_url": source_url,
        "adjudication_http_status": "",
        "adjudication_proposed_target": target,
        "adjudication_modality": modality,
        "adjudication_evidence_category": (
            "CDC source association; clinical review pending"
        ),
        "adjudication_review_decision": "HOLD",
        "adjudication_decision_reason": relationship_reason,
        "adjudication_patient_identity": patient_group,
        "adjudication_licence_review": "PENDING_INDIVIDUAL_SIGNOFF",
        "adjudication_duplicate_review": (
            "Exact and perceptual duplicate audits completed; "
            "no matches detected in those audits."
        ),
        "adjudication_training_approved": "No",

        "record_status": (
            "IMAGE_VERIFIED_RESEARCH_REVIEW_PENDING"
        ),
        "image_download_status": image_status,
        "training_approval_final": "No",
        "patient_independence": "NOT_ESTABLISHED",
    }

    new_rows["cdc"].append(
        add_row(registers["cdc"], cdc_values)
    )

    # --------------------------------------------------------
    # B. CROSS-SOURCE MASTER ROW
    # --------------------------------------------------------

    master_values = {
        **cdc_values,

        "source_family": "CDC PHIL",
        "source_record_id": phil,
        "source_modality": modality,
        "source_patient_group": patient_group,
        "source_id": "PHIL_" + phil,

        "pmcid": "",
        "figure": "",
        "filename": Path(local_path).name,

        "target_class": target,
        "clinical_context": evidence,
        "modality": modality,
        "temporal_status": "NOT_ESTABLISHED",
        "label_evidence": "CDC PHIL caption/source description",

        "licence": rights_status,
        "commercial_use": "NOT_ASSESSED",
        "adaptation": "NOT_ASSESSED",
        "figure_credit_review": "PENDING",
        "review_decision": "HOLD",

        "patient_level_split_required": "Yes",
        "independent_patient_count": "NOT_ESTABLISHED",

        "manifest_filename": Path(local_path).name,
        "filename_manifest": Path(local_path).name,
        "licence_manifest": rights_status,
        "patient_group_manifest": patient_group,
        "clinical_context_manifest": evidence,

        # HTTP status deliberately blank; this script does not
        # perform a source-page HTTP request.
        "http_status": "",
        "content_type": "image/jpeg",

        "image_width": img["width"],
        "image_height": img["height"],
        "file_size_bytes": img["file_size_bytes"],
        "sha256": sha256,

        "download_status": "IMAGE_FILE_VERIFIED",
        "training_approval_manifest": "No",

        "local_path": local_path,
        "image_path": local_path,
    }

    new_rows["master"].append(
        add_row(registers["master"], master_values)
    )

    # --------------------------------------------------------
    # C. PATIENT-LEVEL SPLIT ROW
    # --------------------------------------------------------

    split_values = {
        "source_family": "CDC PHIL",
        "source_record_id": phil,
        "phil_id_x": phil,

        "pmcid": "",
        "figure": "",

        "source_patient_group": patient_group,
        "patient_group_confidence": confidence,
        "patient_relationship_reason": patient_reason,

        "single_patient_classifier_eligibility": (
            "HOLD: patient independence and clinical suitability "
            "require further review."
        ),

        "image_download_status_patient": image_status,
        "training_approved": "No",

        "eligibility_status": "HOLD",
        "eligibility_reason": (
            "Image integrity verified. Clinical evidence, "
            "patient independence and rights remain under review."
        ),

        "image_download_status_eligibility": image_status,
        "download_status": "IMAGE_FILE_VERIFIED",

        "local_path": local_path,
        "image_path": local_path,

        "licence": rights_status,
        "copyright_status": rights_status,
        "training_approval_final": "No",

        "assigned_modality_group": modality_group,
        "modality_decision": "MODALITY_REVIEW_PENDING",

        "effective_download_status": "VERIFIED_LOCAL_FILE",

        "split_eligibility": split_eligibility,
        "split_group_id": split_group,
        "split_reason": patient_reason,

        "dataset_partition": "NOT_ASSIGNED",
        "final_training_decision": "NOT_APPROVED",

        "phil_id_y": phil,
        "canonical_path": local_path,
        "sha256": sha256,
        "duplicate_copy_count": "1",
        "path_status": "UNIQUE_FILE",
        "verified_local_image_path": local_path,
        "physical_file_verified": "Yes",
    }

    new_rows["split"].append(
        add_row(registers["split"], split_values)
    )

    # --------------------------------------------------------
    # D. FINAL ADJUDICATION ROW
    # --------------------------------------------------------

    final_values = {
        **split_values,

        "clinical_proposed_target_class": target,
        "clinical_evidence_category": (
            "CDC caption/source association; clinical review pending"
        ),
        "clinical_review_decision": "HOLD",
        "clinical_clinical_review_reason": evidence,
        "clinical_cdc_caption_excerpt": evidence,

        "adjudication_proposed_target": target,
        "adjudication_evidence_category": (
            "CDC source association; review pending"
        ),
        "adjudication_review_decision": "HOLD",
        "adjudication_decision_reason": relationship_reason,

        "target_class": target,
        "clinical_context": evidence,
        "label_evidence": "CDC PHIL caption/source description",

        "licence_x": rights_status,
        "licence_y": rights_status,

        "commercial_use": "NOT_ASSESSED",
        "adaptation": "NOT_ASSESSED",
        "figure_credit_review": "PENDING",

        "review_decision": "HOLD",
        "patient_level_split_required": "Yes",
        "independent_patient_count": "NOT_ESTABLISHED",

        "assigned_modality_group_modality": modality_group,
        "modality_decision_modality": "MODALITY_REVIEW_PENDING",

        "patient_group_confidence_patient": confidence,
        "patient_relationship_reason_patient": patient_reason,

        "single_patient_classifier_eligibility_patient": (
            "HOLD: patient independence and clinical suitability "
            "require further review."
        ),

        "final_image_status": "IMAGE_VERIFIED",

        "outstanding_review_items": (
            "PATIENT_INDEPENDENCE;"
            "CLINICAL_LABEL_REVIEW;"
            "MODALITY_REVIEW;"
            "INDIVIDUAL_RIGHTS_SIGNOFF;"
            "TRAINING_APPROVAL"
        ),
    }

    new_rows["final"].append(
        add_row(registers["final"], final_values)
    )

    print(
        f"Prepared PHIL {phil} | {target} | {modality}"
    )


# ============================================================
# 9. APPEND NEW ROWS IN MEMORY
# ============================================================

print("\n========== APPENDING RECORDS ==========")

for name in registers:

    additions = pd.DataFrame(
        new_rows[name],
        columns=registers[name].columns
    )

    registers[name] = pd.concat(
        [registers[name], additions],
        ignore_index=True
    )

    print(
        f"{name}: {len(registers[name])} rows"
    )


# ============================================================
# 10. CONSERVATIVE 2435 / 2436 GROUPING
# ============================================================

print("\n========== PATIENT LINK GROUPING ==========")

for name in ("split", "final"):

    df = registers[name]

    mask_2435 = (
        (df["source_family"].str.strip() == "CDC PHIL")
        & (df["phil_id_y"].str.strip() == "2435")
    )

    mask_2436 = (
        (df["source_family"].str.strip() == "CDC PHIL")
        & (df["phil_id_y"].str.strip() == "2436")
    )

    if mask_2435.sum() != 1:
        raise ValueError(
            f"{name}: expected exactly one PHIL 2435."
        )

    if mask_2436.sum() != 1:
        raise ValueError(
            f"{name}: expected exactly one PHIL 2436."
        )

    for mask in (mask_2435, mask_2436):

        df.loc[mask, "split_group_id"] = POSSIBLE_LINK_GROUP
        df.loc[mask, "split_eligibility"] = (
            "HOLD_POSSIBLE_PATIENT_LINK"
        )

        df.loc[mask, "split_reason"] = (
            "Possible relationship between PHIL 2435 and PHIL 2436. "
            "Keep in the same split group until patient identity "
            "is resolved."
        )

    registers[name] = df

print("PHIL 2435 and 2436 grouped conservatively.")


# ============================================================
# 11. VALIDATE ALL FOUR REGISTERS
# ============================================================

print("\n========== FINAL VALIDATION ==========")

for name, df in registers.items():

    expected = EXPECTED_COUNTS[name]

    if len(df) != expected:
        raise ValueError(
            f"{name}: expected {expected} records, "
            f"found {len(df)}."
        )

    if name == "cdc":
        validate_cdc_ids(df, name)

        new_records = df[
            df["phil_id"].astype(str).str.strip().isin(candidate_ids)
        ]

    else:
        validate_source_keys(df, name)

        keys = source_key_series(df, name)

        candidate_keys = {
            "CDC PHIL|" + phil
            for phil in candidate_ids
        }

        new_records = df[keys.isin(candidate_keys)]

    if len(new_records) != EXPECTED_NEW:
        raise ValueError(
            f"{name}: expected 11 new rows, "
            f"found {len(new_records)}."
        )

    if not new_records["training_approved"].eq("No").all():
        raise ValueError(
            f"{name}: training approval safeguard failed."
        )

    print(
        f"{name.upper()}: PASS | "
        f"Total={len(df)} | New={len(new_records)}"
    )


# ============================================================
# 12. CHECK PHIL 2435 / 2436 GROUPING
# ============================================================

for name in ("split", "final"):

    df = registers[name]

    for phil in ("2435", "2436"):

        mask = (
            (df["source_family"].str.strip() == "CDC PHIL")
            & (df["phil_id_y"].str.strip() == phil)
        )

        if mask.sum() != 1:
            raise ValueError(
                f"{name}: PHIL {phil} missing or duplicated."
            )

        actual_group = df.loc[
            mask, "split_group_id"
        ].iloc[0]

        if actual_group != POSSIBLE_LINK_GROUP:
            raise ValueError(
                f"{name}: incorrect split group for PHIL {phil}."
            )

print("Patient grouping validation: PASS")
print("Training approval validation: PASS")


# ============================================================
# 13. CREATE BACKUP AND STAGING DIRECTORIES
# ============================================================

timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

backup_dir = (
    ROOT / "integration_backups" / timestamp
)

staging_dir = (
    ROOT / "integration_staging" / timestamp
)

backup_dir.mkdir(
    parents=True,
    exist_ok=True
)

staging_dir.mkdir(
    parents=True,
    exist_ok=True
)

# Backup all four originals before any replacement.
for name, original_path in FILES.items():

    shutil.copy2(
        original_path,
        backup_dir / original_path.name
    )

print("\nBackup created:", backup_dir)


# ============================================================
# 14. WRITE AND VALIDATE STAGING FILES
# ============================================================

staged_files = {}

for name, df in registers.items():

    staged_path = staging_dir / FILES[name].name

    df.to_csv(
        staged_path,
        index=False,
        encoding="utf-8-sig"
    )

    check = pd.read_csv(
        staged_path,
        dtype=str
    ).fillna("")

    if len(check) != EXPECTED_COUNTS[name]:
        raise ValueError(
            f"Staging validation failed for {name}."
        )

    if name == "cdc":
        validate_cdc_ids(check, name)
    else:
        validate_source_keys(check, name)

    staged_files[name] = staged_path

print("Staging validation: PASS")


# ============================================================
# 15. REPLACE ORIGINAL FILES
# ============================================================

try:

    for name, original_path in FILES.items():

        shutil.copy2(
            staged_files[name],
            original_path
        )

except Exception:

    print("\nERROR DURING REPLACEMENT.")
    print("Restoring all original backup files.")

    for name, original_path in FILES.items():

        backup_path = backup_dir / original_path.name

        if backup_path.exists():
            shutil.copy2(
                backup_path,
                original_path
            )

    raise


# ============================================================
# 16. FINAL REPORT
# ============================================================

print("\n")
print("=" * 65)
print("CDC CANDIDATE INTEGRATION COMPLETE")
print("=" * 65)

for name, df in registers.items():
    print(f"{name.upper():10s}: {len(df)} records")

print("\nNew CDC candidate records:", EXPECTED_NEW)
print("Training approvals granted: 0")
print("All 11 candidate images remain under review.")
print("PHIL 2435/2436 conservative grouping: APPLIED")
print("All four register validations: PASSED")

print("\nBackup directory:")
print(backup_dir)

print("\nStaging directory:")
print(staging_dir)

print("\nNo model training has been performed.")
