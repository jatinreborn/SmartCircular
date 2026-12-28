from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import re

import pytest
from sqlalchemy import event

from app.extensions import db
from app.models import (Circular, CircularAction, CircularDeadline, CircularRecipient,
                        StudentProfile, StudentTask, User)
from app.services import student_progress
from app.services.circular_service import archive_circular, publish_circular
from scripts.demo_phase3a import demo_app

TODAY = date(2028, 3, 1)
PAST = TODAY - timedelta(days=1)
FUTURE = TODAY + timedelta(days=1)
STAMP = datetime(2028, 2, 29, 18, 45)


def deadline(day, kind="submission_deadline", verification="reviewed"):
    return CircularDeadline(deadline_date=day, deadline_type=kind, verification_status=verification)


def profile(name):
    user = User(email=f"{name}@example.invalid", role="student", password_hash="unused")
    return StudentProfile(user=user, full_name=name, usn=name, branch="CSE", semester=5, academic_year="Demo")


@pytest.fixture
def assigned(app, client, monkeypatch):
    monkeypatch.setattr(student_progress, "india_today", lambda: TODAY)
    student = profile("Learner")
    admin = User(email="staff@example.invalid", role="admin", password_hash="unused")
    db.session.add_all([student, admin])
    db.session.flush()
    with client.session_transaction() as session:
        session["_user_id"] = str(student.user_id)

    def create(title, day=None, tasks=(), *, status="PUBLISHED", match="selected", summary="Reviewed"):
        key = f"{title}.txt"
        circular = Circular(title=title, original_filename=key, stored_file_path=key,
                            source_type="plain_text", generated_summary=summary, uploaded_by_id=admin.id,
                            published_at=STAMP, publication_status=status)
        db.session.add(circular)
        if match:
            circular.recipients.append(CircularRecipient(student=student, matching_status=match))
        if day:
            circular.deadlines.append(deadline(day))
        rows = []
        for description, due, done in tasks:
            task = StudentTask(student=student, circular=circular, task_description=description,
                               due_date=due, status="completed" if done else "pending",
                               completed_at=STAMP if done else None)
            rows.append(task)
            db.session.add(task)
        db.session.commit()
        return circular, rows

    return create


def page(client, path):
    response = client.get("/student/" + path)
    assert response.status_code == 200
    return response.get_data(as_text=True)


def test_indian_midnight():
    before = datetime(2028, 2, 29, 18, 29, 59, tzinfo=timezone.utc)
    assert student_progress.india_today(before) == PAST
    assert student_progress.india_today(before + timedelta(seconds=1)) == TODAY


@pytest.mark.parametrize("day, expired", [(PAST, True), (TODAY, False), (FUTURE, False), (None, False)])
def test_active_and_archive_boundary(client, assigned, day, expired):
    assigned("Boundary", day)
    assert ("Boundary" in page(client, "circulars")) is not expired
    assert ("Boundary" in page(client, "circulars?view=archive")) is expired


def test_unverified_invalid_and_informational_dates(client, assigned):
    notice, _ = assigned("Timetable", tasks=[("Read notes", None, False)])
    notice.deadlines.extend(deadline(PAST, kind) for kind in (
        "event_date", "issue_date", "exam_date", "interview_date", "other", "uncertain"))
    notice.deadlines.extend([deadline(None), deadline(PAST, verification="needs_review"),
                             deadline(PAST, verification="rejected")])
    db.session.commit()
    assert "Timetable" in page(client, "circulars")
    assert "Read notes" in page(client, "tasks?status=pending")
    assert "You have no missed actions." in page(client, "tasks?status=missed")
    assert "No expired circulars yet." in page(client, "circulars?view=archive")


def test_latest_reviewed_deadline_and_later_action(client, assigned):
    c, _ = assigned("Stages", PAST, [("Inherit final", None, False)])
    c.deadlines.extend([deadline(TODAY), deadline(FUTURE, "event_date"),
                        deadline(FUTURE, verification="rejected"), deadline(FUTURE, verification="needs_review")])
    db.session.commit()
    assert "Due 01 Mar 2028" in page(client, "tasks?status=pending")
    c.actions.append(CircularAction(action_description="Final report", due_date=FUTURE))
    db.session.commit()
    assert "Due 02 Mar 2028" in page(client, "tasks?status=pending")


