# SmartCircular — Development Plan

> Plan the whole product upfront, then implement in coherent milestones. Do not repeatedly rebuild the application from scratch.

## 1. Delivery strategy
1. Read `PROJECT_SPEC.md`, `ARCHITECTURE.md` and `AGENTS.md` before coding.
2. Confirm unresolved decisions before committing to providers, deployment or authentication details.
3. Create the shared application skeleton and conventions once.
4. Implement end-to-end slices connecting UI, backend and database.
5. Keep a working application after each milestone.
6. Use Git commits and regression tests to prevent feature loss.
7. Prefer focused patches over replacing whole files.

## 2. Milestones

### M0 — Decisions and setup
- Confirm AI provider/model and API access.
- Confirm database, demo users, authentication approach and deployment target.
- Confirm upload formats/size and first-release scope.
- Install Python, VS Code, Git and MySQL.
- Initialize Git and add `.gitignore`, `.env.example`, `requirements.txt`, README and project docs.
**Exit:** Clean setup documented; repository baseline committed.

### M1 — Application foundation
- Flask application factory/configuration.
- Shared base template, responsive styles and navigation.
- Admin/student page shells and route separation.
- Home/health route and error pages.
- Initial tests and run instructions.
**Exit:** Flask starts and core page shells render.

### M2 — Authentication and database
- Design MySQL schema and migrations/setup.
- Secure password hashing, login/logout and sessions.
- Enforce admin/student route permissions.
- Seed clearly synthetic demo accounts and student profiles.
- Test authentication and unauthorized access.
**Exit:** Both roles can log in; permissions work; sample data persists.

### M3 — Upload and extraction
- Admin upload UI.
- File type/size validation and safe storage.
- PyMuPDF digital PDF extraction.
- Detect image-only/low-text PDFs and route to OCR.
- Tesseract for scanned PDFs/images.
- Show original document, extracted text, status and errors.
**Exit:** Digital PDF and scanned/image examples work or fail with clear actionable errors.

### M4 — NLP and structured extraction
- Normalize extracted text.
- Implement spaCy and regex rules for branch, semester, section, eligibility, exclusions, documents and actions.
- Identify candidate dates and classify issue/event/deadline/uncertain using context.
- Preserve source evidence and warnings.
- Add tests for ambiguous dates and exclusions.
**Exit:** Predictable structured result; uncertain fields are flagged, not guessed.

### M5 — Generative AI
- Add provider abstraction and environment-based configuration.
- Write constrained prompts and request structured output.
- Validate JSON/schema and preserve exact dates/conditions.
- Handle timeout, rate limits, missing keys and malformed output.
- Keep original text and extracted fields available if AI fails.
- Test with a small manually reviewed circular set.
**Exit:** Summary/checklist drafts are grounded and editable; failures are graceful.

### M6 — Recipient matching and admin review
- Match explicit branch/semester/section criteria against sample profiles.
- Handle exclusions and ambiguity conservatively.
- Show suggested recipients and matching reasons.
- Allow admin to edit criteria and add/remove students.
- Build review interface with original, extracted fields, summary, checklist, dates and recipients.
- Implement save draft.
**Exit:** Admin can edit and save draft without publishing.

### M7 — Publication and student dashboard
- Add explicit publish action/status transition.
- Enforce approved recipient visibility.
- Display summary, original document, deadlines and checklist to students.
- Store checklist progress per student where included.
- Test recipient and non-recipient access.
**Exit:** Approved circular visible to intended students only.

### M8 — Integration and demonstration
- Test complete upload-to-dashboard workflow.
- Test digital and scanned documents, ambiguous dates, exclusions, OCR failures and AI failures.
- Review authorization, upload validation, secrets and data integrity.
- Improve responsive UI.
- Add synthetic demo data and repeatable demo script.
- Update documentation.
**Exit:** Repeatable end-to-end demonstration from a clean setup.

### Phase 3A — Student expiration and history (implemented)
- Added automatic student expiration, searchable archive, personal progress badges and locked checklist history.
- Added missed actions, linked dashboard totals and visibility checks covering withdrawn notices and direct task changes.
- Run `python -m pytest -q` for regressions and `python -m scripts.demo_phase3a` for the isolated demo. See README for the expected counts and walkthrough.
- Follow-up verification on MySQL and a physical phone remains useful before the next demonstration.

