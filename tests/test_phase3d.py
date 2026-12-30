from datetime import date
from io import BytesIO

import pytest

from app.extensions import db
from app.models import Circular, CircularEligibility, StudentProfile, User
from app.services.information_extractor import extract_candidates
from app.services.matching import suggest_recipients


@pytest.mark.parametrize("label,kind", [
    ("Last date", "submission_deadline"), ("Due date", "submission_deadline"),
    ("Last date for submission", "submission_deadline"), ("Last date to apply", "submission_deadline"),
    ("Apply before", "submission_deadline"), ("Apply on or before", "submission_deadline"),
    ("Registration closes", "submission_deadline"), ("Applications are invited until", "submission_deadline"),
    ("Submit by", "submission_deadline"), ("Exam date", "exam_date"),
    ("Examination scheduled on", "exam_date"), ("Event date", "event_date"),
    ("Interview scheduled for", "event_date"), ("Programme will be conducted on", "event_date"),
    ("Presentation date", "event_date"), ("Document verification on", "event_date"),
    ("Circular dated", "issue_date"), ("Notification issued on", "issue_date"),
    ("Provisional information", "uncertain"),
])
def test_specific_dates(label, kind):
    for token in ("15/01/2027", "15-01-2027", "15.01.2027", "15 January 2027",
                  "15th January 2027", "January 15, 2027", "15 Jan 2027", "2027-01-15", "15 / 01 / 2027"):
        item, = extract_candidates(f"{label}:\n {token}").dates
        assert (item.kind, item.value) == (kind, date(2027, 1, 15))
        assert token in item.source_text and label in item.source_text


def test_independent_context_and_invalid_day():
    text = ("Circular dated 15 Dec 2026, apply by 2 Jan 2027 and interview scheduled for 15 Jan 2027. "
            "Exam date: 16 Jan 2027; last date: 29 Feb 2027.")
    items = extract_candidates(text).dates
    assert [d.kind for d in items] == ["issue_date", "submission_deadline", "event_date", "exam_date", "uncertain"]
    assert items[-1].value is None and "29 Feb" in items[-1].source_text



@pytest.mark.parametrize("text,low,high,gt,lt", [
    ("Minimum CGPA 7.5", 7.5, None, False, False),
    ("Maximum CGPA 7.5", None, 7.5, False, False),
    ("CGPA of at least 7.5", 7.5, None, False, False),
    ("CGPA not less than 7.5", 7.5, None, False, False),
    ("CGPA not exceeding 8", None, 8, False, False),
    ("CGPA below 8", None, 8, False, True),
    ("CGPA above 7", 7, None, True, False),
    ("CGPA greater than 7.5", 7.5, None, True, False),
    ("CGPA less than 8.5", None, 8.5, False, True),
    ("CGPA between 6.5 and 8.5", 6.5, 8.5, False, False),
    ("CGPA >= 7.5", 7.5, None, False, False),
    ("CGPA <= 8.5", None, 8.5, False, False),
    ("CGPA > 7.5", 7.5, None, True, False),
    ("CGPA < 8", None, 8, False, True),
    ("CGPA ≥ 7.5 and CGPA ≤ 8", 7.5, 8, False, False),
])
def test_grade_boundaries(text, low, high, gt, lt):
    from app.services.matching import candidate_eligibility
    r = extract_candidates(text)
    assert (r.minimum_cgpa, r.maximum_cgpa, r.minimum_exclusive, r.maximum_exclusive) == (low, high, gt, lt)
    for value in (None, 6.49, 6.5, 7, 7.5, 7.51, 8, 8.5, 8.51):
        s = StudentProfile(branch="CSE", semester=5, cgpa=value)
        match, = suggest_recipients(candidate_eligibility(r), [s])
        assert match.eligible == (value is not None
            and (low is None or value > low or (not gt and value == low))
            and (high is None or value < high or (not lt and value == high)))


