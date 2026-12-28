# SmartCircular — Architecture

> Technical design reference. Keep this document synchronized with approved implementation decisions.

## 1. System overview

SmartCircular is a responsive browser-based application. Admins and students use a web browser. Flask owns authentication, authorization, business logic, document processing, AI orchestration, recipient matching and database access.

```mermaid
flowchart TD
  A[Admin browser] --> B[Flask application]
  S[Student browser] --> B
  B --> F[Safe file storage]
  B --> X[Text extraction]
  X --> P[PyMuPDF]
  X --> T[Tesseract OCR]
  B --> N[spaCy + regex rules]
  N --> C[Candidate structured fields]
  C --> G[Generative AI provider]
  G --> H[Summary + checklist draft]
  C --> M[Recipient matching]
  DB[(MySQL)] <--> M
  H --> R[Admin review and approval]
  M --> R
  R -->|Explicit publish only| DB
  DB --> D[Student dashboard]
```

## 2. Application layers

### Presentation
- HTML templates, CSS and JavaScript.
- Separate admin and student navigation.
- Responsive layouts.
- Frontend hiding is not a substitute for backend authorization.

Phase 3B uses `base.html` for navigation, role context, flashes and a native confirmation dialog. Shared Jinja macros live in `_ui.html`. Local SVG symbols and system fonts avoid third-party asset requests. Shared CSS defines semantic colours and components. Each authenticated role loads one additional stylesheet.

`preferences.js` applies the stored appearance before CSS loads. Local storage contains only display preferences. `app.js` manages keyboard navigation, preferences, confirmation and busy feedback. `admin.js` handles source switching, upload feedback, unsaved edits, CGPA controls and selected counts. The preview uses the administrator's existing authorized original URL. Individual date saves post the existing CSRF-protected form and check the returned review page before updating the displayed candidate. The main editor and other date fields stay in place. Student completion uses the existing server round trip.

The administrative review queue combines DRAFT and PENDING_REVIEW. The directory and recipient query eager-load user records for the email display. Presentation changes do not alter the matching rules or the publication transaction.

### Flask application
- Routes/controllers handle HTTP requests.
- Services implement upload, extraction, AI generation, matching, review, publication and dashboard use cases.
- Validate inputs and enforce roles server-side.

### Document processing
- PyMuPDF extracts embedded text from digital PDFs.
- Tesseract handles scanned PDFs/images.
- Return extraction text, source type, status and warnings.
- Do not silently treat empty extraction as success.

### Structured extraction
- Python regex and spaCy rules identify candidate dates, branch, semester, section, eligibility, exclusions, documents and actions.
- Preserve source evidence/page references where practical.
- Ambiguous fields must be flagged, not guessed.

### Generative AI
- Hide provider-specific calls behind a small provider/service interface.
- Input circular text and relevant extracted fields only.
- Output schema-validated summary/checklist data.
- Handle timeout, rate limit, provider outage, malformed JSON and missing credentials.
- Do not send student profiles or the student table to the AI provider.

### Recipient matching
- Match explicit criteria against student profile attributes using SQL or transparent backend rules.
- Explain suggested matches where practical.
- Keep suggestions logically distinct from approved recipients.
- Admin changes must determine the final recipient list.

### Persistence
- MySQL stores users, student profiles, circular metadata, extracted fields, dates, checklist items, recipient assignments, checklist progress and audit events.
- Original documents are stored in controlled file storage. Store a safe storage key/relative path in MySQL, not an arbitrary user-provided path.

## 3. Proposed repository structure

```text
SmartCircular/
├── AGENTS.md
├── README.md
├── PROJECT_SPEC.md
├── ARCHITECTURE.md
├── DEVELOPMENT_PLAN.md
├── CHANGELOG.md
├── .gitignore
├── .env.example
├── requirements.txt
├── run.py
├── app/
│   ├── __init__.py
│   ├── config.py
│   ├── extensions.py
│   ├── models/
│   ├── auth/
│   ├── admin/
│   ├── student/
│   ├── circulars/
│   ├── processing/
│   │   ├── pdf_extractor.py
│   │   ├── ocr_extractor.py
│   │   ├── text_cleaner.py
│   │   ├── field_extractor.py
│   │   └── date_classifier.py
│   ├── ai/
│   │   ├── provider.py
│   │   ├── prompts.py
│   │   ├── schemas.py
│   │   └── service.py
│   ├── matching/
│   ├── dashboard/
│   ├── templates/
│   └── static/
├── migrations/
├── tests/
├── scripts/
├── instance/       # local configuration; never commit secrets
└── uploads/        # runtime uploads; normally ignored by Git
```

This is a target structure, not a requirement to create empty placeholder files immediately. Build coherent modules as functionality is implemented. Avoid one giant Python file.

## 4. Data contracts

### Extraction result (illustrative)
```json
{
  "status": "success",
  "source_type": "digital_pdf",
  "text": "Extracted circular text...",
  "page_count": 2,
  "warnings": []
}
```

