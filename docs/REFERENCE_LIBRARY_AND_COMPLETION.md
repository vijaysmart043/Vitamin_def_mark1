# VitaScan AI Reference Library and Research Workflow

## Purpose and current state

VitaScan AI is an academic research and educational prototype. Its image
analysis is experimental and is not a medical diagnosis. Visual similarity
does not establish vitamin deficiency. Clinical confirmation requires
appropriate professional evaluation and investigations.

The reference library is a separate, visual-only data path. It does not have a
training target or training approval field. New assets enter as
`PENDING_REFERENCE_REVIEW`; only an administrator's explicit, evidence-backed
review can make an asset eligible for visual search.

## Architecture and workflow

```text
Kaggle ZIP / extracted directory
        |
        +--> reference_library_dry_run.py
        |       content validation, SHA-256, duplicate/conflict audit
        |       timestamped CSV + JSON; no database writes
        |
        +--> explicit reference manifest
                import_reference_assets.py (dry-run unless --execute)
                safe copy to private instance/reference_assets storage
                DatasetReferenceAsset (pending review only)
                        |
                 admin review + per-domain evidence review history
                        |
                 REFERENCE_ELIGIBLE only
                        |
       owned upload --> image-analysis body-area search
                         exact SHA-256 and perceptual comparison
                         private, owner-checked reference image route
```

The Flask application registers the existing upload, image-analysis, and
dataset blueprints plus the admin-only reference-library blueprint. The
`DatasetReferenceAsset`, `DatasetReferenceReview`, and
`DatasetReferenceEvidenceReview` tables are separate from `DatasetRecord`,
`UploadRecord`, model readiness, and prediction history.
Image-analysis model and Grad-CAM gates remain fail-closed.

## Dataset audit method and limits

`reference_library_dry_run.py` scans the configured Kaggle ZIP and extracted
directory separately. It does not extract the archive. Archive traversal,
absolute paths, symlink entries, and filesystem symlinks are not followed.
Only image-candidate filename extensions are inventoried; a candidate whose
bytes are not an image is reported as `NON_IMAGE`. Arbitrary non-image
metadata files outside those candidate extensions are not treated as image
records.

Pillow's decoded content format is authoritative; the extension is recorded
separately. JPEG, PNG, and WEBP are supported reference formats. The report
distinguishes:

- `VALID`: integrity-checked JPEG, PNG, or WEBP.
- `UNSUPPORTED_FORMAT`: an integrity-checked image with another detected
  Pillow format.
- `NON_IMAGE`: Pillow cannot identify image content.
- `CORRUPT_IMAGE` and `TRUNCATED_IMAGE`: recognizable image content fails
  integrity or complete decoding checks.
- `OVERSIZE`, `PIXEL_LIMIT_EXCEEDED`, unsafe paths, and read errors: separate
  fail-closed outcomes.

SHA-256 is calculated for readable candidate files up to the 100 MB audit
limit. Duplicate and cross-folder statistics use hashes of identifiable,
integrity-checked images (including valid but unsupported formats), not
corrupt or non-image bytes. A duplicate group has at least two occurrences.
`duplicate_occurrences` counts all files in such groups;
`extra_duplicate_copies` is the sum of each group size minus one. Singleton
hashes are reported separately. ZIP and extracted-tree records remain
separate source occurrences, and duplicate source paths identify both copies.
Cross-folder conflicts mean the same image hash occurs under different
unverified source-folder labels; this is not evidence that the images share a
diagnosis.

Reference validation limits are 10 MiB and 20 million pixels. Audit reads are
bounded to 100 MiB per file. Timestamped CSV and JSON reports are written to a
new report directory; existing audits are never overwritten.

The latest completed audit at
[`reference_library_completion_20261205_201517`](../research/metrics/reference_library_completion_20261205_201517/)
found 51,264 image occurrences (25,632 from the ZIP and 25,632 from the
extracted tree), 13,078 unique SHA-256 values, 13,078 duplicate groups,
38,186 extra copies, and 3,940 cross-folder label-conflict groups. All
51,264 candidates were integrity-checked as valid supported images; the
classification counts for unsupported, corrupt, truncated, non-image,
oversize, and pixel-limit files were zero. There were no singleton hashes in
this dataset scan. Pillow detected 50,036 JPEG, 942 PNG, and 286 WEBP images;
the WEBP data is recognized by content even where a filename extension
differs. The exact reports are the
[CSV audit](../research/metrics/reference_library_completion_20261205_201517/reference_image_import_audit.csv)
and [JSON audit](../research/metrics/reference_library_completion_20261205_201517/reference_image_import_audit.json).

## Controlled reference import

The importer accepts only an explicit JSON manifest with an `assets` array.
Each selected entry must provide:

- `source_type` (`KAGGLE_ZIP` or `KAGGLE_EXTRACTED`) and a safe relative
  `source_path`.
- Matching `original_source_path`, source name, HTTP(S) source URL, and source
  identifier.
- `source_label_unverified` as provenance only; it is never mapped to a
  body area or a deficiency label.