@pytest.mark.parametrize("text,expected", [
    ("5th semester", [5]), ("5th and 6th semesters", [5, 6]), ("Semester 5", [5]),
    ("Sem 5", [5]), ("Semesters 5 to 8", [5, 6, 7, 8]), ("Semester 5-8", [5, 6, 7, 8]),
    ("Semesters 3, 5 and 7", [3, 5, 7]), ("Students of semester 6 and 8", [6, 8]),
    ("V semester", [5]), ("VI semester", [6]), ("VII and VIII semester", [7, 8]),
    ("3rd, 5th and 7th semester students", [3, 5, 7]), ("Block V, room VII", []),
])
def test_semesters(text, expected):
    assert extract_candidates(text).semesters == expected


@pytest.mark.parametrize("condition", [
    "Eligible semesters: 5, 6 and 7", "Sem.\nV / VI / VII", "fifth through seventh semesters",
    "5 th, 6 th & 7 th sem esters", "Semester(s): V, V I and V I I", "Semesters are V to VII",
])
def test_ocr_semesters_and_supporting_documents(condition):
    from app.services.matching import candidate_eligibility
    result = extract_candidates(
        f"Eligible branches: CSE, AIDS and AIML. {condition}. Minimum CGPA: 7.00. "
        "Maximum CGPA: 9.50. Latest available semester marks card. Attach 3rd semester transcript.")
    assert result.semesters == [5, 6, 7] and result.eligibility_state == "restricted"
    profiles = [StudentProfile(branch=b, semester=s, cgpa=g) for b, s, g in [
        ("CSE", 5, 7), ("AIDS", 6, 8), ("AIML", 7, 9.5), ("ECE", 5, 8),
        ("CSE", 4, 8), ("CSE", 5, 6.9), ("CSE", 5, 9.6), ("CSE", 5, None)]]
    assert [m.eligible for m in suggest_recipients(candidate_eligibility(result), profiles)] == [True]*3 + [False]*5


def test_semester_warning_recovery_and_correction(staff):
    from app.services.matching import rules_for, store_rules
    c = upload(staff, "CSE semesters 5 and 6. Excluding semester 7. Attach latest semester marks card.")
    rules = rules_for(c.eligibility)
    rules.update(state="unsupported", warnings=["Unrecognized semester condition."])
    store_rules(c.eligibility, rules)
    db.session.commit()
    assert "1 eligible suggestions" in staff.get(BASE+"/recipients").text
    assert "data-select-suggested disabled" in staff.get(BASE+"/recipients?branch=ECE").text
    submit(staff, "/review", dict(REVIEW, semesters="6"))
    assert "0 eligible suggestions" in staff.get(BASE+"/recipients").text
    assert rules_for(c.eligibility)["excluded_semesters"] == [7]


def test_unsolved_semester_requires_correction(staff):
    c = upload(staff, "CSE students. Eligible semester: unclear. Excluding ECE.")
    assert "Manual selection required" in staff.get(BASE+"/recipients").text
    submit(staff, "/review", dict(REVIEW, semesters="5"))
    assert "1 eligible suggestions" in staff.get(BASE+"/recipients").text
    assert suggest_recipients(c.eligibility, [StudentProfile(branch="ECE", semester=5)])[0].reason.startswith("Branch or semester explicitly excluded")


def test_header_and_verification_workflow(staff):
    from app.services.student_progress import classify
    c = upload(staff, "Ref: SMVITM/DEMO/SG/2027/014 Date: 08 January 2027\n"
               "Eligible CSE semester 5 students. Provisional: 12 January 2027.")
    header, unknown = c.deadlines
    assert header.deadline_type == "issue_date" and unknown.deadline_type == "uncertain"
    header.deadline_type = "uncertain"  # Existing OCR draft
    db.session.commit()
    page = staff.get(BASE+"/review").text
    assert 'value="issue_date" selected' in page and 'form="date-' in page
    assert page.index("Verify all dates") < page.index("Edit date</summary>")
    submit(staff, "/review", dict(REVIEW, semesters="5"))
    submit(staff, "/recipients", {"student_ids":"1"})
    submit(staff, "/dates", {"operation":"verify"})
    submit(staff, "/publish", {"approve":"yes"})
    assert not c.published_at
    submit(staff, f"/deadlines/{unknown.id}", {"deadline_type":"event_date", "deadline_date":"2027-01-12"})
    submit(staff, "/dates", {"operation":"verify"})
    assert header.deadline_type == "issue_date" and header.verification_status == "reviewed"
    submit(staff, "/publish", {"approve":"yes"})
    assert c.published_at and not classify(c, c.recipients[0], [], date(2027,2,1)).expired


