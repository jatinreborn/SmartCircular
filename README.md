# SmartCircular

SmartCircular is a college circular management and student action-support prototype. Administrators upload and review notices, then explicitly publish them to selected recipients. Students see only circulars assigned to them, with summaries, deadlines, documents, and action items.

> Demo data is fictional. AI output and recipient suggestions are drafts—publication is never automatic.

## Included

- Flask application factory, SQLAlchemy models, hashed-password sign-in, CSRF protection and backend role authorization.
- Admin workflow: upload → PDF/OCR extraction → candidate facts → AI-assisted or clearly labelled mock summary → review → recipient choices → explicit publication.
- PyMuPDF digital-PDF extraction, optional Tesseract/Pillow OCR for scans, and conservative regex/spaCy candidate extraction.
- Provider-isolated Gemini and Groq analysis. Set `AI_ENABLED=false` for labelled mock drafts. A provider failure preserves the source and allows manual review.
- Deterministic profile matching. Student profiles are never sent to AI.
- Recipient-only student dashboard, original-file authorization, persistent task completion, audit log, filtering and pagination.
- Shared light, dark and system appearance, responsive navigation and offline interface assets.

## Faculty demonstration (Phase 3C)

Run this from the project root with dependencies installed. The demo uses temporary originals, a separate cookie, in-memory SQLite and mock mode. It does not need a configured database, migration, seed or provider credentials.

```powershell
.\.venv\Scripts\python.exe -m scripts.demo_phase3c
```

