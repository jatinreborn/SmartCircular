from datetime import date, datetime, timedelta

import pytest
from flask import g

from app.extensions import db
from app.models import (AuditLog, Circular, CircularAction, CircularDeadline, CircularRecipient,
                        StudentProfile, StudentTask, User)
from app.services import student_progress

TODAY = date(2028, 2, 10)
BASE = "/admin/circulars/1"
APPROVE = {"approve": "yes"}
REVIEW = {"title": "Grant", "summary": "Reviewed grant"}


def login(client, user_id):
    g.pop("_login_user", None)
    with client.session_transaction() as session:
        session.clear()
        session["_user_id"] = str(user_id)


@pytest.fixture
def draft(app, client, monkeypatch):
    monkeypatch.setattr(student_progress, "india_today", lambda: TODAY)
    admin = User(role="admin", email="staff@example.invalid", password_hash="unused")
    db.session.add(admin)
    db.session.flush()
    c = Circular(title="Grant", original_filename="grant.txt", stored_file_path="grant.txt",
                 source_type="plain_text", extracted_text="Apply for a project grant.",
                 generated_summary="Generated", uploaded_by_id=admin.id, processing_status="ANALYZED")
    db.session.add(c)
    for branch in ("CSE", "ECE"):
        u = User(role="student", email=branch+"@example.invalid", password_hash="unused")
        s = StudentProfile(user=u, full_name=branch, usn=branch, branch=branch, semester=5, academic_year="Demo")
        c.recipients.append(CircularRecipient(student=s, matching_status="selected"))
    db.session.commit()
    login(client, admin.id)
    # Simulate a freshly opened form for pre-versioning workflow tests.
    from app.services.circular_service import draft_version
    post = client.post

    def post_current(path, **kwargs):
        if path.startswith("/admin/circulars/") and path.split("/")[3].isdigit() and path.split("/")[-1] not in ("delete", "archive"):
            kwargs["data"] = {"draft_version": draft_version(int(path.split("/")[3])), **kwargs.get("data", {})}
        return post(path, **kwargs)

    monkeypatch.setattr(client, "post", post_current)
    return c


def publish(client, c, **fields):
    client.post(BASE+"/review", data={**REVIEW, **fields})
    if "branches" in fields:
        client.post(BASE+"/recipients", data={"student_ids": ["1","2"], "reconfirm": "yes"})
    client.post(BASE+"/publish", data=APPROVE)
    assert c.publication_status == "PUBLISHED"


def test_publication_guards(client, draft):
    client.post(BASE+"/publish", data=APPROVE)
    assert not draft.reviewed_at and draft.publication_status == "DRAFT"
    client.post(BASE+"/review", data=REVIEW)
    client.post(BASE+"/publish")
    assert not draft.published_at
    client.post(BASE+"/analyze")
    assert draft.generated_summary == REVIEW["summary"]
    client.post(BASE+"/analyze", data={"confirm_regenerate": "yes"})
    assert not draft.reviewed_at
    client.post(BASE+"/publish", data=APPROVE)
    assert not draft.published_at
    client.post(BASE+"/recipients")
    client.post(BASE+"/review", data=REVIEW)
    client.post(BASE+"/publish", data=APPROVE)
    assert not draft.published_at
    client.post(BASE+"/recipients", data={"student_ids": ["1", "2"]})
    publish(client, draft)
    for state in ("PUBLISHED", "ARCHIVED"):
        if state == "ARCHIVED":
            client.post(BASE+"/archive")
        for path in ("/review", "/recipients", "/analyze", "/publish"):
            client.post(BASE+path, data={**APPROVE, "title":"Changed", "summary":"Changed", "confirm_regenerate":"yes"})
        assert draft.publication_status == state and draft.title == "Grant"
        assert all(r.matching_status == "selected" for r in draft.recipients)
    assert AuditLog.query.filter_by(action="published").count() == 1

