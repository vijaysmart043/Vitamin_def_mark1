# Research Image Prediction

## Current capability and gate status

The authenticated `/prediction` page accepts an upload record ID and only
allows the logged-in user to select their own stored image. Upload validation
continues to accept genuine JPEG and PNG files up to 10 MB and 20 megapixels.
Before inference, the image is reopened, checked, EXIF-oriented, converted to
RGB, and resized using the shared preprocessing implementation.

The workflow is research-only. The displayed score is a raw model output, not
a calibrated medical probability, diagnostic confidence, or severity score.
Grad-CAM highlights regions that influence a model output; it does not establish
a medical cause or deficiency.

At the time this documentation was added, actual inference is unavailable:

- `models/model_manifest.json` is absent.
- The configured class indices remain provisional and training is blocked
  pending dataset approval.
- TensorFlow is not installed in the current virtual environment and is not
  declared in `requirements.txt`.
- `requirements.txt` does not pin TensorFlow or Keras, so the framework
  implementation/version used for the EfficientNetB0 application is not
  established by this project configuration.
- No model was trained, loaded, or evaluated as part of this implementation.

The application intentionally remains fail-closed. No placeholder output or
metric is used when a model is unavailable.

## Shared preprocessing contract

`app/services/image_preprocessing.py` defines
`rgb-exif-bilinear-f32-0-255-v1`. It:

1. Accepts only actual JPEG or PNG content.
2. Rejects files larger than 10 MB and images larger than 20 megapixels.
3. Applies EXIF orientation, converts to RGB, and resizes with Pillow bilinear
   interpolation.
4. Returns finite `float32` pixels in the raw `[0, 255]` range and
   `(height, width, 3)` layout.

The training input pipeline calls the same preprocessing function. This keeps
resizing, orientation, range, dtype, and channel order aligned. The
architecture wrappers use that raw output as follows:

- MobileNetV2 explicitly calls `preprocess_input` in its model graph. The
  serving path does not apply an additional MobileNet normalization.
- Custom CNN receives the raw pixel values; its builder has no input rescaling
  layer.
- EfficientNetB0 is passed the raw values without external normalization. Its
  actual internal preprocessing layers depend on the TensorFlow/Keras
  implementation. Since neither framework is installed here and neither is
  version-pinned in `requirements.txt`, those layers have not been inspected
  or runtime-verified. Do not treat EfficientNetB0 preprocessing as verified
  until the framework version and constructed model graph are checked.

The TensorFlow-dependent numerical training/inference parity test is skipped
when TensorFlow is unavailable; its skip is not evidence of runtime parity.
A model trained with a different preprocessing contract must not be made ready
with this version.

## Readiness manifest

Inference requires a reviewed manifest at `models/model_manifest.json`.
This is the required manifest contract; it describes fields to be supplied by
a future reviewed artifact and is not an installed or production manifest.

| Field | Required value or validation |
|---|---|
| `status` | `READY_FOR_RESEARCH_INFERENCE` |
| `architecture` | One of `custom_cnn`, `mobilenet_v2`, `efficientnet_b0` |
| `model_name` | Must equal `architecture` |
| `model_version` | Non-empty string |
| `framework` | `TensorFlow/Keras`, matching `model_config.json` |
| `framework_version`, `keras_version` | Non-empty exact version strings; both must match the installed runtime |
| `model_path` | Relative path resolving within `models/`; `.keras` or `.h5` |
| `model_sha256` | 64 hexadecimal characters, matching the model file |
| `input_size` | Positive integer `[height, width]`, matching model configuration |
| `input_channels` | `3` (RGB; configured image must declare 3 channels and `color_mode: RGB`) |
| `input_dtype` | `float32` |
| `input_range` | `[0, 255]` before architecture-specific preprocessing |
| `preprocessing_version` | `rgb-exif-bilinear-f32-0-255-v1`, matching the implementation |
| `architecture_preprocessing` | Exact contract token for the selected architecture (below) |
| `class_labels` | Exact ordered 14-label list from `class_labels.json`, whose `num_classes` must be `14` |
| `class_indices` | Exact mapping from each label to its zero-based position in `class_labels` |
| `class_indices_are_provisional` | `false` in the manifest and class-label configuration |
| `output_type` | `probabilities` |
| `training_authorization` | `APPROVED`, plus a passing live training-authorization guard |
| `dataset_version` | Non-empty dataset-manifest identifier |
| `dataset_manifest_sha256` | 64 hexadecimal characters; must match the evaluation report |
| `split_identity` | SHA-256 identity of the ordered dataset version and sorted source-record, patient-group, and partition tuples; must match current approval evidence and report |
| `approval_binding_sha256` | SHA-256 of the current approval-binding metadata; must match current approval evidence and report |
| `evaluation_status` | `COMPLETED` |
| `evaluation_report_path` | Relative path resolving within `models/` |
| `evaluation_report_sha256` | 64 hexadecimal characters, matching the report file |
| `synthetic_only` | `false` in manifest and evaluation report |
| `research_status` | `EXPERIMENTAL_NOT_CLINICALLY_VALIDATED` |
| `clinical_use` | `false` |
| `training_seed` | Integer, matching the evaluation report |

