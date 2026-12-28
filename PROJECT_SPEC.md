# SmartCircular — Project Specification

> Product requirements source of truth. Read before implementing. If code or another document conflicts with this specification, identify the conflict and ask; do not silently choose.

## 1. Project identity
- Name: SmartCircular
- Type: Web-based college circular management and student action-support system.
- Institution context: Shri Madhwa Vadiraja Institute of Technology and Management (SMVITM), affiliated with VTU.
- Branch context: Computer Science and Engineering.
- Group: Team 09.
- Members: Deekshith (4MW24CS035), Himesh Naik (4MW24CS056), Jatin Naik (4MW24CS057), Karthik B Nayak (4MW24CS059).
- Guide: Ms. R Soundharya, Assistant Professor.

## 2. Problem
College circulars are distributed through multiple channels, making it difficult for students to find relevant announcements, identify what applies to them, and track actions and deadlines. SmartCircular centralizes circular management and helps administrators distribute relevant, actionable information.

## 3. Goals
1. Centralize administrator upload, review, management and publication of circulars.
2. Extract eligibility, required documents, actions and deadlines.
3. Generate concise summaries and actionable checklists using a generative AI model.
4. Suggest recipients by matching explicit circular criteria against student profiles.
5. Require administrator review and approval before publication.
6. Give students a dashboard of relevant circulars, summaries, checklists and deadlines.
7. Help students stay aware of responsibilities and complete actions on time.

## 4. Users and permissions

### Administrator
- Sign in securely.
- Upload digital PDFs, scanned PDFs, images, and optionally plain text.
- View original documents and extracted text.
- Review and edit extracted fields, summaries, checklists and deadlines.
- Review suggested recipient groups/students and matching criteria.
- Add/remove recipients and adjust filters.
- Save drafts and explicitly publish after review.
- Manage existing circulars and their statuses.

### Student
- Sign in securely.
- View only published circulars assigned to them (or explicitly configured for all students).
- View summaries, original circulars, deadlines and required documents.
- View personal checklist history and toggle completion until the effective deadline passes.

### Permission invariants
- Students cannot access administrator functions.
- Drafts are never visible to students.
- Uploading or processing never publishes automatically.
- Enforce permissions on the backend, not only in the UI.

## 5. Required end-to-end workflow
1. Admin signs in and uploads a circular.
2. Backend validates and stores the file safely.
3. PyMuPDF extracts embedded text from digital PDFs.
4. Scanned PDFs/images are processed with Tesseract OCR.
5. spaCy and Python regex/rules identify candidate branch, semester, section, eligibility, exclusions, documents, actions and dates.
6. Date processing distinguishes submission deadlines from issue dates, event dates and other dates using nearby wording/context.
7. Extracted text and relevant fields are sent to a pretrained generative AI model to draft a concise summary and actionable checklist.
8. Backend matches explicit eligibility criteria against sample student profiles stored in MySQL.
9. Admin reviews the original notice alongside extracted fields, AI summary/checklist, deadlines and suggested recipients.
10. Admin corrects errors, edits recipients, and saves as draft or explicitly publishes.
11. Only final approved recipients see the published circular on their student dashboard.

**Mandatory invariant:** AI output and recipient suggestions are drafts. No circular may be automatically published.

## 6. Functional requirements

### FR-01 Authentication
- Separate admin and student roles.
- Secure password hashing; never store plaintext passwords.
- Backend-enforced role-based access and protected sessions.

### FR-02 Upload and circular management
- Support digital PDF and scanned PDF/image inputs; plain text may be included.
- Validate type and size; sanitize display filenames and generate server-side storage names.
- Keep original uploaded document.
- Track processing and publication states (e.g. processing, draft, published, withdrawn).

### FR-03 Text extraction
- PyMuPDF for text-based PDFs.
- Tesseract OCR for scanned PDFs and images.
- Detect empty/low-text extraction and report errors; never silently report success.
- Preserve page/source evidence where practical.