def test_dates_and_actions(client, draft):
    draft.deadlines.extend([CircularDeadline(deadline_type="submission_deadline", deadline_date=TODAY),
                            CircularDeadline(deadline_type="event_date", deadline_date=TODAY)])
    draft.actions.append(CircularAction(action_description="First", source_text="Evidence"))
    db.session.commit()
    client.post(BASE+"/review", data=REVIEW)
    client.post(BASE+"/publish", data=APPROVE)
    assert not draft.published_at
    client.post(BASE+"/dates", data={"operation":"reject", "date_id":"2"})
    client.post(BASE+"/dates", data={"operation":"verify"})
    assert {d.verification_status for d in draft.deadlines} == {"reviewed","rejected"}
    assert client.post(BASE+"/dates", data={"operation":"add","deadline_type":"exam_date",
                                           "deadline_date":"bad"}).status_code == 400
    client.post(BASE+"/dates", data={"operation":"add","deadline_type":"exam_date",
                                     "deadline_date":"2028-04-01"})
    data = {"checklist":"1","action_id":["", "1", ""],"action_text":["Later","Early","Remove"],
            "action_due":["2028-02-15","2028-02-09","2028-02-17"]}
    client.post(BASE+"/review", data={**REVIEW,**data})
    assert draft.actions[1].source_text == "Evidence"
    publish(client, draft, checklist="1", action_id=["1","2",""], action_text=["Early","Later","Fallback"],
            action_due=["2028-02-09","2028-02-15",""])
    assert len(draft.actions) == 3 and draft.actions[0].source_text == "Evidence"
    assert StudentTask.query.count() == 6
    login(client, 2)
    assert b"Early" in client.get("/student/tasks?status=missed").data
    assert client.get("/student/tasks?status=pending").data.count(b"Due 15 Feb 2028") == 2
    assert client.post(BASE+"/dates", data={"operation":"verify"}).status_code == 403

def test_personal_engagement(client, draft):
    publish(client, draft, branches="CSE")
    login(client, 2)
    path = "/student/circulars/1"
    assert b"1 unread" in client.get("/student/circulars").data
    assert client.head(path).status_code == 200
    assert draft.recipients[0].engagement.first_opened_at is None
    assert b"Matched at publication" in client.get(path).data
    first = draft.recipients[0].engagement.first_opened_at
    client.post(path+"/preference", data={"choice":"save"})
    client.post(path+"/preference", data={"choice":"unread"})
    saved = "/student/circulars?view=saved&read=unread&sort=title&q=grant"
    assert b"Reviewed grant" in client.get(saved).data
    client.get(path)
    assert first and first == draft.recipients[0].engagement.first_opened_at
    assert b"Reviewed grant" not in client.get(saved).data
    login(client, 3)
    assert b"Saved (0)" in client.get("/student/circulars").data
    assert b"Manual selection" in client.get(path).data
    draft.publication_status = "ARCHIVED"
    db.session.commit()
    login(client, 2)
    assert client.post(path+"/preference", data={"choice":"save"}).status_code == 404
    assert b"Saved (0)" in client.get(saved).data

def test_calendar_alerts(client, draft):
    from app.models import NotificationRead
    draft.deadlines.extend(CircularDeadline(deadline_date=TODAY, deadline_type=k, verification_status="reviewed")
                           for k in ("submission_deadline","exam_date","event_date"))
    publish(client, draft,checklist="1",action_id=["",""],action_text=["Report","Slides"],
            action_due=["2028-02-10","2028-02-08"])
    login(client, 2)
    cal = client.get("/student/calendar").data
    assert b"Exam" in cal and b"Event" in cal and cal.count(b"Download ICS")==4
    assert b"Slides" not in client.get("/student/calendar?view=agenda").data
    assert b"DTSTART;VALUE=DATE:20280210" in client.get("/student/calendar/1-task-1.ics").data
    for _ in range(2):
        page = client.get("/student/notifications").data
        assert page.count(b"Due today")==1 and b"Missed action" in page
        client.post("/student/notifications/read",data={"target":"1-assigned"})
    assert NotificationRead.query.count()==1
    client.post("/student/notifications/read",data={"target":"all"})
    assert b"0 unread" in client.get("/student/notifications").data
    login(client, 3)
    assert client.get("/student/calendar/1-task-1.ics").status_code==404
    assert client.post("/student/notifications/read",data={"target":"1-assigned"}).status_code==404
    assert b"3 unread" in client.get("/student/notifications").data
    draft.publication_status="ARCHIVED"
    db.session.commit()
    assert b"No notifications yet" in client.get("/student/notifications").data

