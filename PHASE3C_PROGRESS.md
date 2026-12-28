# SmartCircular Phase 3C recovery log

Root D:\SmartCircular\SmartCircular_Codex_Docs\SmartCircular, feature/phase-2-demo. Phase 3A and 3B already present as unstaged and untracked work. Keep all of it. Do not commit, reset, switch branches, run seeds on user data or expose credentials. Original brief in attachment f89511b8-d3e9-4487-bfe0-61a58deac9e4/Pasted text.txt. Use the existing .venv Windows interpreter. Run tests against isolated synthetic data only. Temporary browser harness in ../../Phase3B uses Edge and a disposable app.

## Ordered implementation checklist
- [x] 0. Inspect docs, existing routes/services, templates, tests and Git state. Baseline .\.venv\Scripts\python.exe -m pytest -q passed 51 tests, 500 existing datetime deprecation warnings, 5.27 s.
- [x] 1. Require valid reviewed draft, selected recipients, explicit approval, immutable published/withdrawn state, regeneration checks and invalidation, safe duplicates and audits. Test direct requests.
- [x] 2. Manual, edit, reject and explicitly verify dates individually/in bulk. Classify event, exam and submission. Preserve IST. Structured action editor with stable IDs, evidence, ordering, optional dates and publication tests.
- [x] 3. Add minimal persistent engagement, notification receipt and revision schema. Verify additive migration on populated legacy and fresh SQLite, document MySQL and unknown histories.
- [x] 4. Personal first-open history, unread preference, dashboard, saved list/bookmarks, historical match explanations. Combined search, publication and deadline ranges, status, completion, sort, return state. Test isolation and withdrawals.
- [x] 5. Month and agenda, navigation, events, exams, deadline and task states, filters, authorized ICS. Bell and deduplicated in-app assignments, revisions, upcoming/today/missed, read one/all. Test visibility.
- [x] 6. Administrator analytics, readership coverage, student vs task denominators, branch, semester, trends, filters, accessible charts, aggregate CSV and tests.
- [x] 7. Duplicate hash links, deliberate revisions with fresh review/recipients and transactional replacement. Preserve history. Test lifecycle.
- [x] 8. Synthetic student CSV template, validated preview, duplicates and explicit atomic confirmation, secure credentials and audit. Test invalid rows and roles.
- [x] 9. Disposable demo with historical data, Edge desktop/mobile and theme checks. Full pytest, migration runbook, README/spec/architecture/development/changelog, diff review and report.

All stages must preserve authentication, recipient scoping, POST/CSRF, original file authorization, manual correction, offline assets, AI failure labels and existing IST history. No external API requests. Unchecked items remain outstanding unless noted below.

## Milestones
Initial file only. No migrations or implementation yet. Existing publication service accepts a summary as review, draft save recreates actions and loses dates, matching already stores reasons. Date edits and independent review form already exist. No Alembic versions in repo. Two legacy service success tests construct unreviewed fixtures.

1. app/routes/admin.py, app/services/circular_service.py, app/templates/admin/review.html, tests/{test_phase3c,test_publication,test_student_progress}.py. Strict service guard and conditional update plus draft write serialization, explicit submitter values, invalidated review on regeneration. Two success fixtures now set reviewed state, assertions unchanged. Publication + student + Phase 3C tests 24 passed. No schema changes yet.

2. app/routes/admin.py, services/circular_service.py, templates/admin/{review,_actions}.html, static/{js/admin.js,css/admin.css}, tests/test_phase3c.py. Per-action structured rows, explicit add/reject/verify, reviewed exam type, stable evidence, task dates. Phase 3C + workspace tests 8 passed. No migration applied.

3. app/models.py, migrations/phase3c/{alembic.ini,env.py,versions/phase3c_01.py}, tests/test_phase3c_migration.py. Three additive tables and dedicated version table. No legacy backfill, missing engagement means unknown. Isolated SQLite fresh and populated upgrades twice 2 passed. MySQL untested. No user DB upgrade. Command after backup: .\.venv\Scripts\python.exe -m flask --app run db upgrade -d migrations/phase3c.

4. app/routes/{student,admin}.py, services/{student_progress,circular_service}.py, templates/student/{dashboard,circulars,circular_detail}.html, static/css/app.css and tests/test_phase3c.py. Atomic first-observed timestamp on authorized detail GET, POST preferences, advanced filters, publication-time match snapshot and legacy reasons. Fixed transient eligibility save. 22 Phase 3A checks passed, then 3 Phase 3C tests passed after fix. No further schema changes.

5. app/services/{student_progress,schedule}.py, routes/student.py, templates/{base,student/{calendar,inbox}}.html, static/{icons.svg,css/student.css}, tests/test_phase3c.py. Reviewed calendar dates plus effective task entries, month/agenda filters, scoped ICS. Stable per-assignment reminders and POST receipts. Same-day submission represented by dated tasks. 26 Phase 3C + student tests passed.

6. app/services/analytics.py, routes/admin.py, templates/{base,admin/analytics}.html, tests/test_phase3c.py. Published or single historical reports, date/profile filters, counts, accessible progress bars and aggregate CSV. Legacy excluded from rate. 5 Phase 3C tests passed.

7. app/routes/admin.py, services/circular_service.py, templates/admin/{upload,review}.html, tests/test_phase3c.py. Explicit revisions allow same-source corrections, hash collision redirects otherwise. Conditional withdrawal and publication share one transaction. Protected linked records. Six Phase 3C tests passed.

8. app/services/student_import.py, routes/admin.py, templates/admin/{students,import}.html and tests/test_phase3c.py. Synthetic-only 200 row cap, template, signed 15-minute preview, duplicate recheck, per-account passwords and atomic audit. 7 feature tests passed.