def test_mixed_deadlines_and_post_locks(client, assigned):
    c, rows = assigned("Two stages", PAST, [
        ("Early form", PAST, False), ("Later form", FUTURE, False),
        ("Early report", PAST, True), ("Due today", TODAY, False)])
    assert "Two stages" in page(client, "circulars")
    missed = page(client, "tasks?status=missed")
    assert "Early form" in missed and "Later form" not in missed and "Early report" not in missed
    assert "1 day overdue" in missed and "Due 29 Feb 2028" in missed
    assert f'href="/student/circulars/{c.id}"' in missed
    detail = page(client, f"circulars/{c.id}")
    for i in (0, 2):
        path = f"/student/tasks/{rows[i].id}/toggle"
        assert path not in detail
        assert client.post(path).status_code == 403
    assert rows[2].completed_at == STAMP
    path = f"/student/tasks/{rows[3].id}/toggle"
    assert path in detail and client.post(path).status_code == 302
    assert rows[3].status == "completed" and rows[3].completed_at
    assert client.post(path).status_code == 302 and rows[3].status == "pending"


@pytest.mark.parametrize("done,badge", [
    ([True, True], "Completed"), ([False, True], "Partially Completed"),
    ([False, False], "Missed"), ([], "Informational")])
def test_personal_archive_history(app, client, assigned, done, badge):
    c, rows = assigned("Old grant", PAST, [(f"Step {i}", None, flag) for i, flag in enumerate(done)])
    other = profile("Peer")
    c.recipients.append(CircularRecipient(student=other, matching_status="selected"))
    peer_task = StudentTask(student=other, circular=c, task_description="Private", due_date=FUTURE)
    db.session.add(peer_task)
    db.session.commit()
    Path(app.config["UPLOAD_FOLDER"], c.stored_file_path).write_text("Original document")
    archive = page(client, "circulars?view=archive")
    detail = page(client, f"circulars/{c.id}")
    assert client.get(f"/student/circulars/{c.id}/original").data == b"Original document"
    for html in (archive, detail):
        assert f">{badge}</span>" in html and "Old grant" in html and "29 Feb 2028" in html
        assert "Expired" in html and "Private" not in html
        if done:
            assert f"{sum(done)} of 2 actions completed" in html
    assert "read-only" in detail and "/toggle" not in detail
    assert "Private" not in page(client, "tasks")
    assert client.post(f"/student/tasks/{peer_task.id}/toggle").status_code == 404
    for i, row in enumerate(rows):
        assert client.post(f"/student/tasks/{row.id}/toggle").status_code == 403
        assert row.status == ("completed" if done[i] else "pending")
        assert row.completed_at == (STAMP if done[i] else None)
        if done[i]:
            assert "01 Mar 2028, 00:15 IST" in page(client, "tasks?status=completed")
        else:
            assert f"Step {i}" in page(client, "tasks?status=missed")
    assert c.publication_status == "PUBLISHED"


@pytest.mark.parametrize("status,match", [
    ("DRAFT", "selected"), ("PENDING_REVIEW", "selected"), ("ARCHIVED", "selected"),
    ("PUBLISHED", None), ("PUBLISHED", "removed"), ("PUBLISHED", "suggested")])
def test_hidden_circular_inaccessible_everywhere(client, assigned, status, match):
    c, rows = assigned("Hidden notice", PAST, [("Hidden action", TODAY, False)], status=status, match=match)
    for path in ("", "circulars", "circulars?view=archive", "tasks"):
        html = page(client, path)
        assert "Hidden" not in html
    assert "All (0)" in page(client, "tasks")
    assert client.get(f"/student/circulars/{c.id}").status_code == 404
    assert client.get(f"/student/circulars/{c.id}/original").status_code == 404
    assert client.post(f"/student/tasks/{rows[0].id}/toggle").status_code == 404