Possible source types: `digital_pdf`, `scanned_pdf`, `image`, `plain_text`.

### Structured extraction result (illustrative)
```json
{
  "title": null,
  "branch": [],
  "semester": [],
  "section": [],
  "eligibility_conditions": [],
  "exclusions": [],
  "required_documents": [],
  "required_actions": [],
  "dates": [
    {
      "date": null,
      "type": "submission_deadline | event_date | issue_date | other | uncertain",
      "source_text": "Exact nearby wording",
      "confidence": "high | medium | low"
    }
  ],
  "warnings": []
}
```

### AI response (illustrative)
```json
{
  "summary": "Summary supported by the circular.",
  "checklist": [
    {
      "task": "Register for the workshop",
      "deadline": null,
      "required_documents": [],
      "source_evidence": "Relevant wording from the circular"
    }
  ],
  "uncertainties": []
}
```

Validate real outputs against a schema. Invalid output must not be published; allow retry or manual correction.

### Recipient matching result
Return suggested student identifiers, criteria applied, inclusion/exclusion reasons where practical, and warnings for incomplete/ambiguous criteria. The application—not the LLM—decides recipients.

## 5. Proposed database entities

Design exact field types and migrations before implementation.

- `users`: id, login identifier/email, password_hash, role, is_active, timestamps.
- `students`: id, user_id, USN/sample identifier, name, branch, semester, section, timestamps.
- `circulars`: id, title, original filename, safe storage key, source type, extracted text, extraction/processing status, summary, created_by, publication status, published_at, timestamps.
- `circular_criteria`: circular_id, criterion_type/value, exclusion flag, source evidence, confidence/review state.
- `circular_dates`: circular_id, date value/type, source evidence, confidence, admin-confirmed flag.
- `checklist_items`: circular_id, task text, nullable deadline, required documents, sort order.
- `circular_recipients`: circular_id, student_id, suggested/approved/removed state, assigned_by, timestamp.
- `student_checklist_progress`: checklist item, student, completion state and timestamp.
- `audit_logs`: actor, circular, action, details and timestamp.

Use foreign keys, indexes, uniqueness constraints and transactions. The unique student and circular pair in `circular_recipients` holds the current matching state.

### Student progress (Phase 3A)

`app/services/student_progress.py` scopes notices to `PUBLISHED` and the student's `selected` recipient row. Task reads require both the student's ID and a visible parent. The same scope protects details, original downloads and task changes. Administrator `ARCHIVED` removes access even if recipient and task rows remain.

The service batches related dates, actions, personal tasks and requested documents. It classifies assignments in memory once per request before applying the dashboard limits of eight notices and six upcoming actions. Counts cover the entire matching set. Expiration and missed status are derived without database writes or scheduled jobs.

- Only non-null `CircularDeadline` values with type `submission_deadline` and verification status `reviewed` qualify. Saving an individual date verifies it. Extraction, AI text, general review and publication alone do not. Issue, event, examination, interview and ambiguous dates cannot set a deadline through this classification.
- Take the maximum of qualifying dates, published `CircularAction.due_date` values and this student's `StudentTask.due_date` values, including completed items. Publication copies action dates when present. Never inspect a peer's task dates. Without any date, the notice remains active.
- An individual student task date overrides the fallback final deadline. Compare strictly before the local calendar day. `india_today` accepts an aware instant and uses Asia/Kolkata with a UTC+05:30 fallback when Windows lacks IANA data. Stored naive UTC timestamps display in IST.
- Completed takes precedence over missed. The past-due check locks both states on POST. Hidden records return 404, visible locked actions return 403. Personal archive badges summarize saved progress without inferring when an external submission occurred.

### Review, engagement and reporting (Phase 3C)

- The administrator blueprint serializes draft writes using a conditional update. The publication service checks saved review, date verification and selection, conditionally claims the draft, resolves selected profiles, snapshots deterministic explanations and creates tasks, tracking rows and audit records in one transaction. Matching checks branch, semester and CGPA. Additional source restrictions require human inspection. Provider failure on a new upload uses labelled local excerpts. Failed regeneration leaves the saved draft intact.
- Exact SHA-256 content matches redirect to an existing record unless the administrator explicitly revises its source. Failed extractions can be retried. `circular_revisions.circular_id` identifies the replacement and `previous_id` references its predecessor. Publication conditionally withdraws a still-current parent. A conflicting replacement rolls back. Linked history is protected from deletion.
- `recipient_engagement.recipient_id` is a one-to-one foreign key to the assignment. An authorized detail request records the first observed opening using SQL COALESCE and clears personal unread. Bookmark and unread controls use CSRF-protected POST. Existing assignments start with unknown history and a personal unread default. Only new publications enable `tracked_from_start`.
- `schedule.py` derives all-day occurrences and alerts from reviewed dates and effective task dates. A task on the submission day represents that submission. Calendar months and reminders use IST. Downloads use escaped and folded iCalendar records. `notification_reads` has a composite primary key of recipient and event key. A deadline changing from upcoming to due today creates a distinct alert. Withdrawal removes access via the publication scope.
- `analytics.py` aggregates selected assignments and the same task classification, splitting tracked rates from distinct observed viewers. It uses current student groups and IST publication months. The administrator can inspect a withdrawn circular individually. Queries batch related rows and aggregation runs in memory. Reassess for large deployments.
- `student_import.py` validates bounded fictional CSV input. An administrator-bound signed preview expires after 15 minutes. Confirmation revalidates duplicates and hashes individual credentials before a single commit. Passwords stay out of the template, preview token and logs.

