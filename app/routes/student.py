from __future__ import annotations

import calendar
from datetime import date, datetime, timezone

from flask import Response, Blueprint, abort, current_app, flash, redirect, render_template, request, send_from_directory, url_for
from flask_login import current_user

from ..authz import student_required
from ..extensions import db
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from ..models import Circular, Engagement, NotificationRead, StudentTask, utc_timestamp
from ..services import student_progress
from ..services.matching import rules_for
from ..services.schedule import calendar_file, notifications, schedule
from ..services.student_progress import IST, group_tasks, student_notices, visible_circulars

student_bp = Blueprint("student", __name__)


@student_bp.app_template_filter("india_time")
def india_time(timestamp: datetime) -> datetime:
    # Existing publication and completion timestamps are stored as naive UTC.
    return timestamp.replace(tzinfo=timezone.utc).astimezone(IST)


@student_bp.get("/")
@student_required
def dashboard():
    notices = student_notices(current_user.student_profile.id, include_documents=True)
    request.environ["sc.notices"] = notices
    active = [n for n in notices if not n.expired]
    groups = group_tasks(notices)
    upcoming = [item for item in groups["pending"] if item.due][:6]
    return render_template("student/dashboard.html", notices=active[:8], active_count=len(active),
                           archive_count=len(notices) - len(active), groups=groups, upcoming=upcoming, unread_count=sum(n.unread and not n.expired for n in notices))


@student_bp.get("/circulars")
@student_required
def circulars():
    search = request.args.get("q", "").strip()
    view = request.args.get("view", "active")
    if view not in {"active", "archive", "saved"}:
        view = "active"
    filters = browse_args(request.args)
    notices = student_notices(current_user.student_profile.id, search=search, include_documents=True)
    if not search:
        # Cache before filtering. Bell counts always cover all visible assignments.
        request.environ["sc.notices"] = notices
    try:
        for prefix in ("published", "due"):
            start = date.fromisoformat(filters[prefix+"_from"]) if filters.get(prefix+"_from") else None
            end = date.fromisoformat(filters[prefix+"_to"]) if filters.get(prefix+"_to") else None
            if start or end:
                def matches(n):
                    stamp = n.circular.published_at
                    day = n.deadline if prefix == "due" else (india_time(stamp).date() if stamp else None)
                    return day and (not start or day >= start) and (not end or day <= end)
                notices = list(filter(matches, notices))
    except ValueError:
        abort(400)
    if filters.get("read") in {"read", "unread"}:
        notices = [n for n in notices if n.unread == (filters["read"] == "unread")]
    if filters.get("completion"):
        notices = [n for n in notices if n.badge == filters["completion"]]
    if filters.get("bookmarked"):
        notices = [n for n in notices if n.saved]
    active = [n for n in notices if not n.expired]
    expired = [n for n in notices if n.expired]
    saved = [n for n in notices if n.saved]
    items = {"archive": expired, "active": active, "saved": saved}[view]
    order = filters.get("sort")
    if order == "nearest":
        items.sort(key=lambda n: n.deadline or date.max)
    elif order == "title":
        items.sort(key=lambda n: n.circular.title.casefold())
    elif order == "oldest":
        items.reverse()
    elif not order and view == "archive":
        items.sort(key=lambda n: n.deadline, reverse=True)
    return render_template("student/circulars.html", notices=items, view=view, filters=filters,
                           active_count=len(active), archive_count=len(expired), saved_count=len(saved),
                           unread_count=sum(n.unread for n in items), search=search)


def browse_args(values):
    keys = ("q", "read", "completion", "sort", "published_from", "published_to", "due_from", "due_to", "bookmarked")
    return {k: values[k] for k in keys if values.get(k)}



def _notice(circular_id: int):
    notices = student_notices(current_user.student_profile.id, circular_id=circular_id)
    if not notices:
        abort(404)
    return notices[0]


@student_bp.get("/circulars/<int:circular_id>")
@student_required
def circular_detail(circular_id: int):
    notice = _notice(circular_id)
    if request.method == "GET" and notice.unread:
        change_preference(notice, "open")
    back = url_for("student.circulars", view=request.args.get("view", "archive" if notice.expired else "active"),
                   **browse_args(request.args))
    return render_template("student/circular_detail.html", notice=notice, circular=notice.circular, back=back, query=browse_args(request.args),
                           rules=rules_for(notice.circular.eligibility), recipient=notice.recipient)


@student_bp.get("/circulars/<int:circular_id>/original")
@student_required
def download_original(circular_id: int):
    circular = visible_circulars(current_user.student_profile.id).filter(Circular.id == circular_id).first_or_404()
    return send_from_directory(current_app.config["UPLOAD_FOLDER"], circular.stored_file_path, as_attachment=False, download_name=circular.original_filename)


@student_bp.get("/tasks")
@student_required
def tasks():
    groups = group_tasks(all_notices())
    status = request.args.get("status", "")
    if status not in groups:
        status = ""
    items = groups[status] if status else [item for group in groups.values() for item in group]
    return render_template("student/tasks.html", tasks=items, groups=groups, status=status)