Choose distinct temporary passwords at the two prompts. Open [the demo](http://127.0.0.1:5054/login). Use separate browser profiles or sign out between roles. Ctrl+C ends the session. Run the command again to rebuild synthetic dates relative to the current day in India.

1. Sign in as `staff@example.invalid`. Explore **Analytics** for eight published notices across three months. Compare branch and semester groups, filter to one notice and export aggregate CSV. The data illustrates the interface only.
2. Review **Research fellowship applications**. Compare the source, give an action its own due date, save the reviewed draft, and verify the submission date separately. Save suggested recipients, return to review and confirm **Approve & publish**.
3. Sign in as `archive@example.invalid`. Open the new notice, inspect the matching explanation, save it and mark it unread. Find it in **Saved**. Check **Design challenge** for a missed action on an active notice. Use the calendar, upcoming agenda, ICS download and notification bell.
4. As administrator, use **Create revision** on a published notice and upload a synthetic correction. The existing notice stays available until the new review, selection and approval succeed. For imports, download the template under **Students**, validate it, inspect the preview and confirm within 15 minutes. Uploading it again shows duplicate errors.

## Phase 3C workflows

- Saving the main draft records administrator review. Regeneration requires confirmation and invalidates review on success. An initial provider failure offers labelled source excerpts. Failed regeneration preserves existing corrections. Always inspect both summaries against the original.
- Add, correct or reject dates. **Verify all non-rejected dates** confirms inspected classifications. Events and exams appear on the calendar without expiring a notice. Add, reorder or remove actions and set or clear dates before publication. A blank date inherits the final deadline.
- The detail page records the first observed opening. Personal unread and saved flags are separate. Combine text, publication and final deadline ranges, completion, reading state, saved status and ordering. Archived assignments stay searchable until withdrawal. The bell shows assignments, revisions, deadlines within seven days, due-today and missed actions. Marking alerts read is independent of opening a notice.
- Analytics defaults to current publications. Opening rate uses assignments tracked from publication. Unique viewers include observed openings of older notices. An opening does not prove comprehension. Groups use current profiles. Completion is self-reported per task. The all, partial and none counts use student–notice pairs with actions.
- The CSV template accepts up to 200 fictional profiles and 64 KiB of UTF-8. Use only `@example.invalid`, unique email and USN, CSE/AIDS/AIML/ECE/MECH, semester 1–8, section A–D, year YYYY-YY and CGPA 0–10. Individual passwords are optional at confirmation. Blank fields receive undisclosed random passwords.

## Using the workspace (Phase 3B)

- Use the sun, moon or monitor in the header to select light, dark or system appearance. The browser remembers appearance, desktop sidebar width and the student card/list view. Storage restrictions can limit persistence.
- On a phone, open the menu from the header. Escape or the backdrop closes it. The interface follows reduced-motion preferences. Use a modern browser with JavaScript enabled for the drawer, filters, preview switching and confirmation dialogs.
- Students can follow a dashboard statistic to its list. Upcoming deadlines use Indian calendar days. Open a notice to check the source, eligibility, documents and personal progress.
- Administrators can open **Needs review** for drafts and pending reviews. Choose or drop one file. The displayed limit applies to the entire request, including multipart overhead. Preview a source with **Original** or open it separately if the browser lacks an embedded PDF reader.
- Use the review section links to jump between fields. **Save draft** stores the main editor. Each **Save date** submits independently and keeps other edits in the page. Save before leaving or regenerating. Unsaved changes are not backed up. Under **Review recipients**, expand **Academic filters** and check both the in-view and total selections. Save choices before changing filters. Publication requires explicit confirmation.
- Interface icons, brand artwork and campus drawing are original local SVGs. Typography uses installed system fonts. The browser needs access to Flask. Live AI processing still requires access to the configured provider.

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

For an existing installation, **back up and rehearse the [Phase 3C migration](migrations/README.md) before starting the updated app**. Skip fresh setup and seeding.

For a new environment install Python 3.11+ and run these commands in the repository root.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
python -m scripts.demo_phase3c
```

The isolated demo listens on port 5054. For a persistent installation configure the intended database before continuing.

The default `.env.example` uses SQLite for an immediate local demo. The intended deployment database is MySQL; create a database and change the URL to:

```env
DATABASE_URL=mysql+pymysql://smartcircular:YOUR_PASSWORD@localhost/smartcircular
```

Follow the [migration runbook](migrations/README.md) for both SQLite and MySQL. The persistent local app listens on port 5000. Only for an empty, disposable development database, the older `python -m scripts.seed` command can populate the fictional accounts described below. It updates records and must stay off existing installations.

## AI providers and mock mode

The AI provider is selected in the untracked local `.env` file. Groq is supported through the official Groq Python SDK; Gemini remains available through the Google Gen AI SDK.

For Groq:

```env
AI_PROVIDER=groq
AI_ENABLED=true
GROQ_API_KEY=your_groq_api_key
GROQ_MODEL=openai/gpt-oss-120b
```

For Gemini:

```env
AI_PROVIDER=gemini
AI_ENABLED=true
GEMINI_API_KEY=your_gemini_api_key
GEMINI_MODEL=gemini-2.5-flash
```

Install dependencies with `pip install -r requirements.txt`, then restart Flask after changing `.env`. With AI enabled, missing keys and provider errors are shown to the administrator. Disable AI explicitly for mock output. Check all AI-generated content against the original circular before publication.

## Tesseract OCR

Digital PDFs work through PyMuPDF. For scanned PDFs/images, install Tesseract and either add it to `PATH` or set:

```env
TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe
```

When OCR is unavailable, the upload is retained and an actionable error is displayed.

## Optional legacy seed accounts

Legacy seed accounts are for disposable development databases only. Use the isolated faculty demo above to choose temporary passwords for both roles.

## Legacy seed workflow

1. Sign in as admin and upload PDF, image, or TXT.
2. Verify source text and all candidate criteria/dates/actions, then save the reviewed draft.
3. Inspect deterministic recipient suggestions, select recipients, and explicitly publish.
4. Sign in as a selected student, open an active assignment, and toggle an action whose deadline has not passed. Refresh to confirm it persists.

The seed script creates 200 fictional profiles (40 per branch) across CSE, AIDS, AIML, ECE and MECH. It is idempotent and updates the earlier synthetic seed accounts. The seeded Innovation Grant demonstrates branch/semester and CGPA matching, an exclusion, documents, a real deadline, and an event date that is not a deadline. The seeded showcase remains an unpublished draft and is hidden from students.

## Student deadlines and history (Phase 3A)

Use **Edit date → Save date** to verify one date. Saving the main draft leaves extracted dates unverified. Publication copies individual action dates to the selected students' tasks.

- **My circulars** opens Active Circulars. The Archive shows naturally expired assignments, latest final deadline first. Search filters both tab counts by title or summary. Original documents and personal checklist history remain available to selected recipients.
- The final deadline is the latest reviewed submission deadline, published action due date or personal task due date. Deadlines stay active through the entire day in India. Missing, rejected, unverified and informational dates never expire a notice. Without a qualifying deadline it stays active.
- **Action items** shows All, Pending, Completed and Missed. An individual task date takes priority, otherwise the final deadline applies. An overdue incomplete task is missed even if a later action keeps its notice active. Undated tasks without a fallback stay pending. Past-due actions lock, including completed actions. Completion records reflect the student's own checklist and do not verify submission or timeliness.
- The dashboard links to each list. Natural expiration leaves the publication intact. Administrator archiving withdraws the notice, document and tasks from all student views.

### Isolated classroom demo

From the repository root with the virtual environment active, run `python -m scripts.demo_phase3a`. Choose a temporary password at the prompt, then sign in as `archive@example.invalid` at `http://127.0.0.1:5053/login`. This local demo uses a separate in-memory SQLite database, a separate cookie and temporary text originals. It requires no seed command or API keys. Stop with Ctrl+C and rerun for fresh dates relative to today in India.

1. Before toggling anything, check **4 active**, **4 archived**, **3 pending**, **2 completed** and **3 missed**. Robotics registration is due today. Campus tour has only a past event date.
2. Open Missed Actions. Follow Design challenge to see a locked earlier task and an editable later task. Check the latter, then refresh to see the counts change.
3. Open the Archive to see all four completion badges. Search for Project exhibition and open its original and read-only checklist. Clear the search before switching tabs to see all active notices again.

## Tests

```powershell
python -m pytest -q
```

Tests cover authentication, password hashing, role restrictions, date classification, matching and publication/task creation. Run `python -m pytest -q tests/test_student_progress.py` for the isolated student deadline, visibility, dashboard and demo regressions.

Run `python -m pytest -q tests/test_workspace_ui.py` for template, asset, date label, review, upload and filter regressions. For browser checks, use disposable data and verify both roles in light and dark appearance at phone, tablet and laptop widths. Include keyboard navigation, invalid inputs, recipient totals, confirmation cancellation and the published read-only state.

## Prototype limits

- Notifications are in-app only. The calendar exports individual all-day events. No external delivery or calendar sync is configured.
- OCR and AI outputs must always be reviewed by an administrator.
- Production needs HTTPS, secret management, backups, rate limiting, deployment testing and a security review.