### FR-04 Structured extraction
Candidate fields:
- Title/subject.
- Branch, semester/year, section.
- Eligibility conditions and exclusions.
- Required documents.
- Required actions.
- Candidate issue, event, registration and submission dates.
- Other important instructions.

Use regex and spaCy as complementary tools. Do not assume either can reliably interpret every complex condition. If date meaning is ambiguous, flag it for admin review rather than guessing. Keep source wording/evidence for important extracted values.

### FR-05 Generative AI
- Use a pretrained generative model through an API initially unless a local model is explicitly selected.
- Generate concise summaries and step-by-step checklists from circular content.
- Constrain the model to facts supported by the circular.
- Do not invent dates, eligibility, documents, fees, venues or actions.
- Preserve exact dates and conditions; flag missing/ambiguous details.
- Prefer structured JSON output and validate it before storage.
- Handle timeouts, rate limits, missing credentials and malformed output.
- Keep provider/model configurable and API keys in environment variables.
- Do not send student profile records or unnecessary personal data to the model. Recipient matching remains in the application backend.

### FR-06 Recipient matching
- Store sample student profiles with attributes such as identifier/USN, branch, semester and section.
- Match explicit criteria using backend/database logic.
- Show why recipients were suggested where practical.
- Allow admins to edit filters and manually add/remove recipients.
- Never publish to suggested recipients without admin approval.
- Use synthetic records for the prototype; real student data requires institutional authorization.

### FR-07 Admin review
Show, where practical:
- Original document and extracted text.
- Candidate structured fields and uncertainty warnings.
- Generated summary, checklist and deadlines.
- Suggested recipients and matching criteria.
Allow edits before saving or publishing.

### FR-08 Student dashboard
- Show only published circulars assigned to the logged-in student.
- Display title, publication date, summary, checklist, deadlines and original document.
- Count active published assignments and personal pending, completed and missed actions. Link to the archive and task filters. Show recent active notices and upcoming pending deadlines after filtering.
- Separate searchable active and archive views. Keep notices active through their final deadline in Asia/Kolkata, indefinitely when undated. Use the latest reviewed submission deadline, published action date or personal task due date. Exclude unverified, rejected, invalid and informational dates.
- Retain naturally expired assignments and original documents for selected recipients. Show the final deadline and personal progress as Completed (all), Partially Completed (some), Missed (none) or Informational (no tasks). Administrator withdrawal removes all student access.
- Use each task's own due date first, then the final deadline. Incomplete actions without a passed deadline are pending. Show overdue incomplete actions most recent first with days overdue. Lock expired actions and preserve completed records and timestamps. Progress is self-reported.
- Responsive on desktop and mobile browsers.

### FR-09 Notifications
Provide a recipient-scoped bell, unread total, assignment and revision links, upcoming seven-day reminders, due-today and missed actions. Stable event identifiers allow marking one or all current notifications read. Recalculate from authorized data using IST without external delivery.

### FR-10 Auditability
Audit review, dates, recipient changes, regeneration, publication, withdrawal, revisions and synthetic imports. Only editable, reviewed drafts with a title, summary, verified or rejected dates and selected recipients can receive explicit administrator approval. Reject duplicate publication. Regenerated wording needs fresh review. Offer a separate revision for a published source. Withdraw its predecessor in the successful publication transaction and preserve both records.

### Phase 3C functional requirements

- Preserve source evidence on edited actions and copy ordered checklist items with optional due dates to recipients. Administrators can correct classifications, reject dates or confirm inspected candidates together. Events and exams are informational.
- Store first observed opening, personal unread preference and bookmarks per assignment. Retain the decision explanation at publication, including manual exceptions. Apply recipient access to saved items, calendar, ICS and notifications. Support combined filters and return to the filtered list.
- Provide a monthly calendar and upcoming agenda with dated tasks, effective deadlines, exams and events. Distinguish missed and completed actions. Use local calendar dates and avoid duplicating a submission represented by tasks.
- Limit analytics and aggregate export to administrators. Define tracking coverage, opening counts, checklist denominators, current branch and semester groups and publication trends. Exclude informational assignments from checklist outcomes.
- Validate only synthetic CSV profiles, preview row errors and duplicates, require confirmation and import atomically without overwriting existing accounts.

