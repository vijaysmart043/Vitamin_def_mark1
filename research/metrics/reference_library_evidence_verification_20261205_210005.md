# Reference Library Evidence Verification

**Verification date:** 2026-12-05  
**Scope:** Evidence-verification gate implementation and isolated testing.

## Result

**PASS, with human-review limits documented.** Non-empty licence, rights,
provenance, or body-area text is no longer sufficient for reference
eligibility. An administrator must record a separate `VERIFIED` decision and
rationale for licence, rights, provenance, and body-area evidence. Each
append-only review entry records the administrator, timestamp, rationale,
and a SHA-256-bound snapshot of the reviewed evidence. Eligibility and search
recheck the latest reviews against current metadata; changed evidence fails
closed until it is reviewed again.

Placeholder, fixture, incomplete, and unverified evidence is rejected.
Imported assets remain `PENDING_REFERENCE_REVIEW`. No Kaggle assets were
imported, no approvals were changed, and the real importer CLI was not run
with `--execute`.

An application review records an authorized human's attestation; software
cannot independently prove that an external licence, rights document,
provenance assertion, or visual body-area assessment is truthful. Actual
evidence and any applicable supervisor, institutional, ethics, privacy, and
licensing requirements still need qualified human review before real assets
are imported or approved.

## Implementation and files touched

- Added per-domain evidence review records with reviewer identity, timestamp,
  rationale, canonical evidence snapshots, and immutable history.
- Gated model-level eligibility and search on current admin-verified evidence
  for all four domains.
- Updated the admin workflow to require explicit per-domain decisions and
  recheck stored-image integrity before eligibility.
- Kept imported assets pending and left training, prediction, model
  readiness, and clinical-use gates separate.
- Updated test fixtures, focused negative/positive tests, and workflow
  documentation.

Files touched for this evidence-review change:

- `app/models.py`
- `app/routes/reference_library.py`
- `app/services/dataset_image_search.py`
- `app/services/reference_library_import.py`
- `app/templates/admin_reference_assets.html`
- `reference_evidence_validation.py`
- `test_dataset_image_search.py`
- `test_dataset_reference_asset.py`
- `test_image_analysis.py`
- `test_reference_library_admin.py`
- `test_reference_library_import.py`
- `docs/REFERENCE_LIBRARY_AND_COMPLETION.md`

## Test and verification results

| Check | Result |
|---|---:|
| Focused reference/import/model/search/analysis suite | **42 passed, 0 failed, 0 skipped** |
| Full unittest suite | **158 total: 155 passed, 0 failed, 3 skipped** |
| Python compilation | **243 files compiled successfully** |
| Pylance syntax checks on changed Python files | **No syntax errors reported** |
| `git diff --check` | **PASS**; only existing LF/CRLF conversion warnings |
| Isolated legacy-schema initialization test | **PASS**; evidence-review table is added and legacy rows/approval values are preserved |

The three full-suite skips were:

- Two TensorFlow-dependent tests: TensorFlow is not installed.
- One Windows symlink test: symlink creation was denied with `WinError 1314`.

The positive admin-review test verified that `DatasetRecord.training_approved`
remained false and the model-readiness status was unchanged before and after
reference eligibility. The application reported inference unavailable
because no trained model manifest is installed. No clinical-use setting,
training approval, or prediction logic was changed.

The full suite also emitted the existing Zinc API test CSV at
`research/metrics/zinc_expansion/zinc_asset_api_test.csv`; its SHA-1 matched
the tracked `HEAD` version, so its contents were unchanged.

## Live database integrity

The live database was inspected using SQLite read-only mode before and after
tests. SHA-256 was identical:

`683135cf8665408785dd63ae5bc39a59ec655474b0bf2c164e6cba0112ebc94f`

| Table | Before | After |
|---|---:|---:|
| `user` | 5 | 5 |
| `upload_record` | 6 | 6 |
| `dataset_record` | 0 | 0 |
| `dataset_reference_asset` | 0 | 0 |
| `dataset_reference_review` | 0 | 0 |
| `dataset_reference_evidence_review` | Table absent | Table absent |
| `prediction` | 0 | 0 |
| `prediction_artifact` | 0 | 0 |

No live database rows, schema, or approvals changed. The new evidence-review
table is created by the application's existing additive `db.create_all()`
initialization path; its behavior was verified against a temporary legacy
SQLite database, not the live database.

## Exact validation commands

```powershell
.\venv\Scripts\python.exe -m unittest test_reference_library_import test_reference_library_admin test_dataset_reference_asset test_dataset_image_search test_image_analysis -v

.\venv\Scripts\python.exe -m unittest discover -v

$files = @(Get-ChildItem -Path .\app, .\training -Filter *.py -Recurse -File) + @(Get-ChildItem -Path . -Filter *.py -File); $failed = @(); foreach ($file in $files) { .\venv\Scripts\python.exe -m py_compile $file.FullName; if ($LASTEXITCODE -ne 0) { $failed += $file.FullName } }; if ($failed.Count -gt 0) { $failed | ForEach-Object { Write-Error "Syntax check failed: $_" }; exit 1 }; Write-Output ("COMPILED_FILES=" + $files.Count)

git diff --check
```

The database snapshots used `sqlite3` with a read-only URI (`mode=ro`), queried
only aggregate row counts, and computed the database file SHA-256.

## Remaining blockers

1. A qualified administrator must inspect actual licence and rights
   documentation, verify provenance, and explicitly assess body area from the
   image. The application records that decision but cannot establish its
   truth.
2. Obtain any required supervisor, institutional, ethics, privacy, and
   licensing approvals before registering or approving real Kaggle assets.
3. Keep all records pending until those reviews occur. No Kaggle assets were
   imported in this verification.
