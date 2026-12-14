from __future__ import annotations

from urllib.parse import urlparse

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_user, logout_user

from ..models import User

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("admin.dashboard") if current_user.is_admin else url_for("student.dashboard"))
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = User.query.filter_by(email=email).first()
        # Keep older two-digit demo student addresses working after the seed
        # script standardized accounts to student001..student200.
        if user is None:
            import re
            legacy_student = re.fullmatch(r"student(\\d{1,2})@smartcircular\\.demo", email)
            if legacy_student:
                email = f"student{int(legacy_student.group(1)):03d}@smartcircular.demo"
                user = User.query.filter_by(email=email).first()
        if not user or not user.check_password(password) or not user.is_active:
            flash("Invalid email or password.", "danger")
        else:
            login_user(user)
            next_url = request.args.get("next", "")
            if next_url and urlparse(next_url).netloc == "":
                return redirect(next_url)
            return redirect(url_for("admin.dashboard") if user.is_admin else url_for("student.dashboard"))
    return render_template("auth/login.html")


@auth_bp.post("/logout")
def logout():
    logout_user()
    flash("You have been signed out.", "success")
    return redirect(url_for("auth.login"))