### Phase 3B — Workspace UI and accessibility (implemented)
- Rebuilt the public, student and administrator templates with shared appearance, responsive navigation, original local assets and reusable controls.
- Added student view preferences, review source comparison, independent date saves, upload feedback, filtered selection counts and confirmation dialogs.
- Added `tests/test_workspace_ui.py`. Exercised both themes with disposable data in headless Edge, including the 200-profile picker, document previews and student history.
- Next checks include physical Android and additional browser engines, especially embedded PDF support and accessibility with a screen reader.

### Phase 3C — Functional enhancements (implemented)

- Added review enforcement, verified date management, ordered actions, publication snapshots, revisions and guarded synthetic import.
- Added personal opening and saved states, filters, IST calendar and ICS, notifications, administrator analytics and aggregate CSV.
- See [the progress log](PHASE3C_PROGRESS.md) for actual verification, [the migration guide](migrations/README.md) for rollout and [the faculty demo](README.md#faculty-demonstration-phase-3c) for a disposable session.
- Remaining deployment checks include a backup rehearsal on the target database, live MySQL and physical device accessibility.

### Phase 3D — Extraction and review reliability (implemented)

- Date context, academic restrictions and strict bounds now feed deterministic review and matching. Draft versions protect edits, and changed eligibility requires selection review.
- Added offline benchmark fixtures, provider excerpt warnings and end-to-end schedule coverage. Run `python -m scripts.evaluate_extraction` and `python -m scripts.evaluate_extraction --baseline` from the project root.
- See [evaluation results](EXTRACTION_EVALUATION.md) and [phase checkpoints](PHASE3D_PROGRESS.md). No database migration is required for a Phase 3C installation.
- Further validation should use independently labelled and authorized de-identified notices, especially OCR tables, compound exclusions and nonstandard event labels. Verify concurrent sessions on the intended MySQL deployment.

### Optional M9 — Enhancements

Future work could include print layouts, PWA support and separately approved external delivery.

## 3. Regression checklist
- [ ] App starts.
- [ ] Admin login works.
- [ ] Student login works.
- [ ] Student cannot access admin routes.
- [ ] Admin upload works.
- [ ] Digital PDF extraction works.
- [ ] OCR works or fails clearly.
- [ ] NLP output follows schema.
- [ ] AI summary/checklist works or fails gracefully.
- [ ] Recipient suggestions use student profiles.
- [ ] Admin can edit summary/checklist/recipients.
- [ ] Draft remains unpublished.
- [ ] Publication requires explicit admin action.
- [ ] Assigned student sees circular.
- [ ] Non-recipient cannot see circular.
- [ ] Existing data/features survive updates.

## 4. Testing strategy
- Unit-test extraction, date classification, field extraction, AI schema validation and matching.
- Integration-test upload → extraction → AI → matching → admin review → publication.
- Test role authorization and recipient visibility.
- Mock AI responses in automated tests; do not require paid API calls for every test.
- Maintain a small manually reviewed sample set with expected fields, deadlines and actions.
- Check whether summaries preserve critical details and checklists omit/invent tasks.
- Record known limitations.

## 5. Git workflow
- Initialize Git before substantial coding; commit a working baseline.
- Use feature branches for substantial changes when practical.
- Commit after each working milestone.
- Never commit `.env`, API keys, passwords, private student data, uploaded confidential circulars, local DB dumps or virtual environments.
- Before large Codex changes, inspect `git status` and commit/stash existing work.
- Review `git diff` before accepting changes.
- Revert with Git if needed; do not blindly overwrite files.

Suggested commits:
- `chore: initialize Flask project`
- `feat: add role-based authentication`
- `feat: add circular upload and PDF extraction`
- `feat: add OCR processing`
- `feat: extract circular eligibility and deadlines`
- `feat: generate AI summaries and checklists`
- `feat: add recipient review and publication`
- `feat: add student circular dashboard`
- `test: cover end-to-end circular workflow`

## 6. Definition of done
A feature is complete only when it meets the relevant requirement, follows the architecture or has an approved documented change, validates input, handles errors, passes relevant tests, preserves existing behavior, has understandable user-facing behavior, and has updated documentation where appropriate.