The required `class_labels` order is:

1. Vitamin A deficiency
2. Vitamin B complex deficiency
3. Vitamin B12 deficiency
4. Vitamin B2 deficiency
5. Vitamin B3 deficiency
6. Vitamin B9 deficiency
7. Vitamin C deficiency
8. Vitamin D deficiency
9. Vitamin E deficiency
10. Vitamin K deficiency
11. Zinc deficiency
12. Iron deficiency
13. Biotin deficiency
14. Protein deficiency

`class_indices` must map these labels to integer indices `0` through `13` in
that order.

The architecture preprocessing tokens are `identity` for Custom CNN,
`tf.keras.applications.mobilenet_v2.preprocess_input` for MobileNetV2, and
`tf.keras.applications.EfficientNetB0` for the EfficientNetB0 application
entry point. The EfficientNet token records the selected application call; it
does **not** attest to the internal preprocessing layers. Those layers must be
verified against the recorded framework versions before the model can be
considered fully verified.

Artifact paths must be relative to the project and resolve inside `models/`.
The referenced report must repeat and match the model identity, framework and
versions, input contract, architecture preprocessing token, class order and
index mapping, dataset version and manifest hash, authorization status,
training seed, and research-only flags. It must contain valid aggregate and
per-class metrics consistent with its confusion matrix and test sample count.
The evaluation report is rejected if it is synthetic-only.

The training pipeline validates per-record approval, licence clearance,
final-target approval, image hashes, patient-group split isolation, and
`synthetic_only=false` before training. The authorization guard requires
non-empty source and audit registers, unique and matching record keys, explicit
approval for every manifest record, and matching source/audit partition
assignments. It also checks the actual split-manifest hash and derived split
identity against `training/config/approval_binding.json`.
Expected split-manifest validation errors stop the training entry point with a
blocked status and error type only; filesystem paths and exception tracebacks
are not printed.

The binding file is an evidence payload, not an approval status or approval
record. The existing independent human approval workflow must produce or
refresh it only after review. The detached `approval_binding.sig` file is
required alongside it and must contain a 64-byte Ed25519 signature over the
canonical UTF-8 JSON representation of the complete binding object:

```text
json.dumps(binding, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
```

The signature is detached and is not included in the signed payload. The
verification public key is supplied through the
`VITASCAN_APPROVAL_PUBLIC_KEY_PATH` environment variable. It must identify an
absolute PEM public-key file outside the project root. The private key belongs
only to the independent approver: generate and use it in a trusted, isolated
environment, protect it with suitable offline or hardware-backed storage and
access controls, and never place it in the repository or application host.
The approver must review the exact binding payload, serialize it as specified
above, and create the detached signature with an approved Ed25519 tool. A
deployment operator then installs only the PEM public key at a trusted,
read-only location outside the project and sets
`VITASCAN_APPROVAL_PUBLIC_KEY_PATH` in trusted service configuration; this
setting must never be request-controlled or sourced from the binding document.
No key or real signature was generated for this project.

The binding payload's required fields are:

