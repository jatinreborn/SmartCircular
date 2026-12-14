from app.extensions import db
from app.models import StudentProfile, User


def make_users():
    admin = User(email="admin@test.local", role="admin"); admin.set_password("secret")
    student = User(email="student@test.local", role="student"); student.set_password("secret")
    db.session.add_all([admin, student]); db.session.flush()
    db.session.add(StudentProfile(user_id=student.id, full_name="Demo Student", usn="TEST001", branch="CSE", semester=5, academic_year="2026-27", cgpa=8.0))
    db.session.commit()
    return admin, student


def test_login_and_role_restriction(app, client):
    with app.app_context(): make_users()
    response = client.post("/login", data={"email": "admin@test.local", "password": "secret"}, follow_redirects=True)
    assert response.status_code == 200 and b"Good afternoon" in response.data
    client.post("/logout")
    client.post("/login", data={"email": "student@test.local", "password": "secret"})
    assert client.get("/admin/").status_code == 403


def test_invalid_login_and_password_hash(app, client):
    with app.app_context():
        admin, _ = make_users()
        assert admin.password_hash != "secret" and admin.check_password("secret")
    assert b"Invalid email or password" in client.post("/login", data={"email": "admin@test.local", "password": "wrong"}).data


def test_legacy_student_demo_email_redirects_to_student_workspace(app, client):
    with app.app_context():
        student = User(email="student001@smartcircular.demo", role="student")
        student.set_password("Student@123")
        db.session.add(student)
        db.session.flush()
        db.session.add(StudentProfile(
            user_id=student.id, full_name="Demo Student", usn="DEMO001",
            branch="CSE", semester=5, academic_year="2026-27", cgpa=8.0,
        ))
        db.session.commit()

    response = client.post(
        "/login",
        data={"email": "student01@smartcircular.demo", "password": "Student@123"},
    )
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/student/")
    assert client.get("/student/").status_code == 200
