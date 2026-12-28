# SmartCircular Phase 3D

Baseline a2323989a3bf29823af51fa09178e227e2355fd6 on feature/phase-2-demo, 68 tests passed on that checkpoint. Keep local README.md and app/templates/auth/login.html edits intact. No staging, commit, live AI or configured database use. Use .venv, isolated synthetic data and existing Phase 3C schema.

## Execution order
1. Freeze independent benchmark labels and run baseline.
2. Fix per-date evidence, classification, invalid dates and review persistence.
3. Correct academic rules, CGPA bounds, uncertainty and matching explanations.
4. Version draft changes and require reconfirmation after changes in eligibility.
5. Surface incomplete AI analysis and preserve reviewed corrections.
6. Exercise calendar, alerts, student scope and inheritance. Reduce redundant queries.
7. Run final benchmark, regression suite, browser and syntax checks. Document results and limitations.

## Checkpoints
Inspected brief, instructions, docs, Phase 3C handoff, routes, models, extraction, matching, AI and tests. Confirmed date precedence and paragraph-scoping errors, minimum-only parser and narrow semester grammar. No implementation changes yet.

1. scripts/{extraction_cases,evaluate_extraction}.py. Fixed 20 development and 10 evaluation notices and eight boundary profiles before editing extraction. Baseline via python -m scripts.evaluate_extraction --baseline (isolated Git Python files). Combined date TP/predicted/gold 28/28/36, classification 12/28, semester 19/30, branch 27/30, bounds 22/30, recipient 77/166/93, docs 14/15/14, actions 17/18/19, warm combined 6.50 ms.

2. app/services/information_extractor.py, app/routes/admin.py, app/templates/admin/review.html and tests/test_phase3d.py. Local context per date, Indian/ISO and wrapped dates. Invalid/uncertain candidates require correction or rejection. Issue dates remain source-only. 26 date and existing extraction/matching tests passed.

3. app/services/{academic,information_extractor,matching}.py, routes/{admin,student}.py, templates/admin/_criteria.html, templates/student/circular_detail.html, static/js/admin.js, tests/test_phase3d.py. Existing exclusions Text stores versioned rules and reads legacy plain text. Manual-only suggestions for missing/unsupported, inclusion/exclusion sets, strict and inclusive CGPA. 79 Phase 3D, UI and Phase 3C tests passed before concurrency changes. First working-tree benchmark 35/36 labels with sports trials left uncertain.

4. app/routes/admin.py, services/circular_service.py, templates/admin/{review,recipients}.html and static/js/admin.js. Draft forms carry latest circular audit ID checked under write lock. Version travels through independent date saves. Changed criteria preserve selected_stale rows until explicit per-view reconfirmation, with global comparison counts. Old workflow tests now supply versions and confirm changed selections (tests/test_phase3c.py, test_student_filters.py). All 20 related tests and two new stale/strict persistence tests passed.

5. app/ai/service.py, app/routes/admin.py and admin/review.html. Single bounded provider request with marked opening, middle and closing excerpts. Warning on long provider drafts including historical records. Mock retains comparisons. 11 AI tests passed using fakes including full-text deadline and failed retry. Clarified deadline inheritance in admin/_actions and student/_progress.

6. End-to-end upload → review → publication → student tests in tests/test_phase3d.py cover invalid/rejected dates, inherited task dates, two same-day events, December–January navigation, filters, ICS, completion, alerts, isolation, natural expiration and withdrawal. 24 calendar/progress/analytics tests passed. app/routes/{student,admin}.py and services/analytics.py reduce repeated queries. Synthetic 201 profiles/1,608 assignments, student listing 13→8 statements, tasks 12→7, admin dashboard 8→6. Analytics and recipient view avoid source SELECTs. Timings noisy, no general latency claim.

7a. Headless Edge on isolated faculty demo passed 1366px light and 360px dark. Independent date save, strict minimum change, stale selections and explicit reconfirmation, publication, student manual explanation, inherited deadline and agenda all passed. No overflow or captured browser errors. Harness outside Git under ../../Phase3D.

7b. Full .\.venv\Scripts\python.exe -m pytest -q --tb=short passed 135 tests in 12.31 s. Final benchmark on unchanged fixtures found 36/36 dates, 35 correct labels, 93/93 recipient pairs, 14/14 documents, 19/19 actions. Combined warm time 9.35 ms. Sports quota trials ambiguous. Verified 0 full-text selects across nine measured views with 201 profiles. No migration or configured data changes.

7c. Completed EXTRACTION_EVALUATION.md, ARCHITECTURE.md, CHANGELOG.md and DEVELOPMENT_PLAN.md. JavaScript syntax passed for admin.js, app.js and preferences.js. Reviewed changed files, git diff --check and untracked whitespace scan passed. README.md and app/templates/auth/login.html retain their original local changes. No changes staged, committed or pushed.

## Verification and limitations
The 68 earlier tests still run, with 67 new test cases. Legacy workflow fixtures supply current versions and explicitly reconfirm changed selections. No assertions removed. No schema migration, real provider calls, database writes to the configured installation or edits to historical notices. Long AI requests cover excerpts only. Synthetic performance checks used eight publications and 201 profiles, with 1,608 selected assignments. Statement counts for the admin dashboard went from 8 to 6 and for student listing and tasks from 13 and 12 to 8 and 7. Analytics retained 7 statements with narrower columns. Browser checks used Edge emulation. Physical devices, live MySQL concurrency and institutional accuracy remain unverified.

## Resume
Phase 3D complete. From the repository root use .\.venv\Scripts\python.exe -m flask --app run run --host 127.0.0.1 --port 5000 on the already migrated Phase 3C installation. Run .\.venv\Scripts\python.exe -m scripts.evaluate_extraction with or without --baseline. Keep existing local credentials unstaged. No next phase started.