9a. scripts/demo_phase3c.py, app/templates/base.html, tests/test_phase3c.py. Disposable SQLite demo with separate logins, 248 assignments, three months, exam and editable draft. Fixed retry after extraction failure in admin.py and order-sensitive action change detection in admin.js. 8 Phase 3C tests passed including demo CSRF smoke test.

9b. Edge checked 12 authenticated views at 1366, 360 and 320 px, light and dark, no horizontal document overflow or reported JS/network errors. Fixed narrow breadcrumbs and button sizing, restored reject control after editing, task anchors and criteria preservation. Files include app/static/{css/{app,student}.css,js/admin.js}, app/templates/{admin/{_criteria,review},student/{_progress,circulars,inbox}}.html, app/services/{matching,schedule}.py, app/routes/admin.py. Browser flow passed AJAX date save, action reorder, draft, suggested selection, confirmation and publication, student task, bookmark, unread filter and mark all. Disposable harness ../../Phase3C/{run.mjs,server.py,after/} outside Git.

9c. Recovered after quota interruption. All five new tests were already written, execution had not started. Invalid edits, date locks and historical openings with combined filters passed. Corrected two migration test assumptions about Flask-Migrate exit codes and Alembic output capture. Both now pass individually, including actual Flask CLI upgrade/current against disposable file SQLite with persisted phase3c_01. Incompatible synthetic baseline was refused without losing its record. Tests in tests/test_phase3c{,_migration}.py. Additional review validations, older assignment labels and saved-view link in routes/admin.py, services/{analytics,circular_service,schedule}.py and templates/student/circular_detail.html.

9d. Connected the existing local excerpt fallback in app/routes/admin.py for initial provider failures only. Reviewed regeneration failure retains saved text and review. New provider outage test and demo test in tests/test_phase3c.py passed (2). Adjusted scripts/demo_phase3c.py to keep three distinct calendar months at month boundaries and provide a recent assignment.

9e. Updated README.md, migrations/README.md, PROJECT_SPEC.md, ARCHITECTURE.md, DEVELOPMENT_PLAN.md and CHANGELOG.md with demo, responsibilities, limitations, setup and backup-first migration instructions. No seeds or changes to configured data.

9f. Full .\.venv\Scripts\python.exe -m pytest -q passed 67 tests in 11.28 s with 1,500 utcnow deprecation warnings. Git diff review and git diff --check passed. Untracked whitespace scan clean. node --check passed for app.js and admin.js.

9g. Final pass on app/models.py, app/routes/{admin,student}.py, app/services/circular_service.py and tests/test_phase3c{,_migration}.py. Replaced deprecated utcnow calls with an explicit UTC helper preserving existing naive storage. HEAD no longer records first opening. MySQL DDL compiles with SQLAlchemy's mock engine. Final .\.venv\Scripts\python.exe -m pytest -q --tb=short completed with 68 passed in 12.06 s and no warnings. All planned application stages complete.

## Handoff
The milestone entries above list the Phase 3C files, including additions outside the tracked diff. Preserve untracked files. The browser harness lives outside the repository, the repeatable application demo is scripts/demo_phase3c.py. No external AI calls, configured DB changes, commits or pushes. Browser checks used desktop Edge with emulated widths. Other engines and physical devices were not exercised. Full legacy opening history is unknowable. Profile groups use current values, matching checks branch, semester and CGPA, and other source restrictions require review. Large deployments should measure in-memory reports. SQLite migrations verified, live MySQL remains untested.

Post-implementation maintenance, 2026-12-28. Owner authorized the local SQLite upgrade only after backup and rehearsal. Verified run.app engine and SQLite database_list point to instance/smartcircular.db. Backed up via SQLite online backup API and copied uploads outside the repository. Compared all rows and original file hashes. Before report in the timestamped backup folder. Added a lazy request-time missing-table check to app/__init__.py with tests/test_phase3c_migration.py. Three focused tests passed. Migration on restored data succeeded. Corrected a route test assumption after confirming #8 was already published. Full rehearsal passed all 26 pages, authorization checks, disposable-only opening, preferences and alert writes. Confirmed #2 and #3 are drafts.

Local migration completed on 2026-12-28. Verified backup D:\SmartCircular\Backups\20261228-095625 contains smartcircular.db, uploads and before.json, rehearsal.json and after.json reports. Applied the documented Flask-Migrate upgrade after the rehearsal and verified phase3c_01 (head). All model tables, column types, nullability, indexes, primary keys, unique and foreign key constraints matched. Integrity and foreign key checks passed. Compared all original rows including password hashes, existing DDL and every upload against the backup before and after route verification.

Original counts unchanged. 201 users, 200 profiles, 7 circulars (5 published and 2 pending review), 285 recipient records (115 selected), 200 tasks (2 completed), 10 actions, 11 deadlines, 12 document requirements, 7 eligibility rows and 106 audit logs. Three new application tables initially empty and one version row. No document references missing. The configured SQLite upgrade supersedes the earlier pre-deployment status above.

Launched regular run.app on port 5000 under SQLite query_only protection. HTTP health, login and authorization redirects passed. Authenticated Flask client verified 15 administrator and 11 student endpoints including all three reported failures plus role restrictions. Stopped the verification server. Only the disposable copy received test activity. Full regression suite passed 68 tests in 11.42 s. Updated migrations/README.md and CHANGELOG.md.

## Resume
Migration and verification complete for the existing local development database. Start normally with .\.venv\Scripts\python.exe -m flask --app run run --host 127.0.0.1 --port 5000. No further upgrade or seeding required on this target. Retain the verified backup securely.
