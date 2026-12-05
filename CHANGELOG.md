# Changelog

All notable implementation changes should be recorded here.

The repository currently contains planning documentation only. No application features are implemented yet.

## Unreleased
- Added project-local pytest discovery configuration so the root `app` package is importable during test collection.
- Isolated test configuration from local Gemini settings so mock-AI tests never issue external API requests.
- Implemented the Flask app, secure roles and database models.
- Added upload/extraction, editable analysis, deterministic recipient review, explicit publication, audit logging and student task workflow.
- Added responsive premium admin/student interfaces, demo data and automated tests.
- Added initial product specification.
- Added proposed architecture and data-flow documentation.
- Added development milestones and regression checklist.
- Added Codex workspace instructions.
