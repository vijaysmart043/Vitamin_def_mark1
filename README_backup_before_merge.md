<<<<<<< HEAD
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
=======
# VitaScan AI — Vitamin Deficiency Research & Symptom Exploration Platform

VitaScan AI is an academic **M.Tech AI/ML project** focused on exploring how software and machine-learning techniques can support educational research into vitamin-deficiency-related symptoms.

The current working application includes a Flask-based web interface, user authentication, symptom exploration, educational information, research-progress reporting, and experimental model-evaluation reporting. The symptom feature uses transparent, rule-based associations. It is **not a medical diagnostic system**.

> **Important medical disclaimer:** VitaScan AI is for research and educational purposes only. It does not diagnose vitamin deficiencies, estimate a person's medical probability of having a deficiency, or replace professional medical advice. Symptoms can have many causes. Consult a qualified healthcare professional for medical concerns.

---

## 1. Project objectives

- Build a web application using Python and Flask.
- Provide a structured symptom-exploration workflow.
- Explain possible nutrient-related associations and alternative causes in an educational format.
- Present research progress and clearly labelled experimental results.
- Demonstrate software engineering practices such as authentication, CSRF protection, input validation, controlled file uploads, and automated tests.
- Keep experimental synthetic-data results separate from real-world clinical evidence.

## 2. Current application features

### User accounts and navigation

- User registration, login, and logout.
- Login-protected application pages.
- Dashboard and About page.
- Navigation to symptom exploration and research-progress pages.

### Symptom Exploration

The user selects symptoms from five groups:

1. Skin and Hair
2. Eyes and Vision
3. Mouth and Tongue
4. Bones and Muscles
5. Energy and General Health

The current symptom matcher uses a curated set of symptom-to-nutrient rules. It can display educational associations for nutrients including Vitamin A, Vitamin B12, Folate (Vitamin B9), Niacin (Vitamin B3), Vitamin C, Vitamin D, Iron, Zinc, and Protein.

After the user selects symptoms and clicks **Explore**, the page can show:

- Number of selected symptoms.
- Number of nutrient associations.
- Number and percentage of selected symptoms matched by the rules.
- Nutrient-wise rule-match coverage.
- Symptom-category distribution.
- A nutrient comparison bar chart.
- A symptom-category doughnut chart.
- Symptoms that were not matched by the current rules.
- Educational explanations, alternative causes, and reference links.

The percentages are **rule-match coverage statistics only**. They are not disease probabilities, diagnostic confidence scores, or estimates of deficiency severity.

Clicking **Clear** resets the selection and removes the previous exploration output. The Energy and General Health group is intentionally text-only in the symptom gallery.

### Research Progress

The research-progress section presents the project's staged experimental work and its limitations. It is intended to make the distinction between software experiments and clinical evidence clear.

### Model Evaluation and synthetic experiments

The project includes experimental reports generated using **synthetic, non-medical images**. These experiments were used to test the research pipeline and reporting interface, not to establish clinical performance.

The recorded experiments include:

- Synthetic image generation and dataset splitting.
- CNN experiments and repeated-seed stability checks.
- Grad-CAM visualization experiments on synthetic images.
- HOG feature extraction with an RBF-SVM baseline.
- Experimental metric and plot reporting.

Reported synthetic experiment results include a CNN test accuracy of approximately 94.29% in one experiment, 98.57% in one repeated-seed experiment, and 100% for an HOG + RBF-SVM synthetic test. These figures describe only the corresponding synthetic experiments. They must not be interpreted as accuracy on real patient images or as evidence of medical usefulness.

The application contains safeguards intended to prevent an unapproved image model from being treated as ready for inference. Do not bypass model-readiness checks or change the research/clinical-use flags to make an unavailable model appear active.

### Image upload and prediction pages

The application contains upload and prediction-related interface routes from the wider project structure. Availability of an actual image-model prediction depends on the model-readiness requirements and a valid model package. A working interface route does not mean that a clinically validated image model is available.

---

## 3. Technology stack

| Area | Technology |
|---|---|
| Programming language | Python |
| Web framework | Flask |
| Front end | HTML, CSS, JavaScript, Jinja templates |
| Database | SQLite |
| Authentication and sessions | Flask application authentication |
| Form security | Flask-WTF / CSRF protection |
| Image handling | Pillow (PIL) |
| Data and experiments | NumPy, pandas, scikit-learn, Matplotlib |
| Deep-learning experiments | TensorFlow / Keras in Google Colab |
| Version control | Git and GitHub |