def test_real_analytics(client, draft):
    assert b"No publications" in client.get("/admin/analytics").data
    publish(client, draft, checklist="1", action_id=["",""], action_text=["Apply","Sign"],
            action_due=["2028-01-01","2028-03-01"])
    login(client, 2)
    assert client.get("/admin/analytics?format=csv").status_code == 403
    client.get("/student/circulars/1")
    client.post("/student/tasks/2/toggle")
    login(client, 1)
    html = client.get("/admin/analytics").data
    assert b"1/2" in html and b"1/4" in html and b"2 missed" in html
    report = client.get("/admin/analytics?branch=CSE&format=csv").data
    assert b"partial,1" in report and b"actions,2" in report
    draft.recipients[1].engagement.tracked_from_start=False
    db.session.commit()
    assert b"1 with unknown" in client.get("/admin/analytics?notice=1").data

def test_revision_lifecycle(client, draft):
    from io import BytesIO
    import hashlib
    body = b"Student grant applications for all college students."
    draft.content_hash = hashlib.sha256(body).hexdigest()
    publish(client, draft)
    upload = "/admin/circulars/upload"
    def send(**fields):
        return client.post(upload, data=dict(document=(BytesIO(body),"grant.txt"), **fields))
    assert send().location.endswith("/1/review")
    send(revision_of="1")
    revision = db.session.get(Circular,2)
    assert revision.revision.previous_id == 1 and not revision.recipients
    client.post("/admin/circulars/2/publish",data=APPROVE)
    assert draft.publication_status == "PUBLISHED"
    client.post("/admin/circulars/2/review",data=REVIEW)
    client.post("/admin/circulars/2/recipients",data={"student_ids":"1"})
    client.post("/admin/circulars/2/publish",data=APPROVE)
    assert draft.publication_status == "ARCHIVED" and revision.publication_status == "PUBLISHED"
    client.post(BASE+"/delete")
    assert Circular.query.count()==2
    login(client, 2)
    assert b"Revised notice" in client.get("/student/notifications").data
    assert client.get("/student/circulars/1").status_code==404

def test_synthetic_import(client, draft):
    import re
    from io import BytesIO
    url = "/admin/students/import"
    csv = client.get(url+"?template=1").data
    def preview(data):
        return client.post(url, data={"document":(BytesIO(data),"students.csv")}).data
    invalid = preview(csv + csv.splitlines()[1])
    assert b"Row 3" in invalid and b"duplicate" in invalid and b"Confirm import" not in invalid
    assert b"Confirm import" in preview(csv)
    assert b"Row 2" in preview(csv.replace(b"example.invalid",b"someone.edu"))
    token = re.search(b'name="preview" value="([^"]+)"', preview(csv))[1].decode()
    payload = {"step":"confirm","preview":token,"password":""}
    client.post(url,data={**payload,"preview":"invalid"})
    assert StudentProfile.query.count()==2
    client.post(url,data=payload)
    assert StudentProfile.query.count()==3 and AuditLog.query.filter_by(action="synthetic_import").count()==1
    assert b"duplicate" in client.post(url,data=payload).data
    login(client, 2)
    assert client.get(url).status_code==403



def test_disposable_faculty_demo(tmp_path):
    from scripts.demo_phase3c import demo_app
    from app.services.analytics import aggregate
    from secrets import token_hex

    demo = demo_app(str(tmp_path), token_hex(), token_hex())
    with demo.app_context():
        assert str(db.engine.url) == "sqlite://" and not demo.config["AI_ENABLED"]
        assert demo.config.get("WTF_CSRF_ENABLED", True)
        result = aggregate({})
        assert len(result["months"]) == 3
        assert result["m"]["assignments"] == 248
        assert result["m"]["unknown"] == 8
        assert result["m"]["completed"] and result["m"]["missed"]
        client = demo.test_client()
        login(client, User.query.filter_by(role="admin").one().id)
        assert b"Synthetic records" in client.get("/admin/analytics").data
        assert client.post("/admin/circulars/9/publish", data=APPROVE).status_code == 400