def test_search_and_expiration_order(client, assigned):
    assigned("Latest grant", PAST, [("Recent action", None, False)])
    assigned("Older grant", PAST - timedelta(days=2), [("Older action", None, False)])
    assigned("Active workshop", TODAY, summary="Grant application")
    assigned("Unrelated", PAST)
    assigned("Unrelated active")
    active = page(client, "circulars?q=grant")
    archive = page(client, "circulars?view=archive&q=grant")
    assert "Active workshop" in active and "Latest grant" not in active and "Unrelated" not in active
    assert "Active workshop" not in archive and "Unrelated" not in archive
    assert archive.index("Latest grant") < archive.index("Older grant")
    assert "Active Circulars (1)" in archive and "Archive (2)" in archive
    missed = page(client, "tasks?status=missed")
    assert missed.index("Recent action") < missed.index("Older action")
    assert "3 days overdue" in missed


def test_dashboard_totals_filter_before_limits_and_batched_reads(client, assigned):
    assigned("Visible", TODAY, [("Coming soon", None, False), ("Already done", TODAY, True)])
    for i in range(8):
        assigned(f"Open {i}")
    for i in range(10):
        assigned(f"Expired {i}", PAST, [("Too late", None, False)])
    statements = []

    def record(conn, cursor, statement, parameters, context, many):
        statements.append(statement)

    event.listen(db.engine, "before_cursor_execute", record)
    try:
        dashboard = page(client, "")
    finally:
        event.remove(db.engine, "before_cursor_execute", record)
    assert all(sql.lstrip().startswith("SELECT") for sql in statements)
    assert len(statements) <= 9
    assert dashboard.count('class="circular-card"') == 8 and "Open 7" in dashboard
    assert "Expired " not in dashboard and "Circular Archive (10)" in dashboard
    assert "Coming soon" in dashboard and "Already done" not in dashboard and "Too late" not in dashboard
    assert "Active Circulars (9)" in page(client, "circulars")
    assert "Active Circulars</small><strong>9" in dashboard
    tasks = page(client, "tasks")
    for label, count in [("Pending", 1), ("Completed", 1), ("Missed", 10)]:
        assert f"{label} Actions</small><strong>{count}" in dashboard
        assert f"{label} ({count})" in tasks
    assert 'href="/student/tasks?status=missed"' in dashboard


def test_publication_with_undated_action_then_withdrawal(client, assigned):
    c, _ = assigned("Reviewed notice", PAST, status="DRAFT")
    c.actions.append(CircularAction(action_description="Send report"))
    db.session.commit()
    c.reviewed_at = STAMP
    c.processing_status = "PENDING_REVIEW"
    publish_circular(c, c.uploaded_by_id)
    db.session.commit()
    task = StudentTask.query.one()
    assert task.due_date is None
    assert "Send report" in page(client, "tasks?status=missed")
    assert "Reviewed notice" in page(client, "circulars?view=archive")
    archive_circular(c, c.uploaded_by_id)
    db.session.commit()
    assert "Send report" not in page(client, "tasks")
    assert "Reviewed notice" not in page(client, "circulars?view=archive")
    assert client.post(f"/student/tasks/{task.id}/toggle").status_code == 404
    assert StudentTask.query.one().status == "pending"


def test_isolated_demo_and_csrf(tmp_path, monkeypatch):
    monkeypatch.setattr(student_progress, "india_today", lambda: TODAY)
    monkeypatch.setattr("scripts.demo_phase3a.india_today", lambda: TODAY)
    app = demo_app(str(tmp_path), "temporary")
    assert app.config["SQLALCHEMY_DATABASE_URI"] == "sqlite://"
    client = app.test_client()
    login = client.get("/login").get_data(as_text=True)
    token = re.search(r'name="csrf_token" value="([^"]+)"', login)[1]
    client.post("/login", data={"email": "archive@example.invalid", "password": "temporary", "csrf_token": token})
    assert "Archive (4)" in page(client, "circulars")
    assert "Missed (3)" in page(client, "tasks")
    assert client.post("/student/tasks/1/toggle").status_code == 400