The exact installed package versions are defined by the project's dependency files, where provided.

---

## 4. Application structure

The main folders and files include:

```text
Vitamin_Deficiency_Detection/
│
├── app/
│   ├── __init__.py
│   ├── routes/
│   │   ├── main.py
│   │   └── ...
│   ├── services/
│   │   ├── symptom_matcher.py
│   │   └── ...
│   ├── templates/
│   │   ├── base.html
│   │   ├── symptom_exploration.html
│   │   └── ...
│   └── static/
│       ├── css/
│       │   └── style.css
│       ├── js/
│       └── results/
│
├── database/
│   └── app.db                 # Local application database; do not publish real user data
│
├── instance/
│   └── uploads/               # Local uploaded files; do not publish user uploads
│
├── research/
│   └── sample_phase/          # Research experiment outputs and reports
│
├── models/                    # Model artifacts, if present and approved for distribution
├── tests / test_*.py          # Automated tests (actual names may vary)
├── run.py                     # Application entry point
├── requirements.txt           # Python dependencies, if included
└── README.md
```

This is a guide to the principal project areas, not a guarantee that every optional folder or file exists in every checkout.

---

## 5. Requirements

- Windows 10 or Windows 11.
- Python 3.12 recommended for the current development environment.
- Git.
- Visual Studio Code or another Python editor.
- A modern web browser.

The Flask application can be run locally on a CPU. Google Colab with a GPU was used for some TensorFlow research experiments. A GPU is not required just to run the Flask symptom-exploration application.

---

## 6. Installation on Windows (PowerShell)

### Step 1 — Clone the GitHub repository

Replace the example URL with the URL of your own GitHub repository.

```powershell
git clone https://github.com/YOUR-GITHUB-USERNAME/VitaScan-AI.git
cd VitaScan-AI
```

If you already have the project folder, open PowerShell in that folder instead.

### Step 2 — Create a virtual environment

```powershell
py -3.12 -m venv venv
```

### Step 3 — Activate the virtual environment

```powershell
.\venv\Scripts\Activate.ps1
```

If PowerShell blocks activation for the current terminal session, run:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

Then activate the environment again:

```powershell
.\venv\Scripts\Activate.ps1
```

### Step 4 — Install dependencies

If the repository contains `requirements.txt`:

```powershell
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

If the dependency file is not included, install only the packages specified by the project maintainer. Do not assume that installing TensorFlow is necessary to run the Flask symptom-exploration features.

### Step 5 — Configure the secret key

Set a development-only secret key in the current PowerShell session:

```powershell
$env:SECRET_KEY = "replace-with-a-long-random-development-secret"
```

For a persistent or deployed environment, configure a strong secret through the hosting provider's environment-variable settings. Never commit a real secret key to GitHub.

### Step 6 — Start the application

```powershell
python run.py
```

Open the local address printed by Flask in your browser. In the standard development configuration this is commonly:

```text
http://127.0.0.1:5000
```

Stop the server with `Ctrl+C` in the PowerShell window running Flask.

---

## 7. How to operate the application

1. Start the Flask application using `python run.py`.
2. Open the local application address in a browser.
3. Register an account if one is not already available.
4. Log in.
5. Open **Dashboard** to view the application navigation.
6. Open **Symptom Exploration**.
7. Select one or more symptoms from the available categories.
8. Click **Explore** to view the rule-based educational associations, metrics, and charts.
9. Review the alternative causes and references. Do not treat the results as a diagnosis.
10. Click **Clear** to unselect all symptoms and remove the previous results and charts.
11. Open **Research Progress** and **Model Evaluation** to review the available project experiment reports.
12. Use **Logout** when finished.

If an image-model feature reports that a model is unavailable, this is an intentional readiness safeguard. Do not bypass it by manually changing model status or manifest values.

---

## 8. Running automated tests

Run tests from the project root with the virtual environment activated.

The main Flask security test suite can be run with:

```powershell
$env:SECRET_KEY = "isolated-test-only-secret"
python -W error::ResourceWarning -m unittest -v test_flask_security
```

The security suite has previously reported **28 passing tests** in the development environment. Re-run the tests on your own checkout and inspect the output before relying on that result.

For a basic Python syntax compilation check:

```powershell
python -m compileall -q app
```

To check that the symptom-exploration Jinja template can be loaded:

```powershell
python -c "from app import create_app; app=create_app(); app.jinja_env.get_template('symptom_exploration.html'); print('Template compilation passed')"
```

Run any additional tests documented in the repository. Do not run research scripts or tests that require datasets, credentials, or external services unless their requirements and authorization are understood.

---

## 9. Security and privacy notes

Before publishing the repository:

- Do not commit `.env` files, secret keys, passwords, API tokens, or credentials.
- Do not commit `database/app.db` if it contains real account information or user data.
- Do not commit `instance/uploads/` or private uploaded images.
- Do not publish personal information, email addresses, or private records from test data.
- Review dataset and image licences before redistributing any assets.
- Keep generated test accounts and passwords out of the README.
- Use synthetic or clearly licensed sample data for public demonstrations.
- Configure `SECRET_KEY` through environment variables.
- Keep CSRF protection and authentication enabled.
- Do not remove upload validation, file-size limits, or ownership checks.

A suggested `.gitignore` (adapt it to the actual project before committing):

```gitignore
# Python
__pycache__/
*.py[cod]
*.pyo
.pytest_cache/