def test_invalid_review_is_atomic_and_clearing_due_date_keeps_evidence(client, draft):
    draft.actions.append(CircularAction(action_description="Original", due_date=TODAY, source_text="Evidence"))
    db.session.commit()
    data = dict(REVIEW, checklist="1", action_id="1", action_text="Changed", action_due="")
    for invalid in ({"action_id": "999"}, {"action_due": "2028-02-31"}, {"action_text": " "},
                    {"min_cgpa_enabled": "yes", "minimum_cgpa": "nan"},
                    {"action_id": ["1", "1"], "action_text": ["A", "B"], "action_due": ["", ""]}):
        client.post(BASE+"/review", data={**data, **invalid})
        assert not draft.reviewed_at and draft.generated_summary == "Generated"
        assert draft.actions[0].action_description == "Original" and draft.actions[0].due_date == TODAY
    client.post(BASE+"/review", data=data)
    assert draft.actions[0].source_text == "Evidence" and draft.actions[0].due_date is None
    client.post(BASE+"/publish", data=APPROVE)
    client.post(BASE+"/publish", data=APPROVE)
    assert StudentTask.query.count() == 2
    assert all(task.due_date is None for task in StudentTask.query)


def test_date_edit_review_and_direct_request_locks(client, draft):
    draft.deadlines.append(CircularDeadline(deadline_type="event_date", deadline_date=TODAY))
    db.session.commit()
    path = BASE + "/deadlines/1"
    data = {"deadline_type": "submission_deadline", "deadline_date": "2028-02-14"}
    client.post(path, data=data)
    item = draft.deadlines[0]
    assert item.verification_status == "reviewed" and item.deadline_date == date(2028, 2, 14)
    publish(client, draft)
    for state in ("PUBLISHED", "ARCHIVED"):
        if state == "ARCHIVED":
            client.post(BASE+"/archive")
        client.post(BASE+"/dates", data={"operation": "reject", "date_id": "1"})
        client.post(path, data={**data, "deadline_type": "event_date"})
        assert item.deadline_type == "submission_deadline" and item.verification_status == "reviewed"


def test_historical_open_coverage_and_combined_filters(client, draft):
    publish(client, draft, branches="CSE", semesters="5", checklist="1",
            action_id="", action_text="Apply", action_due="2028-03-01")
    recipient = draft.recipients[0]
    recipient.engagement = None
    recipient.student.branch = "ECE"
    draft.published_at = datetime(2028, 2, 9, 20)
    db.session.commit()
    login(client, 2)
    detail = "/student/circulars/1"
    assert b"Branch CSE matches" in client.get(detail).data
    client.post(detail + "/preference", data={"choice": "save"})
    query = "/student/circulars?published_from=2028-02-10&published_to=2028-02-10&read=read&bookmarked=on&due_from=2028-02-28"
    assert b"Reviewed grant" in client.get(query).data
    assert b"Reviewed grant" not in client.get(query + "&due_to=2028-02-29").data
    client.post(detail + "/preference", data={"choice": "remove"})
    assert b"Reviewed grant" not in client.get(query).data
    login(client, 1)
    report = client.get("/admin/analytics?format=csv").data
    assert b"unique_viewers,1" in report and b"tracked,1" in report and b"opened,0" in report



def test_initial_provider_outage_and_reviewed_retry(client, draft, monkeypatch):
    from io import BytesIO
    from app.ai import AIAnalysisError

    def unavailable(*args):
        raise AIAnalysisError("Provider unavailable.")

    monkeypatch.setattr("app.routes.admin.analyze_circular", unavailable)
    body = b"Students should submit a project proposal to the department coordinator."
    response = client.post("/admin/circulars/upload", data={"document": (BytesIO(body), "proposal.txt")},
                           follow_redirects=True)
    assert b"Provider unavailable." in response.data and b"Local fallback" in response.data
    uploaded = Circular.query.filter_by(original_filename="proposal.txt").one()
    assert uploaded.ai_mode == "local_fallback" and uploaded.generated_summary == body.decode()
    assert not uploaded.reviewed_at and not uploaded.published_at
    client.post(BASE+"/review", data=REVIEW)
    saved = draft.reviewed_at
    response = client.post(BASE+"/analyze", data={"confirm_regenerate": "yes"}, follow_redirects=True)
    assert b"saved draft is unchanged" in response.data
    assert draft.generated_summary == REVIEW["summary"] and draft.reviewed_at == saved