- An explicitly selected body area (`skin`, `eyes`, `tongue`, `lips`, or
  `nails`), SHA-256, licence, and rights-evidence reference.
- A non-empty provenance JSON object identifying the source record.

The service validates source containment, image integrity, actual Pillow
format, size, pixel count, and the manifest hash. Duplicate hashes in the
manifest or database block import. The stored filename is content-addressed
and the copy remains under private `instance/reference_assets` storage. It is
not served as a static file.

Default CLI mode is dry-run: it reads and validates the manifest and image
sources but creates no database rows or stored copies. The default CLI does
not initialize the database, so its database duplicate check is reported as
not performed; execution checks the database and requires the unique SHA-256
constraint. `--execute` is an explicit opt-in and creates only
`PENDING_REFERENCE_REVIEW` records. It never approves rights or references.
No actual Kaggle records were imported during this implementation because a
reviewed manifest with explicit body-area assignments and verified
source/licence evidence was not available.

Example manifest shape (replace every placeholder with reviewed, factual
evidence; placeholders are intentionally not importable):

```json
{
  "assets": [
    {
      "source_type": "KAGGLE_EXTRACTED",
      "source_path": "REPLACE_WITH_EXACT_RELATIVE_PATH",
      "original_source_path": "REPLACE_WITH_EXACT_RELATIVE_PATH",
      "source_name": "REPLACE_WITH_VERIFIED_SOURCE_NAME",
      "source_url": "https://REPLACE_WITH_VERIFIED_SOURCE_URL",
      "source_identifier": "REPLACE_WITH_SOURCE_IDENTIFIER",
      "source_label_unverified": "REPLACE_WITH_UNVERIFIED_FOLDER_LABEL",
      "body_area": "REPLACE_WITH_HUMAN_REVIEWED_AREA",
      "sha256": "REPLACE_WITH_64_HEX_SHA256",
      "licence": "REPLACE_WITH_VERIFIED_LICENCE",
      "rights_evidence_reference": "REPLACE_WITH_REVIEWABLE_EVIDENCE_REFERENCE",
      "provenance": {}
    }
  ]
}
```

The importer verifies that an area is explicitly present and supported; it
does not infer area or diagnosis from paths or filenames. Text in a manifest
is not itself proof of licensing. A human reviewer must inspect the cited
rights evidence and must have authority to approve it.

## Admin review and eligibility

Authenticated administrators can open `/admin/reference-assets`. The review
form supports pending, eligible, rejected, and excluded states and records
reviewer, time, reason, body area, licence, and rights-evidence reference in
`DatasetReferenceReview`. CSRF protection is enabled.

To select `REFERENCE_ELIGIBLE`, an administrator must enter a supported body
area, licence, and rights-evidence reference, explicitly confirm
reference-only use, provide a review reason, and separately mark licence,
rights, provenance, and body-area evidence as verified. Each domain decision
is recorded with the admin identity, timestamp, decision rationale, and a
hash-bound snapshot of the reviewed fields in the append-only
`DatasetReferenceEvidenceReview` table. Eligibility and search both compare
the latest verified snapshots to the current metadata and the SHA-256 hashes
of each domain's attached evidence document. Changing metadata or replacing
or deleting a document invalidates the prior verification until that domain
is reviewed again.
Placeholder, fixture, incomplete, or explicitly unverified evidence cannot
pass the gate. Before saving, the application also revalidates the private
file's format and SHA-256.

Admins can attach one active supporting file per evidence domain. Attachments
are limited to PDF, JPEG, or PNG, are validated against their detected content,
and are capped at 5 MiB. Server-generated random filenames are stored under
private `instance/reference_evidence` storage, outside `static`; original
filename, uploader, timestamp, domain, detected content type, size, and
SHA-256 are retained in `DatasetReferenceEvidenceDocument`. The admin-only
preview/download endpoint rechecks file integrity and uses no-store,
`nosniff`, and sandbox response headers. Attaching a file does not verify it:
an administrator must separately record a rationale-backed decision for each
domain. Replacing or deleting an attachment demotes an eligible asset to
pending and requires a fresh review.

These application checks establish that an authorized admin explicitly
recorded a review; they cannot independently prove that an external licence,
rights document, source assertion, or visual body-area assessment is true.
Real records remain blocked until a qualified reviewer verifies the actual
evidence and any required supervisor, institutional, ethics, privacy, and
licensing approvals are obtained. The model requires source attribution,
original source path, provenance, image format, licence, rights evidence,
body area, current per-domain reviews, reviewer identity, and timestamps.
Only an admin reviewer can satisfy model-level eligibility validation.

Eligibility permits visual search only. The rejected and excluded states are
never searchable. Pending records and duplicate-hash conflicts are never
imported or searchable.
Review never sets or changes `DatasetRecord.training_approved` and the
reference asset model has no `training_approved` or `target_class` column.

## Reference search and UI

The authenticated image-analysis page is
`/image-analysis/<upload_id>`. It searches only the logged-in user's upload
and supports Skin, Eyes, Tongue, Lips, and Nails. Existing, independently
reviewed dataset records retain their existing filters. Reference-library
assets are queried separately and must be `REFERENCE_ELIGIBLE`, match the
explicit selected body area, resolve inside private storage, and pass current
SHA-256 and detected-format checks.