| Field | Required value |
|---|---|
| `binding_version` | Integer `1` |
| `dataset_version` | Exact split-manifest filename |
| `dataset_manifest_sha256` | SHA-256 of the exact split-manifest bytes |
| `split_identity` | SHA-256 of canonical JSON containing the dataset version and sorted `(source_family, source_record_id, patient_group_id, partition)` tuples |
| `source_register_sha256` | SHA-256 of the current source approval register |
| `audit_register_sha256` | SHA-256 of the current eligibility audit register |

The source and audit hashes bind the reviewed register contents; the manifest
hash and split identity bind those approvals to the exact version and split.
Any change requires the human approval workflow to refresh both the binding
and its detached signature. The application never creates approval records,
changes approval statuses, generates a production binding, or signs approval
evidence automatically. `approval_binding_sha256` remains the SHA-256 of the
binding JSON bytes; the detached signature is independently required.

The current virtual environment has no Ed25519-capable cryptographic library.
The authorization guard therefore fails closed with
`ED25519_VERIFIER_UNAVAILABLE`, even if a binding and signature file are
present. There is no unsigned fallback and no substitute signature algorithm.
Production approval remains unavailable until an approved cryptographic
dependency and a reviewed verifier are provided. SHA-256 alone detects
changed bytes but does not authenticate who created an approval binding.

Readiness also requires the configured training status to be `APPROVED`, class
indices to be final, clinical use to be false, and data-governance settings to
require approvals, verified images/hashes, final targets, patient groups,
modality review, licence clearance, and patient-aware splits while disallowing
unapproved records and unknown patient independence. Reports and the
top-level manifest must match the current dataset version, manifest hash,
split identity, and approval-binding hash.

The current configuration remains blocked and class indices remain
provisional. No model manifest is created or approved by this code.

## Evaluation reports

After the existing training authorization guard and approved-manifest checks
pass, the training pipeline writes an evaluation report alongside each model
run. The report includes aggregate and per-class metrics, confusion matrix,
model and dataset-manifest hashes, framework and Keras versions, explicit
class-index mapping, input and architecture-preprocessing metadata, training
seed/configuration, and the explicit non-clinical status.

The Model Evaluation page displays these reports separately from existing
synthetic experiments and legacy database evaluation records. It omits reports
unless authorization, class-index, framework, preprocessing, data-kind, and
metric validation succeeds. Aggregate and per-class metrics are recalculated
from the confusion matrix with an absolute tolerance of `1e-6`. A displayed
evaluation report is not, by itself, approval for model inference; readiness
and artifact verification remain separate gates. Synthetic results are never
presented as real-image performance.

The training manifest validator now requires `synthetic_only=false` for every
record in an authorized non-synthetic training split. This is a fail-closed
requirement; an incomplete or synthetic manifest must not be used to produce
real-image evaluation claims.

## Prediction history and Grad-CAM

Predictions remain in the existing `Prediction` table. An additive
`PredictionArtifact` table stores upload linkage, model/preprocessing
provenance, training seed, output scores, and an optional Grad-CAM filename.
`db.create_all()` creates this new table without altering existing tables or
records. The uploaded image remains in the existing upload store; generated
overlays are stored in a private subdirectory and served only after checking
both the artifact and prediction owner.

If prediction succeeds but Grad-CAM cannot be generated, the application
records that status and reports the limitation. It does not invent or substitute
a heatmap.

## Run and test

From the project directory in PowerShell:

```powershell
$env:SECRET_KEY = "replace-with-a-local-development-secret"
.\venv\Scripts\python.exe run.py
```

Run focused preprocessing, Grad-CAM, readiness, and security/regression tests:

```powershell
$env:SECRET_KEY = "isolated-test-only-secret"
.\venv\Scripts\python.exe -W error::ResourceWarning -m unittest -v `
  test_image_preprocessing test_training_preprocessing_parity `
  test_gradcam_visualization test_gradcam_model_contract `
  test_model_readiness test_flask_security
```

TensorFlow-dependent parity and Grad-CAM model tests are skipped when
TensorFlow is unavailable. Their skip does not verify real model inference.
Training must not be attempted until the dataset and label governance process
has completed and the existing authorization guard passes.