See the [additive database upgrade](migrations/README.md) for the separate Alembic lineage and recovery procedure.

### Extraction and draft consistency (Phase 3D)

**Source and dates.** Text extraction remains local. The rule engine operates on the complete available text. It associates a date with a bounded preceding context after the previous date, preserving a source excerpt. Registration, application and submission cutoffs share `submission_deadline`. Examinations use `exam_date`. Interviews, presentations and verification sessions use `event_date`. Issue dates stay in the source. Uncertain or invalid candidates persist for individual correction or rejection and block bulk verification. Reviewed effective dates flow through the existing student schedule. Clearing a task date restores the final deadline fallback.

**Eligibility.** `academic.py` parses explicit academic comparisons, lists, ranges and exclusions. Branch, semester and CGPA columns remain the primary inclusion fields. `matching.py` stores comparison strictness, branch and semester exclusions, extraction state and warnings in the existing exclusions Text column with a `rules-v1:` JSON prefix. Access it through `rules_for`. Legacy restriction text remains readable and requires human judgment. The review page distinguishes restricted, explicitly unrestricted, missing and unsupported eligibility. Missing and unsupported criteria suppress automatic suggestions. Administrators can select manually or deliberately replace restrictions with their reviewed fields. Blank replacement fields allow all students. Only the recipient's saved explanation is shown. New logic does not reprocess or change old publications.

**Write protocol.** A draft form carries the circular ID and latest circular audit ID. The backend serializes writes on the draft row and checks the version before processing review, date, regeneration, selection and approval requests. Each successful mutation must append its circular audit entry in the same transaction. Direct edits outside the application do not participate. CSRF and role checks remain independent. The inline date editor refreshes tokens only when the returned page matches its saved revision. Material criteria changes move selected draft rows to `selected_stale`. Publication stays blocked until all such rows are explicitly reviewed or deselected. A filtered save can clear only visible stale rows. The picker shows global saved counts alongside filtered controls.

**Long input.** A provider call includes at most 30,000 source characters including omission markers. Longer sources are sampled in order from the beginning, middle and end in one prompt. Existing provider retries still apply. The review notice warns of partial coverage, including for older long provider analyses. Mock and local excerpt modes remain labelled separately. Failed regeneration leaves previous wording and review intact.

**Read paths.** The bell reuses the full authorized assignment list and derived alerts within one request. Search results cannot narrow its scope. Administrative counters group by publication status, and list and report queries avoid fetching circular source bodies. The evaluation command and measured limits are in [EXTRACTION_EVALUATION.md](EXTRACTION_EVALUATION.md).

## 6. Security and privacy
- Hash passwords using a recognized secure method.
- Configure secure Flask sessions and CSRF protection for state-changing forms.
- Validate file type/size; sanitize display names; generate storage names server-side.
- Keep uploads outside executable/public paths; authorize downloads.
- Keep secrets in environment variables; `.env` must be ignored by Git.
- Use parameterized queries or an ORM.
- Enforce role checks on every protected route.
- Do not send student records to external AI.
- Do not log passwords, API keys or unnecessary personal data.
- Use synthetic student data in the prototype.

## 7. Error states
Handle unsupported/oversized files, empty PDF text, OCR failure, poor extraction, uncertain NLP fields, AI timeout/rate limit/invalid JSON, no recipient matches, database outage, unauthorized access and publication without approval. A processing failure must not delete the original document or destroy an existing draft.

## 8. Deployment
Develop locally on Windows with Flask, MySQL and a provider API unless local inference is explicitly selected. Later deployment requires persistent document storage, HTTPS, secrets management, backups and access control. A responsive web application is sufficient; native mobile apps are not required.

## 9. Decision log
Record date, decision, rationale and consequences for each approved architectural decision.

| Status | Decision |
|---|---|
| Confirmed | Flask backend |
| Confirmed | MySQL persistence; SQLite is allowed only as the documented local demo fallback |
| Confirmed | PyMuPDF + Tesseract |
| Confirmed | spaCy + regex/rules |
| Confirmed | Configurable Gemini provider with explicit mock mode when no key is configured |
| Fixed requirement | Admin approval before publication |
| Confirmed | Responsive web application |
| Confirmed | Published circulars are immutable; archive and publish a reviewed revision instead |

Do not mark proposed choices final until confirmed by the project owner.
