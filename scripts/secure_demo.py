import os
from app import create_app
from app.extensions import db
from app.models import User

app = create_app()

with app.app_context():
    passwords = {
        "admin": os.environ["DEMO_ADMIN_PASSWORD"],
        "student": os.environ["DEMO_STUDENT_PASSWORD"],
    }
    for user in User.query.all():
        if user.role in passwords:
            user.set_password(passwords[user.role])
    db.session.commit()
