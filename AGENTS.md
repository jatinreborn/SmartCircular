# AGENTS.md — Instructions for Codex

These instructions apply to all work in this SmartCircular workspace.

## 1. Read context first
Before planning or changing code, read:
- `PROJECT_SPEC.md`
- `ARCHITECTURE.md`
- `DEVELOPMENT_PLAN.md`
- `README.md` if present
- Relevant source files, tests and `CHANGELOG.md`

`PROJECT_SPEC.md` is the product requirements source of truth. `ARCHITECTURE.md` is the technical design reference. If they conflict, identify the conflict and ask; do not silently invent a resolution.

## 2. Product summary
SmartCircular is a responsive college web application with:
- Admin and student roles.
- Circular upload and management.
- PyMuPDF digital PDF extraction and Tesseract OCR.
- spaCy + regex/rules for structured extraction.
- Generative AI summaries and checklists.
- Student-profile recipient suggestions.
- Mandatory admin review/approval before publication.
- Student dashboard for assigned circulars, tasks and deadlines.

## 3. Non-negotiable rules
1. Never publish automatically. Require explicit admin action.
2. Never expose drafts to students.
3. Enforce role and recipient permissions on the backend.
4. Never invent facts from a circular. Unsupported or ambiguous details must be flagged.
5. Do not use the LLM to select database recipients. Matching is application logic.
6. Do not send student profile records or unnecessary personal data to external AI.
7. Never commit API keys, passwords, `.env`, private student data or confidential uploads.
8. Do not remove existing features or change behavior without explicit approval.
9. Prefer focused patches; do not replace whole files unnecessarily.
10. Never claim tests passed unless they were actually run and passed.

## 4. Change protocol
Before substantial changes:
1. Inspect repository and `git status`.
2. Identify relevant requirements and existing implementation.
3. Summarize proposed changes and files affected.
4. Identify regression risks.
5. Ask if requirements conflict or an important decision is ambiguous.

After changes:
1. Review the diff.
2. Run relevant tests/checks and report actual results.
3. Fix regressions caused by the change.
4. List changed files.
5. Update `CHANGELOG.md` and relevant documentation for meaningful changes.
6. State untested behavior and remaining limitations.

For small, clear tasks, proceed without needless approval pauses while preserving these rules.

## 5. Discussion-only mode
If the user asks to discuss, explain, plan, or review only—or says not to modify files—do not edit files or run destructive commands. Distinguish recommendations from approved decisions. Do not turn every discussion into implementation.

## 6. Coding standards
- Backend: Python + Flask.
- Frontend: HTML, CSS and vanilla JavaScript unless another framework is approved.
- Database: MySQL.
- Keep modules focused; avoid monolithic files.
- Use clear naming, useful type hints and docstrings for non-obvious logic.
- Separate configuration from business logic.
- Read secrets from environment variables.
- Validate all user inputs and uploaded files.
- Use parameterized database access or an ORM.
- Use transactions for multi-step operations requiring consistency.
- Avoid unnecessary dependencies and infrastructure.

## 7. AI integration
- Keep provider calls behind a small service/provider interface.
- Keep model name/configuration outside business logic.
- Keep keys in environment variables.
- Prompt the model to use only circular evidence, preserve dates, avoid inference and return uncertainties.
- Validate structured output before storage.
- Treat model output as untrusted until reviewed.
- Handle timeout, rate limit, malformed JSON and missing credentials.
- Mock AI in ordinary unit tests.
- Do not log secrets or unnecessary personal data.

## 8. Document processing
- PyMuPDF for text-based PDFs; Tesseract for scanned PDFs/images.
- Detect empty/low-text PDFs and route to OCR where appropriate.
- Empty extraction is not success.
- Preserve useful source evidence.
- Distinguish issue dates, event dates, registration dates and submission deadlines.
- Flag uncertain classifications.

## 9. Matching
- Match explicit criteria such as branch, semester and section against profile attributes.
- Apply exclusions explicitly.
- For ambiguous criteria, warn and avoid broad unintended distribution.
- Explain suggested matches where practical.
- Keep suggestions logically distinct from approved recipients.
- Admin edits determine final publication recipients.

## 10. Security
- Use secure password hashing.
- Enforce authorization in backend routes/services.
- Protect state-changing forms with CSRF protection where applicable.
- Validate upload type/size; sanitize display filenames; generate storage names server-side.
- Do not use user filenames as filesystem paths.
- Restrict document downloads by authorization.
- Use secure session settings appropriate to deployment.
- Keep secrets and runtime uploads out of version control.

## 11. Database safety
- Never drop/reset/overwrite a database containing user data without explicit approval.
- Prefer additive, reversible migrations.
- Preserve existing records.
- Explain destructive migrations before running them.
- Make seed scripts safe to rerun or clearly document reset behavior.

## 12. Frontend
- Responsive desktop/mobile browser UI.
- Separate admin and student navigation.
- Provide loading, empty, success and error states.
- Show processing status to admins.
- Label AI output unverified until admin approval.
- Use accessible labels, buttons and form validation.

## 13. Avoid failure patterns
- Do not rebuild the application from scratch for each feature.
- Do not remove/rename routes, database fields, templates or CSS classes without checking dependencies.
- Do not replace working features with placeholders.
- Do not duplicate services.
- Do not fake success after backend failure.
- Do not hardcode local machine paths or secrets.
- Do not claim production readiness based on a local run alone.

## 14. Completion report
When finishing a task, respond with:

### Implemented
What changed and why.

### Files changed
List paths.

### Verification
Commands/tests run and actual results.

### Remaining issues
Known limitations, untested paths or decisions needed.

### Next logical step
One recommended action.

## 15. Priority when instructions conflict
1. Latest explicit project-owner instruction.
2. `PROJECT_SPEC.md` for product behavior.
3. `ARCHITECTURE.md` for technical design.
4. `DEVELOPMENT_PLAN.md` for sequencing.
5. Existing code and tests, unless they conflict with an approved requirement.

If high-priority sources conflict, stop and ask. Do not silently remove functionality to resolve it.
