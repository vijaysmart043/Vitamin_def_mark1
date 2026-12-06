# Reference Library Import — Final Verification

**Verification date:** 2026-12-05  
**Scope:** Read-only inspection and tests. No application code or live database
records were changed by this verification.

## Result

The importer defaults to dry-run and the structural validation checks behave
as expected. **The stronger requirement that unverified evidence cannot
become reference-eligible is not enforced by the current implementation.**
Eligibility relies on administrator review, non-empty free-text licence and
rights fields, a supported body-area string, and reference-only confirmation;
the application does not verify the truth or provenance of those claims.

No reference assets were imported from Kaggle and the CLI was never invoked
with `--execute`.

## Findings

| Check | Result | Evidence |
|---|---|---|
| CLI default | PASS | A temporary synthetic ZIP manifest returned `DRY_RUN`, zero database writes, and zero reference/training approvals. `database_duplicate_check` was `NOT_PERFORMED`. |
| Source immutability | PASS | SHA-256 of the temporary source ZIP matched before and after the CLI dry-run. No reference storage directory was created. |
| Manifest scenarios | PASS, 12 assertions | Valid content was accepted as `READY_TO_IMPORT_PENDING_REVIEW`; eight missing required fields, an unsupported body area, and a mismatched SHA-256 were blocked; a duplicate hash with conflicting labels was blocked as `DUPLICATE_IN_MANIFEST`. |
| Missing licence, rights evidence, or body area | PASS for blocking | Each is a required manifest field; missing values are rejected. The admin eligibility route also rejects blank licence/rights values and requires a supported area. |
| Missing/unverified provenance and unverified evidence | **FAIL — not enforceable** | Manifest `provenance` is optional and defaults to `{}`. The importer adds a machine-generated source/path/manifest wrapper, and eligibility checks only for non-empty parseable provenance JSON. Licence and rights are free text; there is no evidence authenticity check. The admin route has no verified-evidence state or attachment requirement. Its passing test marks an asset eligible using fixture source/evidence strings. A supported body-area value is required, but the code cannot establish that the area was correctly verified from the image. |
| Future explicit import status | PASS in isolation | `test_explicit_import_stores_asset_pending_review` passed using a synthetic ZIP and in-memory SQLite. It created a pending record only in the test database. No real importer execution occurred. |
| Training/model readiness separation | PASS | `DatasetReferenceAsset` has no `training_approved` or `target_class` column. Reference status is not used by prediction or model-readiness code; the focused and full suites passed their relevant safeguards. |

The provenance/evidence gap is a **human-governance blocker** for claiming that
unverified material cannot become eligible. Before real eligibility decisions,
a reviewer must verify actual rights documentation, source attribution, and
the body area. The present code records reviewer identity/time and a reason,
but does not independently validate those documents or assertions.

## Test and verification results

- Focused suite: **24 tests, 24 passed, 0 failed, 0 skipped**.
- Full suite: **150 tests, 147 passed, 0 failed, 3 skipped**.
  - Two skipped because TensorFlow is not installed.
  - One skipped because Windows denied symlink creation (`WinError 1314`).
- Manifest/CLI fixture checks: **12 assertions passed**; CLI default-mode
  checks passed.
- Python compilation: **242 files compiled successfully**.
- `git diff --check`: **PASS**. Git emitted line-ending conversion warnings
  for existing modified files; no whitespace errors were reported.

The importer unit suite includes a test that calls the service with
`execute=True` against synthetic test data and an in-memory database to verify
the pending default. This is not a CLI `--execute` invocation, does not use
the Kaggle dataset, and does not access the live database.

## Live database before and after

The database was queried using SQLite read-only URI mode before and after the
test run and CLI dry-run. Its SHA-256 was identical:

`683135cf8665408785dd63ae5bc39a59ec655474b0bf2c164e6cba0112ebc94f`

| Table | Before | After |
|---|---:|---:|
| `user` | 5 | 5 |
| `upload_record` | 6 | 6 |
| `dataset_record` | 0 | 0 |
| `dataset_reference_asset` | 0 | 0 |
| `dataset_reference_review` | 0 | 0 |
| `prediction` | 0 | 0 |
| `prediction_artifact` | 0 | 0 |

No live database rows or approvals changed. The reference tables existed at
the initial snapshot and remained empty.

## Exact commands used

```powershell
.\venv\Scripts\python.exe -m unittest test_reference_library_import test_reference_library_admin test_dataset_reference_asset test_dataset_image_search -v

.\venv\Scripts\python.exe -m unittest discover -v

$files = @(Get-ChildItem -Path .\app, .\training -Filter *.py -Recurse -File) + @(Get-ChildItem -Path . -Filter *.py -File); $failed = @(); foreach ($file in $files) { .\venv\Scripts\python.exe -m py_compile $file.FullName; if ($LASTEXITCODE -ne 0) { $failed += $file.FullName } }; if ($failed.Count -gt 0) { $failed | ForEach-Object { Write-Error "Syntax check failed: $_" }; exit 1 }; Write-Output ("COMPILED_FILES=" + $files.Count)

git diff --check
```

The CLI default-mode fixture was run without `--execute`:

```powershell
.\venv\Scripts\python.exe .\import_reference_assets.py --manifest "C:\Users\FRIDAY~1.GAN\AppData\Local\Temp\vitascan-ref-verify-20261205-2043\manifest.json" --zip-path "C:\Users\FRIDAY~1.GAN\AppData\Local\Temp\vitascan-ref-verify-20261205-2043\dataset.zip" --extracted-root "C:\Users\FRIDAY~1.GAN\AppData\Local\Temp\vitascan-ref-verify-20261205-2043\extracted"
```

The temporary fixture directory was removed after verification. The live
database snapshots used a Python `sqlite3` connection with
`mode=ro` and compared SHA-256 plus aggregate row counts.

## Remaining blockers

1. Do not treat non-empty licence or rights text as verified evidence.
2. Independently review and document image-specific body-area assignment;
   never derive it from a folder label or filename.
3. Obtain applicable source/licensing, supervisor, institutional, ethics, and
   privacy approvals before importing or approving real images.
4. No Kaggle assets were imported, no approvals were changed, and no model was
   trained or enabled.
