from __future__ import annotations

from datetime import date

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, send_from_directory, url_for
from flask_login import current_user
from sqlalchemy import desc, or_

from ..authz import student_required
from ..extensions import db
from ..models import Circular, CircularRecipient, StudentTask

student_bp = Blueprint("student", __name__)


def _visible_circulars():
    return Circular.query.join(CircularRecipient).filter(
        CircularRecipient.student_id == current_user.student_profile.id,
        CircularRecipient.matching_status == "selected",
        Circular.publication_status == "PUBLISHED",
    )


@student_bp.get("/")
@student_required
def dashboard():
    profile = current_user.student_profile
    circulars = _visible_circulars().order_by(desc(Circular.published_at)).limit(8).all()
    tasks = StudentTask.query.filter_by(student_id=profile.id).order_by(StudentTask.status, StudentTask.due_date).all()
    upcoming = [task for task in tasks if task.status == "pending" and task.due_date and task.due_date >= date.today()][:6]
    return render_template("student/dashboard.html", circulars=circulars, tasks=tasks, upcoming=upcoming)


@student_bp.get("/circulars")
@student_required
def circulars():
    query = _visible_circulars()
    search = request.args.get("q", "").strip()
    if search:
        query = query.filter(or_(Circular.title.ilike(f"%{search}%"), Circular.generated_summary.ilike(f"%{search}%")))
    return render_template("student/circulars.html", circulars=query.order_by(desc(Circular.published_at)).all(), search=search)


@student_bp.get("/circulars/<int:circular_id>")
@student_required
def circular_detail(circular_id: int):
    circular = _visible_circulars().filter(Circular.id == circular_id).first_or_404()
    profile_id = current_user.student_profile.id
    recipient = CircularRecipient.query.filter_by(circular_id=circular.id, student_id=profile_id, matching_status="selected").first_or_404()
    tasks = StudentTask.query.filter_by(student_id=profile_id, circular_id=circular.id).all()
    demo_sample = circular.original_filename == "innovation-grant-demo.txt"
    return render_template("student/circular_detail.html", circular=circular, tasks=tasks, recipient=recipient, demo_sample=demo_sample)


@student_bp.get("/circulars/<int:circular_id>/original")
@student_required
def download_original(circular_id: int):
    circular = _visible_circulars().filter(Circular.id == circular_id).first_or_404()
    return send_from_directory(current_app.config["UPLOAD_FOLDER"], circular.stored_file_path, as_attachment=False, download_name=circular.original_filename)


@student_bp.route("/tasks", methods=["GET"])
@student_required
def tasks():
    status = request.args.get("status", "")
    query = StudentTask.query.filter_by(student_id=current_user.student_profile.id)
    if status in {"pending", "completed"}:
        query = query.filter_by(status=status)
    return render_template("student/tasks.html", tasks=query.order_by(StudentTask.status, StudentTask.due_date).all(), status=status)


@student_bp.post("/tasks/<int:task_id>/toggle")
@student_required
def toggle_task(task_id: int):
    task = StudentTask.query.filter_by(id=task_id, student_id=current_user.student_profile.id).first_or_404()
    task.status = "completed" if task.status == "pending" else "pending"
    task.completed_at = __import__("datetime").datetime.utcnow() if task.status == "completed" else None
    db.session.commit()
    flash("Task status updated.", "success")
    return redirect(request.referrer or url_for("student.tasks"))


@student_bp.get("/profile")
@student_required
def profile():
    return render_template("student/profile.html", profile=current_user.student_profile)
