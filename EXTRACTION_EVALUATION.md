# Phase 3D synthetic extraction evaluation

## Reproduction

From the repository root, after installing the existing project dependencies, run in PowerShell

```powershell
.\.venv\Scripts\python.exe -m scripts.evaluate_extraction --baseline
.\.venv\Scripts\python.exe -m scripts.evaluate_extraction
.\.venv\Scripts\python.exe -m pytest -q
```

The baseline command requires local Git object `a2323989a3bf29823af51fa09178e227e2355fd6`. It reads that commit's tracked Python modules into a temporary directory and imports them in a fresh interpreter. Both commands use the same local fixture and scorer files. They construct unsaved model objects without creating an application, opening the configured database, uploading documents or requesting AI analysis. No checkout or network access is needed.

## Corpus and scoring

`scripts/extraction_cases.py` defines 30 fictional Indian engineering college notices and eight profiles with separate expected recipient identifiers. The profiles include missing CGPA and equal, above and below boundary values. Labels were fixed before changing extraction. Twenty examples form the development set and ten form a separate evaluation set. Both were visible to the developer, so these are regression measurements with no claim of a blind independent trial.

The examples cover aid, exams, internal assessments, placements, internships, NSS, projects, fee payments, festivals, workshops and general notices. They include old references, mixed dates, invalid days, wrapped numbers, ambiguous eligibility, exclusions and a leap day. Input is text. OCR quality, actual PDF reading, AI summarization and administrator judgment are outside these metrics.

- Precision is correct predictions divided by all predictions. Recall is correct predictions divided by all expected items. F1 is twice the correct count divided by the sum of predicted and expected counts. The scorer sums counts across notices before dividing. An empty denominator scores zero.
- Date detection compares multisets of valid ISO days within each notice. Invalid days have no valid gold date. Classification counts exact day and type pairs divided by correctly detected dates. Missed dates affect detection recall. The four operational labels are issue, submission, exam and event, plus uncertain. Application and registration cutoffs use submission. Interviews, presentations and document verification use event.
- Branch and semester scores are the fraction of notices whose complete inclusion sets match, including empty sets. CGPA requires exact bounds and comparison operators. Exclusions and missing or unsupported criteria affect the separate recipient score. Cases without any target are included, so empty labels can raise exact-match scores.
- Matching compares notice–profile pairs before human overrides. Unsupported or missing eligibility has no positive labels. Explicit unrestricted notices include all profiles. The baseline adapter supplies only fields the original extractor supported.
- Documents use canonical item labels. Actions use the exact extracted source unit after the extractor's own whitespace normalization. Both use per-notice multiset overlap. A changed sentence boundary can count as a miss even if the meaning survives.
- Timing uses a monotonic clock around extraction, eligibility construction and deterministic matching. It excludes imports, initial fixture construction, printing and score computation. The combined pass follows the two separate passes and benefits from warmed caches. These are individual local runs, not a throughput guarantee.

## Combined results

The values in each triplet are precision, recall and F1, in percent. Counts are correct / predicted / expected.

| Task | Baseline counts | Baseline P / R / F1 | Phase 3D counts | Phase 3D P / R / F1 |
|---|---|---|---|---|
| Valid dates | 28 / 28 / 36 | 100 / 77.78 / 87.50 | 36 / 36 / 36 | 100 / 100 / 100 |
| Recipients | 77 / 166 / 93 | 46.39 / 82.80 / 59.46 | 93 / 93 / 93 | 100 / 100 / 100 |
| Documents | 14 / 15 / 14 | 93.33 / 100 / 96.55 | 14 / 14 / 14 | 100 / 100 / 100 |
| Actions | 17 / 18 / 19 | 94.44 / 89.47 / 91.89 | 19 / 19 / 19 | 100 / 100 / 100 |

| Measure | Baseline | Phase 3D |
|---|---|---|
| Date classification | 12/28 (42.86%) | 35/36 (97.22%) |
| Branch inclusion | 27/30 (90%) | 30/30 (100%) |
| Semester inclusion | 19/30 (63.33%) | 30/30 (100%) |
| CGPA interpretation | 22/30 (73.33%) | 30/30 (100%) |
| Combined processing time | 6.50 ms | 9.35 ms |

## Split results

| Split and version | Dates F1 | Classification | Recipients F1 | Documents F1 | Actions F1 | Branch / semester / CGPA correct | Time |
|---|---|---|---|---|---|---|---|
| Development, baseline | 85% | 7/17 | 60.12% | 100% | 92.86% | 18 / 11 / 15 of 20 | 9.94 ms |
| Development, 3D | 100% | 23/23 | 100% | 100% | 100% | 20 / 20 / 20 of 20 | 14.47 ms |
| Evaluation, baseline | 91.67% | 5/11 | 58.33% | 90.91% | 88.89% | 9 / 8 / 7 of 10 | 2.69 ms |
| Evaluation, 3D | 100% | 12/13 | 100% | 100% | 100% | 10 / 10 / 10 of 10 | 3.51 ms |

## Errors and limitations

The remaining evaluation miss is **Sports quota**. The extractor detected 4 August 2028 in “Selection trials on 4 August 2028” but left it uncertain instead of assigning the expected event label. The administrator must classify or reject it. The benchmark prints mismatches by case and field. The unclear schedule, invalid February date, backlog rule, final-year restriction and sports prerequisites intentionally test abstention.

The richer rules increased processing time on this small corpus. Perfect set scores here do not establish institutional accuracy. Document aliases and action cues are limited. Mixed exclusions, department letterheads, relative dates, regional languages, unconventional OCR and multi-column ordering need broader testing. Before deployment, evaluate a separate independently annotated, authorized and de-identified sample. Report abstentions, missed deadlines and unintended recipients separately.
