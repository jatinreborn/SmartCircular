# SmartCircular

SmartCircular is a college circular management and student action-support prototype. Administrators upload and review notices, then explicitly publish them to selected recipients. Students see only circulars assigned to them, with summaries, deadlines, documents, and action items.

> Demo data is fictional. AI output and recipient suggestions are drafts—publication is never automatic.

## Included

- Flask application factory, SQLAlchemy models, hashed-password sign-in, CSRF protection and backend role authorization.
- Admin workflow: upload → PDF/OCR extraction → candidate facts → Gemini-generated or clearly labelled mock summary → review → recipient choices → explicit publication.
- PyMuPDF digital-PDF extraction, optional Tesseract/Pillow OCR for scans, and conservative regex/spaCy candidate extraction.
- Provider-isolated Gemini JSON analysis. No key means visibly labelled mock mode; a real-provider failure preserves the draft rather than silently becoming mock output.
- Deterministic profile matching. Student profiles are never sent to AI.
- Recipient-only student dashboard, original-file authorization, persistent task completion, audit log, filtering and pagination.
- Responsive premium dark-navy admin and light-lavender student UI.

## Layout

```text
app/                 Flask routes, models, services, AI integration, templates, assets
scripts/seed.py      Idempotent fictional demo-data seed
tests/               pytest coverage for core workflow rules
migrations/          Flask-Migrate guidance / generated Alembic revisions
uploads/             Runtime documents (ignored by Git)
config.py, run.py    Runtime configuration and entry point
```

## Setup (Windows PowerShell)

Install Python 3.11+ first; `python --version` must work in a new terminal. Then:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
Copy-Item .env.example .env
python scripts\seed.py
python run.py
```

Open `http://127.0.0.1:5000`.

The default `.env.example` uses SQLite for an immediate local demo. The intended deployment database is MySQL; create a database and change the URL to:

```env
DATABASE_URL=mysql+pymysql://smartcircular:YOUR_PASSWORD@localhost/smartcircular
```

For MySQL or any database whose records must be preserved, create and apply migrations rather than relying on the demo bootstrap:

```powershell
flask --app run db init
flask --app run db migrate -m "initial schema"
flask --app run db upgrade
python scripts\seed.py
```

Run `db init` only once. Commit generated migration revisions after review.

## Gemini and mock mode

Put your own value only in the untracked `.env` file:

```env
GEMINI_API_KEY=your_real_key
GEMINI_MODEL=gemini-3.8-flash
AI_PROVIDER=gemini
AI_ENABLED=true
```

The project uses the current `gemini-3.8-flash` model by default. The model remains configurable—use one available to your Gemini API project. The Google Gen AI Python SDK dependency is constrained to the current 3.x major version. No key or `AI_ENABLED=false` activates clearly labelled **DEMO / MOCK AI OUTPUT**. A configured Gemini error is shown as an error and can be retried; it does not silently switch provider.

## Tesseract OCR

Digital PDFs work through PyMuPDF. For scanned PDFs/images, install Tesseract and either add it to `PATH` or set:

```env
TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe
```

When OCR is unavailable, the upload is retained and an actionable error is displayed.

## Demo accounts

| Role | Email | Password |
|---|---|---|
| Administrator | `admin@smartcircular.demo` | `Admin@123` |
| Student | `student001@smartcircular.demo` | `Student@123` |

These credentials are for development demonstrations only. Student accounts use `student001@smartcircular.demo` through `student200@smartcircular.demo`, with the shared demo password `Student@123`.

## Demo workflow

1. Sign in as admin and upload PDF, image, or TXT.
2. Verify source text and all candidate criteria/dates/actions, then save the reviewed draft.
3. Inspect deterministic recipient suggestions, select recipients, and explicitly publish.
4. Sign in as a selected student, open the assigned circular, and toggle an action. Refresh to confirm it persists.

The seed script creates 200 fictional profiles (40 per branch) across CSE, AIDS, AIML, ECE and MECH. It is idempotent and updates the earlier synthetic seed accounts. The seeded Innovation Grant demonstrates branch/semester and CGPA matching, an exclusion, documents, a real deadline, and an event date that is not a deadline. The seeded showcase remains an unpublished draft and is hidden from students.

## Tests

```powershell
python -m pytest -q
```

Tests cover authentication, password hashing, role restrictions, date classification, matching and publication/task creation.

## Prototype limits 

- No email, SMS, WhatsApp, or push delivery; dashboard tasks/deadlines are the current notification surface.
- OCR and AI outputs must always be reviewed by an administrator.
- Production needs HTTPS, secret management, backups, rate limiting, migration revisions and a security review.

## Benift of SmartCircular

- Centralized Information: All important college circulars are available in one platform.
- Personalized Access: Students receive circulars based on their profiles and eligibility.
- AI-Powered Summaries: Long circulars can be converted into easy-to-understand summaries.
- Deadline Tracking: Important dates and deadlines are easier to identify.
- Action Management: Students can track and complete tasks associated with circulars.
- Admin Control: Administrators review and approve circulars before publishing them.