def test_directory_preferences_and_import_controls(staff):
    settings = staff.get("/admin/settings").text
    for key in ("theme", "records", "motion", "layout", "rail"):
        assert f'data-pref="{key}"' in settings
    for i in range(10):
        user = User(email=f"sample{i}@example.invalid", role="student", password_hash="unused")
        db.session.add(StudentProfile(user=user, branch="ECE", full_name="Sample", semester=4,
                                      usn=f"DEMO{i}", academic_year="2027"))
    db.session.commit()
    staff.set_cookie("sc-records", "10")
    html = staff.get("/admin/students").text
    assert "Showing 10 of 12" in html and "Import students" in html
    staff.set_cookie("sc-records", "999999")
    assert "Showing 12 of 12" in staff.get("/admin/students").text
    html = staff.get("/admin/students/import").text
    assert "Upload CSV" in html and "Preview records" in html and "Demonstration data only" in html


@pytest.mark.parametrize("text", [
    "Final-year students only", "No active backlogs", "CGPA between 8 and 6", "CGPA > 10",
    "CGPA <= -1", "CGPA 7.5%", "Minimum marks 7.5", "Attendance 75%", "Only XYZ students",
    "CGPA 8", "Semester 9", "CGPA > 8 and CGPA <= 8",
])
def test_unsupported_rules_do_not_suggest_everyone(text):
    from app.services.matching import candidate_eligibility
    r = extract_candidates(text)
    assert r.eligibility_state == "unsupported" and r.warnings
    s = StudentProfile(branch="CSE", semester=5, cgpa=8)
    assert not suggest_recipients(candidate_eligibility(r), [s])[0].eligible


def test_exclusion_is_not_inclusion():
    from app.services.matching import candidate_eligibility
    people = [StudentProfile(branch=b, semester=s) for b, s in [("CSE", 5), ("ECE", 6), ("ISE", 5)]]
    for text, expected in [("All branches except CSE", [False, True, True]),
                           ("Only ECE and ISE students", [False, True, True]),
                           ("All branches excluding semester 5", [False, True, False]),
                           ("All students", [True]*3), ("Office timings", [False]*3)]:
        criteria = candidate_eligibility(extract_candidates(text))
        assert [m.eligible for m in suggest_recipients(criteria, people)] == expected



BASE = "/admin/circulars/1"
REVIEW = {"title": "Review", "summary": "Checked", "branches": "CSE"}


def as_user(client, uid):
    from flask import g
    g.pop("_login_user", None)
    with client.session_transaction() as session:
        session.clear()
        session["_user_id"] = str(uid)


@pytest.fixture
def staff(client):
    admin = User(email="admin@example.invalid", role="admin", password_hash="unused")
    db.session.add(admin)
    for branch in ("CSE", "ECE"):
        user = User(email=branch+"@example.invalid", role="student", password_hash="unused")
        db.session.add(StudentProfile(user=user, branch=branch, full_name=branch,
                                     cgpa=7.5, semester=5, usn=branch, academic_year="2027"))
    db.session.commit()
    as_user(client, admin.id)
    return client


def upload(client, text):
    result = client.post("/admin/circulars/upload", data={"document": (BytesIO(text.encode()), "notice.txt")})
    assert result.status_code == 302
    return Circular.query.one()


