# VitaScan AI

VitaScan AI is an academic research and educational prototype. It is not a
medical diagnostic service; visual similarity does not establish a diagnosis
or vitamin deficiency.

## Documentation

See [Reference Library and Research Workflow](docs/REFERENCE_LIBRARY_AND_COMPLETION.md)
for the system architecture, dry-run audit methodology, controlled
reference-only import, admin review requirements, security safeguards,
synthetic-only experiment results, screenshots, limitations, and verification
commands.

## Run locally

In PowerShell from the repository root:

```powershell
$env:SECRET_KEY = "set-a-local-development-secret"
.\venv\Scripts\python.exe .\run.py
```

The development server is for local testing only. Do not expose it to the
public internet.