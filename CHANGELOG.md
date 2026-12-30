# Changelog

All notable implementation changes should be recorded here.

## Unreleased

- Added advisory signature presence checks, private preview crops and audited administrator decisions. Existing notices start unreviewed. Upgrade with `python -m flask --app run db upgrade -d migrations/phase3c`.

- Fixed OCR semester matching and reference-header dates, added individual date verification, browser preferences and clearer student import labels.

### Phase 3D — Extraction accuracy and review reliability
- Classified each date from nearby evidence. Added Indian and ISO formats, explicit examination dates and administrator resolution of invalid or uncertain dates.
- Added list, range and Roman semester parsing, branch aliases and exclusions, inclusive and strict CGPA limits, and warnings for unsupported eligibility. Missing or unsupported rules pause automatic suggestions.
- Preserved recipient choices across eligibility changes and required explicit reconfirmation. Added draft versions to prevent stale edits and publication from older tabs.
- Bounded long provider input to ordered excerpts in one prompt. Retained full deterministic analysis, visible warnings and saved corrections on failure.
- Clarified inherited task dates, reduced repeated student queries and avoided full notice text in list and reporting queries. Added an [offline synthetic evaluation](EXTRACTION_EVALUATION.md). No schema upgrade is needed beyond Phase 3C.


### Phase 3C — Review, student tools and reporting
- Enforced saved review, verified dates, selected recipients and explicit approval. Added per-action due dates, evidence-preserving edits, local excerpts on upload failure and protected revision publication.
- Added recipient opening history, personal unread and saved states, matching explanations, advanced filters, calendar and ICS, and in-app notifications.
- Added administrator analytics and aggregate export, synthetic CSV preview and import, a disposable faculty demo and regression tests.
- Missing application tables now produce an actionable HTTP 503 response with backup and migration instructions. No automatic upgrade runs.
- Existing installations require the [additive Phase 3C migration](migrations/README.md) before startup. Older opening history stays unknown.

### Phase 3B — Interface and workflow presentation
- Reworked the public landing and sign-in pages, administrator and student workspaces, and error screens.
- Added offline SVG assets, shared theme tokens, persistent display preferences, keyboard-accessible navigation, reduced motion and confirmation dialogs.
- Added relative student deadlines, progress displays and card/list switching while retaining archive and missed-action rules.
- Added the administrator review queue, file selection feedback, source comparison, independent date saves and live recipient counts. Kept existing protected Flask endpoints and schema.
- Added presentation regressions and corrected documentation for the existing AI mode settings.

### Phase 3A — Student expiration and missed actions
- Added an IST-based active list and searchable archive with personal completion badges and read-only history.
- Added effective task deadlines, missed actions, overdue counts, dashboard totals and links. Past-due toggles are rejected server-side.
- Applied selected-recipient and published-only checks to task reads and changes. Administrator archiving removes all student access.
- Added an isolated relative-date classroom demo and regression tests. No schema or data migration is required.

### Earlier work
- Added project-local pytest discovery configuration so the root `app` package is importable during test collection.
- Isolated test configuration from local Gemini settings so mock-AI tests never issue external API requests.
- Implemented the Flask app, secure roles and database models.
- Added upload/extraction, editable analysis, deterministic recipient review, explicit publication, audit logging and student task workflow.
- Added responsive premium admin/student interfaces, demo data and automated tests.
- Added initial product specification.
- Added proposed architecture and data-flow documentation.
- Added development milestones and regression checklist.
- Added Codex workspace instructions.
