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

Use foreign keys, indexes, uniqueness constraints and transactions. Decide whether suggested and approved recipients belong in one table or separate tables during detailed schema design.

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
