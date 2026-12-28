from app.extensions import db
from app.models import Circular, CircularEligibility, CircularRecipient, StudentProfile, User


def _admin_and_student(email, name, usn, branch, semester, section, cgpa):
    user = User(email=email, role="student")
    user.set_password("Student@123")
    db.session.add(user)
    db.session.flush()
    profile = StudentProfile(
        user_id=user.id, full_name=name, usn=usn, branch=branch,
        semester=semester, section=section, academic_year="2026-27", cgpa=cgpa,
    )
    db.session.add(profile)
    db.session.flush()
    return profile


def test_admin_student_directory_filters_by_profile_fields(app, client):
    with app.app_context():
        admin = User(email="admin@test.local", role="admin")
        admin.set_password("secret")
        db.session.add(admin)
        _admin_and_student("aids@test.local", "Asha Rao", "AIDS001", "AIDS", 5, "B", 8.5)
        _admin_and_student("cse@test.local", "Kiran Pai", "CSE001", "CSE", 5, "B", 8.5)
        db.session.commit()

    client.post("/login", data={"email": "admin@test.local", "password": "secret"})
    response = client.get("/admin/students?branch=AIDS&semester=5&section=B&min_cgpa=8.0")
    assert response.status_code == 200
    assert b"Asha Rao" in response.data
    assert b"Kiran Pai" not in response.data


def test_filtered_recipient_save_preserves_selections_outside_current_view(app, client):
    with app.app_context():
        admin = User(email="admin@test.local", role="admin")
        admin.set_password("secret")
        db.session.add(admin)
        db.session.flush()
        aids = _admin_and_student("aids@test.local", "Asha Rao", "AIDS001", "AIDS", 5, "B", 8.5)
        cse = _admin_and_student("cse@test.local", "Kiran Pai", "CSE001", "CSE", 5, "A", 8.5)
        circular = Circular(
            title="Demo circular", original_filename="demo.txt", stored_file_path="demo.txt",
            source_type="plain_text", extracted_text="CSE students", uploaded_by_id=admin.id,
            publication_status="PENDING_REVIEW",
        )
        circular.eligibility = CircularEligibility(branches_csv="CSE", verification_status="reviewed")
        db.session.add(circular)
        db.session.flush()
        db.session.add(CircularRecipient(
            circular_id=circular.id, student_id=cse.id,
            matching_status="selected", match_reason="Previously selected",
        ))
        db.session.commit()
        circular_id, aids_id, cse_id = circular.id, aids.id, cse.id

    client.post("/login", data={"email": "admin@test.local", "password": "secret"})
    ordered = client.get(f"/admin/circulars/{circular_id}/recipients")
    assert ordered.status_code == 200
    assert ordered.data.index(b"Kiran Pai") < ordered.data.index(b"Asha Rao")

    response = client.post(
        f"/admin/circulars/{circular_id}/recipients?branch=AIDS",
        data={"branch": "AIDS", "student_ids": str(aids_id),
              "draft_version": ordered.text.split('name="draft_version" value="')[1].split('"')[0]},
        follow_redirects=True,
    )
    assert response.status_code == 200
    with app.app_context():
        assert CircularRecipient.query.filter_by(
            circular_id=circular_id, student_id=aids_id, matching_status="selected"
        ).first() is not None
        assert CircularRecipient.query.filter_by(
            circular_id=circular_id, student_id=cse_id, matching_status="selected"
        ).first() is not None