# Virtual environments
venv/
.venv/

# Secrets and local configuration
.env
.env.*
!.env.example

# Local database and user uploads
database/*.db
instance/uploads/
*.sqlite
*.sqlite3

# Editor / operating-system files
.vscode/
.idea/
.DS_Store
Thumbs.db

# Logs
*.log
```

Do not blindly ignore research reports or model files that are intended to be part of the public academic deliverable. Review each file and its redistribution permissions first.

---

## 10. Research limitations and responsible use

- The symptom matcher is a rule-based educational tool, not a clinically validated inference model.
- A symptom can be associated with several nutritional and non-nutritional causes.
- Rule-match coverage percentages describe how the selected symptoms overlap with the application's current rules. They do not represent the probability of a deficiency.
- Synthetic images are artificial test inputs. Performance on synthetic data does not establish performance on real-world images.
- Grad-CAM heatmaps from synthetic experiments do not establish clinical explainability.
- The project is not approved or intended for diagnosis, treatment recommendations, screening, or clinical deployment.
- Real-world clinical validation, appropriate approvals, reliable labels, patient-independent evaluation, and licensing review would be necessary before any future clinical research claims could be made.

---

## 11. Future development

Potential future work may include improving the educational content, accessibility, usability, test coverage, and documentation. Any future work involving real-world medical data or clinical claims would require separate evidence, permissions, ethical review where applicable, and appropriate validation before implementation or deployment.

---

## 12. Academic project description

**Project title:** Vitamin Deficiency Detection Using Deep Learning and Explainable AI

**Application name:** VitaScan AI

**Project type:** M.Tech academic research and software prototype

**Current implemented focus:** Flask web application with symptom-based educational exploration, transparent rule-match metrics, charts, research-progress reporting, and synthetic-experiment reporting.

**Intended use:** Research and education only; not a medical diagnostic tool.

---

## 13. Upload the project to GitHub

Run these commands from the project root. First inspect the files that Git sees:

```powershell
git status
```

Initialize Git only if the folder is not already a Git repository:

```powershell
git init
```

Add the GitHub repository as `origin` only if it has not already been configured:

```powershell
git remote add origin https://github.com/YOUR-GITHUB-USERNAME/VitaScan-AI.git
```

If `origin` already exists, inspect it instead of adding it again:

```powershell
git remote -v
```

Review sensitive and large files before staging. Then stage the files you intend to publish:

```powershell
git add .
```

Review the staged changes carefully:

```powershell
git status
git diff --cached --stat
```

Create the first commit:

```powershell
git commit -m "Add VitaScan AI project"
```

Set the main branch name:

```powershell
git branch -M main
```

Push to GitHub:

```powershell
git push -u origin main
```

GitHub may ask you to authenticate through a browser or credential manager. Use GitHub's supported sign-in flow; do not put a password or personal access token directly into the command or README.

After pushing, open the repository page on GitHub and confirm that `README.md` is displayed and that no private database, upload, secret, or restricted dataset has been published.

---

## 14. Suggested GitHub repository description

> VitaScan AI is an academic Flask-based research prototype for educational symptom exploration, nutrient-related information, transparent rule-match metrics, and reporting of synthetic machine-learning experiments. Not for medical diagnosis.

**Suggested topics:** `flask`, `python`, `machine-learning`, `explainable-ai`, `symptom-exploration`, `research-project`, `sqlite`, `html`, `css`, `javascript`

---

## 15. Acknowledgement

This project was developed as an academic M.Tech AI/ML project. Update this section with the author, institution, supervisor, and acknowledgements only if you want those details to be public.
>>>>>>> f0eca6c0d89a4175a1336cc6423c82b5beb36082