def version(client, page="/review"):
    import re
    return re.search('name="draft_version" value="([^"]+)"', client.get(BASE+page).text)[1]


def submit(client, path, data, token=None):
    token = token or version(client)
    return client.post(BASE+path, data={"draft_version":token, **data})


@pytest.mark.parametrize("decision", ["present", "absent", "unclear", None, "failure"])
def test_signature_review_workflow(staff, monkeypatch, decision):
    import pymupdf
    from app.models import AuditLog
    from app.services import signatures

    def fail(*args):
        raise RuntimeError("Unable to render page")

    if decision == "failure":
        monkeypatch.setattr(signatures, "_pdf", fail)
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        page.insert_text((40, 70), "A research workshop for computer science students.")
        page.insert_text((380, 700), "Principal")
        page.draw_polyline([(330, 670), (356, 632), (362, 671), (390, 640),
                            (382, 672), (417, 646), (432, 666), (465, 650)], width=2)
        data = {"document": (BytesIO(pdf.tobytes()), "workshop.pdf")}
    assert staff.post("/admin/circulars/upload", data=data).status_code == 302
    circular = Circular.query.one()
    review = staff.get(BASE + "/review").text
    assert "Signature Verification" in review and "Unreviewed" in review
    preview = BASE + "/signature-preview"
    if decision == "failure":
        assert signatures.MANUAL in review and staff.get(preview).status_code == 404
        decision = None
    else:
        assert signatures.LIKELY in review and "Principal" in review
        response = staff.get(preview)
        assert response.mimetype == "image/jpeg" and response.cache_control.no_store
    submit(staff, "/review", dict(REVIEW, signature_decision=decision or ""))
    assert circular.signature.decision == decision and not circular.published_at
    logs = AuditLog.query.filter_by(action="signature_reviewed").all()
    assert [(row.user_id, row.entity_id, row.details) for row in logs] == (
        [(1, circular.id, decision)] if decision else [])
    submit(staff, "/recipients", {"student_ids": "1"})
    submit(staff, "/publish", {"approve": "yes"})
    assert circular.published_at
    as_user(staff, 2)
    assert staff.get(preview).status_code == 403
    detail = staff.get("/student/circulars/1")
    assert detail.status_code == 200 and signatures.LIKELY not in detail.text
    assert ("Admin reviewed" in detail.text) == bool(decision)
    if decision:
        assert f"Signature {decision}" in detail.text


def test_stale_review_and_filtered_reconfirmation(staff):
    c = upload(staff, "Research awards for CSE students.")
    submit(staff, "/review", REVIEW)
    submit(staff, "/recipients", {"student_ids":"1"})
    old = version(staff)
    assert old == version(staff, "/recipients")
    submit(staff, "/review", {**REVIEW, "branches":"ECE"})
    current = version(staff)
    assert old != current and c.recipients[0].matching_status == "selected_stale"
    html = staff.get(BASE+"/recipients?branch=ECE").text
    assert "1 selected outside suggestions" in html and "1 eligible and unselected" in html
    for path, fields in [("/review", REVIEW), ("/recipients", {"student_ids":"2", "reconfirm":"yes"}),
                         ("/dates", {"operation":"add", "deadline_type":"event_date", "deadline_date":"2027-01-01"}),
                         ("/analyze", {"confirm_regenerate":"yes"}), ("/publish", {"approve":"yes"})]:
        submit(staff, path, fields, old)
        assert version(staff) == current
    assert not c.deadlines and c.eligibility.branches_csv == "ECE"
    submit(staff, "/recipients?branch=ECE", {"student_ids":"2"})
    submit(staff, "/publish", {"approve":"yes"})
    assert not c.published_at
    submit(staff, "/recipients", {"student_ids":["1","2"]})
    assert c.recipients[0].matching_status == "selected_stale"
    submit(staff, "/recipients?branch=CSE", {"student_ids":"1", "reconfirm":"yes"})
    submit(staff, "/review", {**REVIEW, "summary":"Changed", "branches":"ECE"})
    staff.post(BASE+"/publish", data={"approve":"yes"})
    submit(staff, "/publish", {"approve":"yes"}, current)
    assert not c.published_at
    submit(staff, "/publish", {"approve":"yes"})
    assert c.published_at
    assert "Manual selection" in c.recipients[0].match_reason
    assert "Branch ECE matches" in c.recipients[1].match_reason