Exact matches use SHA-256. Visual similarity uses normalized grayscale
difference hashing with the configured threshold (default 0.875). Similarity
is a visual comparison score, not a medical probability, diagnosis, or
evidence of a shared deficiency. Results display the source identifier, source
name/URL, licence, review status, detected image format, original filename
extension, and any source-folder label explicitly marked unverified.
Reference assets are identified as reference-only and not enabled for
training. Private image-serving routes recheck ownership, eligibility,
containment, integrity, and match membership.

Reference comparison supports JPEG, PNG, and WEBP. The existing upload and
model preprocessing path remains JPEG/PNG-only; reference WEBP support does
not widen model inference input support.

## Security and research governance

- Upload ownership remains enforced by `login_required` and per-user upload
  queries. Admin pages and review routes require `admin_required`.
- Flask-WTF CSRF protection remains active for POST operations.
- Reference files are content-validated, bounded to 10 MiB/20 MP, hashed, and
  stored outside public static directories. Traversal and symlink paths are
  rejected.
- Evidence attachments are separately validated, bounded to 5 MiB, hashed,
  stored with randomized names outside public static directories, and served
  only through admin-authorized integrity-checked routes.
- Reference results exclude pending, rejected, excluded, duplicate-conflict,
  unsafe, missing, corrupted, hash-mismatched, and wrong-area records.
- Folder labels are source metadata only; they are never confirmed diagnoses.
- The 14-class configuration, training authorization, model manifests,
  prediction routes, and Grad-CAM readiness gates are not modified by the
  reference workflow.
- Do not use any output for diagnosis or treatment. Some deficiencies require
  laboratory tests, medical history, or other clinical investigations.

## Synthetic experiment results

The verified `SYNTHETIC_TECHNICAL_SMOKE_TEST` report records 280 synthetic
geometric images (196 train, 42 validation, 42 test), two epochs, and no
medical data or clinical validation. Custom CNN, MobileNetV2, and
EfficientNetB0 each recorded approximately 7.14% test accuracy, equivalent
to chance level for 14 classes. These results validate only a synthetic
pipeline smoke test; they do not measure performance on real photographs or
clinical data. No model is approved for real-image inference.

Other historical synthetic experiments shown in the research UI remain
synthetic-only and are not clinical evidence. No external validation,
clinical utility, or real-world diagnostic performance is claimed here.

## Screenshots

The following screenshot shows the empty admin review page served by an
isolated in-memory Flask test app. It contains no real dataset records and
does not imply that any image has licensing or clinical approval.

![Reference Library Review empty state from an isolated test app](./screenshots/reference-library-empty-state.png)

Screenshots are presentation evidence only, not validation evidence.

## Running and verification

From the repository root in PowerShell:

```powershell
$env:SECRET_KEY = "set-a-local-development-secret"
.\venv\Scripts\python.exe .\run.py
```

The application binds to Flask's development-server defaults. Do not expose
the development server to the public internet.

Run the dry-run audit (timestamped reports are created in a new directory):

```powershell
.\venv\Scripts\python.exe .\reference_library_dry_run.py
```

Run an import-manifest dry-run (no database or storage writes):

```powershell
.\venv\Scripts\python.exe .\import_reference_assets.py `
  --manifest .\path\to\human-reviewed-reference-manifest.json
```

Only after institutional/licensing review, explicit body-area assignment,
and operator authorization, a permitted operator may add `--execute`:

```powershell
.\venv\Scripts\python.exe .\import_reference_assets.py `
  --manifest .\path\to\human-reviewed-reference-manifest.json `
  --execute
```

Run the full unittest suite and Python syntax checks:

```powershell
.\venv\Scripts\python.exe -m unittest discover -v
Get-ChildItem -Path . -Filter *.py -Recurse |
  Where-Object { $_.FullName -notmatch '\\venv\\|\\\.git\\' } |
  ForEach-Object { .\venv\Scripts\python.exe -m py_compile $_.FullName }
git diff --check
```

## Remaining limitations and human review

At implementation time, the existing database contained six user uploads and
no `DatasetRecord` rows; it had no reference-asset table or imported reference
records. The real database was inspected read-only and was not migrated by
these tests. On normal application startup, the existing additive
initialization path creates the new tables and adds nullable format/provenance
columns; it preserves existing rows. If legacy reference rows contain
duplicate SHA-256 values, unique-index creation is blocked and importing
remains fail-closed until a human resolves the duplicate records.

Before any real reference import or eligibility decision, a qualified human
must still verify:

1. The source URL, source identifier, exact original path, and attribution.
2. The licence text and the legal right to store, display, and compare each
   image.
3. Explicit body-area metadata from direct review of the image, not its
   filename or folder.
4. Institutional, supervisor, ethics, privacy, and any clinical-evidence
   requirements applicable to the research.
5. That no source label is being represented as a confirmed diagnosis.

There are no imported references at present, and no model inference or
Grad-CAM is available without the existing approved and validated model
contract.
