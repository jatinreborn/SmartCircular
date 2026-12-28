"""Regression coverage for the server-rendered SmartCircular interface."""
from datetime import date
from io import BytesIO

import pymupdf
import pytest

from app.extensions import db
from app.models import (Circular, CircularDeadline, CircularEligibility, CircularRecipient,
                        StudentProfile, User)


@pytest.fixture
def admin(app, client):
    user = User(email="staff@example.invalid", role="admin", password_hash="unused")
    db.session.add(user)
    db.session.commit()
    with client.session_transaction() as session:
        session["_user_id"] = str(user.id)
    return user


def notice(admin, title, status="DRAFT"):
    c = Circular(title=title, original_filename=title + ".txt", stored_file_path=title + ".txt",
                 uploaded_by_id=admin.id, source_type="plain_text", publication_status=status)
    db.session.add(c)
    db.session.flush()
    return c


def get(client, path):
    response = client.get(path)
    assert response.status_code == 200
    return response.get_data(as_text=True)


def test_public_pages_and_local_assets(client):
    for path in ("/", "/login"):
        html = get(client, path)
        assert "https://" not in html
        assert html.index("preferences.js") < html.index("app.css")
        for mode in ("light", "dark", "system"):
            assert f'data-theme-choice="{mode}"' in html
    for asset in ("icons.svg", "mark.svg", "js/app.js", "js/admin.js", "js/preferences.js",
                  "css/app.css", "css/student.css", "css/admin.css"):
        assert client.get("/static/" + asset).status_code == 200
    html = get(client, "/login")
    assert 'autocomplete="current-password"' in html
    assert 'aria-label="Show password"' in html and 'name="csrf_token"' in html


def test_review_queue_and_admin_pages(client, admin):
    assert "No circulars awaiting review" in get(client, "/admin/")
    for path in ("circulars", "activity", "students", "settings", "circulars/upload"):
        assert 'aria-current="page"' in get(client, "/admin/" + path)
    for status in ("DRAFT", "PENDING_REVIEW", "PUBLISHED", "ARCHIVED"):
        notice(admin, "Example-" + status, status)
    db.session.commit()
    queue = get(client, "/admin/circulars?status=REVIEW")
    assert "Example-DRAFT" in queue and "Example-PENDING_REVIEW" in queue
    assert "Example-PUBLISHED" not in queue and "Example-ARCHIVED" not in queue
    assert 'data-action="Delete"' in queue
    assert "Example-DRAFT" not in get(client, "/admin/circulars?status=REVIEW&q=pending")


def test_review_form_and_filtered_totals(client, admin):
    c = notice(admin, "Fellowship")
    c.extracted_text = "<b>Original</b>"
    c.eligibility = CircularEligibility(branches_csv="CSE, ECE", semesters_csv="3, 5", minimum_cgpa=0)
    c.deadlines.append(CircularDeadline(deadline_type="submission_deadline", deadline_date=date(2028, 1, 1)))
    for branch in ("CSE", "ECE"):
        user = User(email=branch + "@example.invalid", role="student", password_hash="unused")
        s = StudentProfile(user=user, full_name=branch, usn=branch, branch=branch, semester=5, academic_year="Demo")
        c.recipients.append(CircularRecipient(student=s, matching_status="selected"))
    db.session.commit()
    base = f"/admin/circulars/{c.id}"
    html = get(client, base + "/review")
    assert "&lt;b&gt;Original&lt;/b&gt;" in html and f'data-src="{base}/original"' in html
    assert 'name="branches" value="ECE" checked' in html and 'name="semesters" value="5" checked' in html
    assert 'name="min_cgpa_enabled" value="yes" checked' in html
    assert 'data-action="Approve &amp; publish"' in html and 'data-action="Regenerate"' in html
    assert html.count('name="csrf_token"') == html.count('method="post"')
    assert "1 date awaiting verification" in html
    filtered = get(client, base + "/recipients?branch=CSE")
    assert 'id="visible-count">1' in filtered and 'id="total-count">2' in filtered
    assert 'name="branch" value="CSE"' in filtered
    c.publication_status = "PUBLISHED"
    db.session.commit()
    published = get(client, base + "/review")
    assert 'data-action="Archive"' in published
    assert "Save reviewed draft" not in published and "Regenerate" not in published


def test_configured_request_limit_and_error_screen(app, client, admin):
    app.config["MAX_CONTENT_LENGTH"] = 1572864
    html = get(client, "/admin/circulars/upload")
    assert 'data-limit="1572864"' in html and "1.5 MB request limit" in html
    assert 'enctype="multipart/form-data"' in html
    response = client.post("/admin/circulars/upload", data={"document": (BytesIO(b"x" * 1572865), "large.txt")})
    assert response.status_code == 413 and b"1.5 MB" in response.data
    assert Circular.query.count() == 0


def test_uploaded_pdf_enters_review_without_publishing(client, admin):
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        page.insert_text((60, 80), "Students must submit the research project proposal by 15 March 2029.")
        data = pdf.tobytes()
    response = client.post("/admin/circulars/upload", data={"document": (BytesIO(data), "notice.pdf")},
                           follow_redirects=True)
    assert response.status_code == 200 and b"Mock mode" in response.data
    c = Circular.query.one()
    assert c.publication_status == "PENDING_REVIEW" and c.source_type == "digital_pdf"
    assert client.get(f"/admin/circulars/{c.id}/original").data == data


def test_student_relative_deadline_labels(app):
    with app.test_request_context():
        macro = app.jinja_env.get_template("student/_progress.html").module.due_label
        for days, label in [(-2, "2 days overdue"), (0, "Due today"), (1, "Due tomorrow"), (5, "Due in 5 days")]:
            assert label in macro(days)
        assert not macro(None).strip()