def test_persist_strict_bounds_and_flag_material_change(staff):
    c = upload(staff, "CSE students with CGPA > 7.50 and CGPA <= 8.75 may apply.")
    html = staff.get(BASE+"/review").text
    assert 'name="minimum_exclusive" value="yes" checked' in html
    assert 'value="8.75"' in html
    data = dict(REVIEW, min_cgpa_enabled="yes", minimum_cgpa="7.5", minimum_exclusive="yes",
                max_cgpa_enabled="yes", maximum_cgpa="8.75")
    submit(staff, "/review", {**data, "maximum_cgpa":"7.5"})
    assert not c.reviewed_at
    submit(staff, "/review", data)
    submit(staff, "/recipients", {"student_ids":"1"})
    assert not suggest_recipients(c.eligibility, [StudentProfile.query.first()])[0].eligible
    submit(staff, "/review", {**data, "minimum_exclusive":""})
    assert c.recipients[0].matching_status == "selected_stale"



def test_long_source_preserved_and_failed_retry(staff, app, monkeypatch):
    from app.ai import service
    prompts = []

    def generate(self, prompt):
        prompts.append(prompt)
        if len(prompts) > 1:
            raise TimeoutError("Provider timed out")
        return {"summary": "Partial sample"}

    monkeypatch.setattr(service.GroqProvider, "generate", generate)
    app.config.update(AI_ENABLED=True, AI_PROVIDER="groq", GROQ_API_KEY="fake")
    text = ("Opening section\n" + "General instructions. " * 1100 + "\nMiddle section\n"
            + "General instructions. " * 1100 + "\nLast date: 15 Jan 2029. Final section")
    c = upload(staff, text)
    assert len(prompts) == 1 and c.extracted_text == text and c.ai_mode == "groq"
    assert len(service.provider_source(text)) <= service.SOURCE_LIMIT
    assert prompts[0].index("Opening section") < prompts[0].index("Middle section") < prompts[0].index("Final section")
    assert "omitted" in prompts[0] and "Partial analysis" in staff.get(BASE+"/review").text
    assert c.deadlines[0].deadline_date == date(2029, 1, 15)
    submit(staff, "/review", REVIEW)
    saved = c.reviewed_at
    submit(staff, "/analyze", {"confirm_regenerate":"yes"})
    assert len(prompts) == 2 and c.reviewed_at == saved
    assert c.generated_summary == "Checked" and c.ai_mode == "groq"