### FR-11 Workspace presentation
- Offer light, dark and system appearance with local display preferences, keyboard navigation, reduced motion and responsive controls. Serve interface assets locally.
- Provide personal card/list browsing, deadline labels, checklist progress and readable locked history. Show successful task changes only after server confirmation.
- Give administrators a review queue, source comparison, explicit date verification, selection totals across filters and confirmation for regeneration, publication, archiving and deletion.
- Keep form names, CSRF, original file permissions and publication rules consistent across layouts.

## 7. Non-functional requirements
- Usable, responsive interfaces for admins and students.
- Graceful failure for OCR, NLP, AI and database errors.
- Modular maintainable code.
- Database integrity and appropriate access control.
- Label AI output as unverified until admin approval.
- Minimize personal data sent to external services.
- Use asynchronous processing only if processing duration warrants it; keep the initial design appropriately simple.

## 8. Agreed working stack
- Python + Flask backend.
- HTML, CSS, JavaScript frontend.
- MySQL database.
- PyMuPDF for digital PDF extraction.
- Tesseract OCR for scans/images.
- spaCy + Python regex/rules for structured extraction.
- Configurable pretrained generative AI provider for summaries/checklists.
- VS Code, Git and GitHub for development/version control.

Do not add React, Node, Docker, Redis, Celery, Kubernetes or other infrastructure without a concrete reason and project-owner approval.

## 9. Prototype data policy
- Use synthetic student profiles and sample circulars during development.
- Do not assume access to the college's live student database.
- Do not scrape or expose real student records.
- Clearly label demo data.
- Design so authorized institutional data can be integrated later.

## 10. Not required for initial prototype unless approved
- Native Android/iOS app.
- Automatic publication.
- Guaranteed perfect OCR/AI accuracy.
- Custom foundation-model training/fine-tuning.
- Direct integration with college student information systems.
- WhatsApp/SMS integration.
- Complex recommendation algorithms.
- Multi-college SaaS tenancy or production-scale infrastructure.

## 11. Core demonstration acceptance criteria
1. Admin can log in.
2. Admin can upload a digital PDF.
3. Text is extracted.
4. Candidate eligibility, actions, documents and dates are identified.
5. Generative AI drafts a summary and checklist grounded in the circular.
6. Matching suggests recipients from sample student profiles.
7. Admin can edit fields and recipients.
8. Admin can save a draft.
9. Admin explicitly publishes.
10. A matching student sees the published circular, summary, checklist and deadline.
11. A non-recipient cannot see it.
12. A scanned-document OCR path can be demonstrated or fails with a clear explanation.
13. Existing features continue working after changes.

## 12. Decisions to confirm; do not silently invent
- Exact AI provider/model and API access.
- API-only vs optional local model support.
- Upload size and allowed formats.
- Whether plain text entry is in first release.
- Admin account creation method and number of admins.
- Student login identifier.
- Checklist completion behavior.
- Hosting/deployment target.
- Published-circular editing and re-approval rules.

### Implemented prototype decisions
- Gemini and Groq are configurable. Disabling AI activates labelled mock mode. With AI enabled, missing credentials and provider failures are surfaced to the administrator.
- Email is the login identifier for the prototype. Seeded administrator and student accounts are development-only.
- PDF, PNG, JPG/JPEG and TXT are supported, with a configurable 10 MB default upload limit.
- Checklist progress is stored per student. In-app dashboards/tasks are the initial notification surface.
- Published circulars are immutable; an administrator archives the old notice and uploads/reviews a revision.
- MySQL is the target database. SQLite is a documented local-only demo fallback to make a clean classroom demonstration runnable without database credentials.

## 13. Product principles
- Admin approval before publication.
- AI is assistive, not authoritative.
- Never invent missing facts.
- Prefer transparent matching over opaque automation.
- Preserve existing features.
- Keep implementation understandable and demonstrable by student developers.