@student_bp.post("/tasks/<int:task_id>/toggle")
@student_required
def toggle_task(task_id: int):
    student_id = current_user.student_profile.id
    circular_id = visible_circulars(student_id).join(StudentTask, StudentTask.circular_id == Circular.id).filter(
        StudentTask.student_id == student_id, StudentTask.id == task_id
    ).with_entities(Circular.id).scalar()
    if circular_id is None:
        abort(404)
    notice = _notice(circular_id)
    item = next((i for i in notice.tasks if i.task.id == task_id), None)
    if not item:
        abort(404)
    if item.overdue_days:
        abort(403)
    task = item.task
    task.status = "completed" if task.status == "pending" else "pending"
    task.completed_at = utc_timestamp() if task.status == "completed" else None
    db.session.commit()
    flash("Task status updated.", "success")
    return redirect(request.referrer or url_for("student.tasks"))


@student_bp.get("/profile")
@student_required
def profile():
    return render_template("student/profile.html", profile=current_user.student_profile)

def change_preference(notice, choice):
    rid = notice.recipient.id
    if notice.recipient.engagement is None:
        try:
            with db.session.begin_nested():
                db.session.add(Engagement(recipient_id=rid))
        except IntegrityError:
            pass  # A simultaneous first opening may have created the row.
    values = {"open": {"first_opened_at": func.coalesce(Engagement.first_opened_at, utc_timestamp()),
                       "unread": False},
              "unread": {"unread": True}, "save": {"saved": True}, "remove": {"saved": False}}
    if choice not in values:
        abort(400)
    Engagement.query.filter_by(recipient_id=rid).update(values[choice], synchronize_session=False)
    db.session.commit()


@student_bp.post("/circulars/<int:circular_id>/preference")
@student_required
def preference(circular_id):
    choice = request.form.get("choice")
    if choice not in ("unread", "save", "remove"):
        abort(400)
    notice = _notice(circular_id)
    change_preference(notice, choice)
    view = request.args.get("view", "archive" if notice.expired else "active")
    if choice == "unread":
        return redirect(url_for("student.circulars", view=view, **browse_args(request.args)))
    return redirect(url_for("student.circular_detail", circular_id=circular_id, view=view, **browse_args(request.args)))

def all_notices():
    if "sc.notices" not in request.environ:
        request.environ["sc.notices"] = student_notices(current_user.student_profile.id)
    return request.environ["sc.notices"]


def alerts():
    if "sc.alerts" not in request.environ:
        request.environ["sc.alerts"] = notifications(all_notices(), student_progress.india_today())
    return request.environ["sc.alerts"]


@student_bp.context_processor
def bell():
    if current_user.is_authenticated and current_user.role == "student" and current_user.student_profile:
        return {"alert_count": sum(not item.read for item in alerts())}
    return {}


@student_bp.get("/calendar")
@student_required
def calendar_view():
    today = student_progress.india_today()
    try:
        month = date.fromisoformat(request.args.get("month", today.strftime("%Y-%m")) + "-01")
        if month.year not in range(2, 9999):
            raise ValueError
    except ValueError:
        abort(400)
    agenda = request.args.get("view") == "agenda"
    kind = request.args.get("kind", "")
    events = [e for e in schedule(all_notices()) if not kind or kind in (e.kind, e.status)]
    days = calendar.Calendar().monthdatescalendar(month.year, month.month)
    shown = [e for e in events if e.day >= today] if agenda else [
        e for e in events if e.day.replace(day=1) == month]
    by_day = {}
    for e in shown:
        by_day.setdefault(e.day, []).append(e)
    return render_template("student/calendar.html", today=today, month=month, agenda=agenda, kind=kind,
                           weeks=days, by_day=by_day, events=shown, previous=days[0][0].replace(day=1)
                           if days[0][0] < month else date.fromordinal(month.toordinal()-1),
                           following=date.fromordinal(month.toordinal()+31))


@student_bp.get("/calendar/<uid>.ics")
@student_required
def download_event(uid):
    for event in schedule(all_notices()):
        if event.uid == uid:
            return Response(calendar_file(event), mimetype="text/calendar",
                            headers={"Content-Disposition": f'attachment; filename="{uid}.ics"'})
    abort(404)


@student_bp.get("/notifications")
@student_required
def inbox():
    return render_template("student/inbox.html", alerts=alerts())


@student_bp.post("/notifications/read")
@student_required
def read_alert():
    target = request.form.get("target")
    matches = [a for a in alerts() if target == "all" or a.uid == target]
    if not matches and target != "all":
        abort(404)
    for item in matches:
        if item.read:
            continue
        try:
            with db.session.begin_nested():
                db.session.add(NotificationRead(recipient_id=item.notice.recipient.id, event_key=item.key))
        except IntegrityError:
            continue
    db.session.commit()
    return redirect(url_for("student.inbox"))
