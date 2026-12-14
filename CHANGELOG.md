# Changelog

All notable implementation changes should be recorded here.

The repository currently contains planning documentation only. No application features are implemented yet.

## Unreleased
- Moved Gemini summary/checklist generation out of the upload transaction. Upload now extracts and saves the draft first; administrators explicitly generate or regenerate the AI-assisted wording from the review workspace. This avoids holding SQLite write locks during external API calls and shortens upload response time.
- Added a SQLite connection busy timeout for more reliable local demo operation when requests briefly overlap.
- Optimized scanned-PDF OCR rendering and Tesseract page segmentation for standard single-column circular notices.
- Added project-local pytest discovery configuration so the root `app` package is importable during test collection.
- Isolated test configuration from local Gemini settings so mock-AI tests never issue external API requests.
- Implemented the Flask app, secure roles and database models.
- Added upload/extraction, editable analysis, deterministic recipient review, explicit publication, audit logging and student task workflow.
- Added responsive premium admin/student interfaces, demo data and automated tests.
- Added initial product specification.
- Added proposed architecture and data-flow documentation.
- Added development milestones and regression checklist.
- Added Codex workspace instructions.