def test_source_to_ist_calendar_and_notifications(staff, monkeypatch):
    from app.services import student_progress
    from app.models import StudentTask
    monkeypatch.setattr(student_progress, "india_today", lambda: date(2026, 12, 31))
    c = upload(staff, "Circular dated 01/12/2026. CSE students. Registration closes 28 Dec 2026. "
               "Last date: 31 Dec 2026. Exam date: 02 January 2027. Event date: 02 January 2027. "
               "Interview scheduled for 03 January 2027. Provisional: 29 February 2027.")
    assert len(c.deadlines) == 7
    assert sum(d.deadline_type == "issue_date" for d in c.deadlines) == 1
    invalid = next(d for d in c.deadlines if d.deadline_date is None)
    assert invalid.deadline_type == "uncertain" and "29 February" in invalid.source_text
    submit(staff, "/dates", {"operation":"verify"})
    assert not any(d.verification_status == "reviewed" for d in c.deadlines)
    submit(staff, "/dates", {"operation":"reject", "date_id":str(invalid.id)})
    submit(staff, "/dates", {"operation":"verify"})
    submit(staff, "/review", dict(REVIEW, checklist="1", action_id=["", "", ""],
           action_text=["Early", "Inherited", "Finished"], action_due=["2026-12-30", "2027-01-04", "2026-12-31"]))
    ids = [str(a.id) for a in c.actions]
    submit(staff, "/review", dict(REVIEW, checklist="1", action_id=ids,
           action_text=["Early", "Inherited", "Finished"], action_due=["2026-12-30", "", "2026-12-31"]))
    submit(staff, "/recipients", {"student_ids":"1"})
    submit(staff, "/publish", {"approve":"yes"})
    assert c.publication_status == "PUBLISHED"
    assert StudentTask.query.filter_by(task_description="Inherited").one().due_date is None
    as_user(staff, 2)
    task = StudentTask.query.filter_by(task_description="Finished").one()
    staff.post(f"/student/tasks/{task.id}/toggle")
    dec = staff.get("/student/calendar").text
    assert "month=2027-01" in dec and "Submission" in dec and dec.count("Download ICS") == 4
    assert "Inherited final deadline" in staff.get("/student/tasks").text
    assert "Finished" in staff.get("/student/calendar?kind=completed").text
    assert "Early" in staff.get("/student/calendar?kind=missed").text
    jan = staff.get("/student/calendar?month=2027-01").text
    assert "month=2026-12" in jan and jan.count("Download ICS") == 3
    assert staff.get("/student/calendar?month=2027-01&kind=Exam").text.count("Download ICS") == 1
    assert staff.get("/student/calendar?view=agenda").text.count("Download ICS") == 5
    alerts = staff.get("/student/notifications").text
    assert "Due today" in alerts and "Missed action" in alerts and "Finished" not in alerts
    import re
    link = re.search('href="(/student/calendar/[^"]+.ics)"', jan)[1]
    assert "DTSTART;VALUE=DATE:20270102" in staff.get(link).text
    as_user(staff, 3)
    assert staff.get(link).status_code == 404
    assert "Download ICS" not in staff.get("/student/calendar?month=2027-01").text
    monkeypatch.setattr(student_progress, "india_today", lambda: date(2027, 1, 1))
    as_user(staff, 2)
    assert "Review" in staff.get("/student/circulars?view=archive").text
    assert "Download ICS" in staff.get("/student/calendar").text
    as_user(staff, 1)
    staff.post(BASE+"/archive")
    as_user(staff, 2)
    assert staff.get(link).status_code == 404
    assert "Download ICS" not in staff.get("/student/calendar").text



def test_combined_bounds_and_unresolved_exclusions():
    assert extract_candidates("7.5 < CGPA <= 9").eligibility_state == "unsupported"
    r = extract_candidates("CGPA >= 7.5 and < 8.25")
    assert (r.minimum_cgpa, r.maximum_cgpa, r.maximum_exclusive) == (7.5, 8.25, True)
    assert extract_candidates("CSE except students on leave").eligibility_state == "unsupported"
    assert extract_candidates("Only CSE. Bring your marks card.").eligibility_state == "restricted"
    assert extract_candidates("CSE except XYZ.").eligibility_state == "unsupported"


def test_unsupported_selection_and_legacy_compatibility(staff):
    from app.services.matching import rules_for
    assert rules_for(CircularEligibility())["state"] == "missing"
    assert rules_for(CircularEligibility(exclusions="Local policy"))["legacy_text"] == "Local policy"
    c = upload(staff, "Only CSE students with no active backlogs.")
    assert "Automatic suggestions paused" in staff.get(BASE+"/review").text
    submit(staff, "/review", REVIEW)
    assert "Manual selection required" in staff.get(BASE+"/recipients").text
    assert "eligible-check" not in staff.get(BASE+"/recipients").text
    submit(staff, "/recipients", {"student_ids":"1"})
    submit(staff, "/publish", {"approve":"yes"})
    assert c.published_at
    as_user(staff, 2)
    page = staff.get("/student/circulars/1").text
    assert "Manual selection" in page and "rules-v1:" not in page
