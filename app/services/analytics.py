"""Aggregate approved assignments only. Each student/circular pair counts once."""
import csv
import io
from collections import defaultdict
from datetime import date, timezone

from sqlalchemy.orm import joinedload, load_only, selectinload

from ..models import Circular, CircularAction, CircularDeadline, CircularRecipient, StudentTask
from . import student_progress
from .student_progress import IST, classify


def aggregate(filters):
    start, end = (date.fromisoformat(filters[k]) if filters.get(k) else None for k in ("start","end"))
    if start and end and start > end:
        raise ValueError("Invalid date range")
    query = Circular.query.filter(Circular.publication_status.in_(["PUBLISHED","ARCHIVED"]))
    choices = query.with_entities(Circular.id, Circular.title, Circular.publication_status).order_by(Circular.title).all()
    if filters.get("notice"):
        key = int(filters["notice"])
        if not 1 <= key <= 2147483647:
            raise ValueError("Invalid circular ID")
        query = query.filter_by(id=key)
    else:
        query = query.filter_by(publication_status="PUBLISHED")
    records = query.options(
        load_only(Circular.id, Circular.title, Circular.published_at),
        selectinload(Circular.actions).load_only(CircularAction.due_date),
        selectinload(Circular.deadlines).load_only(CircularDeadline.deadline_date,
            CircularDeadline.deadline_type, CircularDeadline.verification_status),
    ).all()
    tasks = defaultdict(list)
    for task in StudentTask.query.options(load_only(
            StudentTask.circular_id, StudentTask.student_id, StudentTask.due_date,
            StudentTask.status)).filter(StudentTask.circular_id.in_(query.with_entities(Circular.id).statement)):
        tasks[task.circular_id, task.student_id].append(task)
    recipients = defaultdict(list)
    for r in CircularRecipient.query.filter(CircularRecipient.matching_status=="selected",
            CircularRecipient.circular_id.in_(query.with_entities(Circular.id).statement)).options(
            joinedload(CircularRecipient.student), joinedload(CircularRecipient.engagement)):
        recipients[r.circular_id].append(r)
    metrics = dict.fromkeys(("notices","assignments","tracked","opened","unknown","actions","completed",
                             "missed","pending","full","partial","none","informational"), 0)
    groups = {label: defaultdict(lambda: [0,0,0]) for label in ("Branch","Semester")}
    months = defaultdict(int)
    viewers = set()
    today = student_progress.india_today()
    for c in records:
        stamp = c.published_at.replace(tzinfo=timezone.utc).astimezone(IST).date() if c.published_at else None
        if (start and (not stamp or stamp < start)) or (end and (not stamp or stamp > end)):
            continue
        included = not (filters.get("branch") or filters.get("semester"))
        for r in recipients[c.id]:
            s = r.student
            if filters.get("branch") and s.branch.casefold() != filters["branch"].strip().casefold():
                continue
            if filters.get("semester") and str(s.semester) != filters["semester"]:
                continue
            included = True
            metrics["assignments"] += 1
            e = r.engagement
            opened = bool(e and e.first_opened_at)
            tracked = bool(e and e.tracked_from_start)
            if opened:
                viewers.add(s.id)
            metrics["tracked"] += tracked
            metrics["opened"] += tracked and opened
            metrics["unknown"] += not tracked and not opened
            for name, key in [("Branch", s.branch), ("Semester", str(s.semester))]:
                counts = groups[name][key]
                counts[0] += tracked and opened
                counts[1] += tracked
                counts[2] += 1
            notice = classify(c, r, tasks[c.id,s.id], today)
            metrics["actions"] += len(notice.tasks)
            for item in notice.tasks:
                metrics[item.status] += 1
            outcome = {"Completed":"full","Partially Completed":"partial","Informational":"informational","Missed":"none"}
            metrics[outcome[notice.badge]] += 1
        if included:
            metrics["notices"] += 1
            months[stamp.strftime("%Y-%m") if stamp else "Unknown"] += 1
    metrics["unique_viewers"] = len(viewers)
    metrics["unopened"] = metrics["tracked"] - metrics["opened"]
    return dict(m=metrics, groups=groups, months=dict(sorted(months.items())), choices=choices)


def csv_report(m, groups, months, **kwargs):
    stream = io.StringIO()
    writer = csv.writer(stream)
    writer.writerow(["Metric","Count"])
    writer.writerows(m.items())
    writer.writerow(["Group","Label","Opened (tracked)","Tracked","Assignments"])
    for name, data in groups.items():
        for key, counts in data.items():
            label = "'" + key if key.lstrip()[:1] in ("=", "+", "-", "@") or key.startswith(("\r","\n","\t")) else key
            writer.writerow([name, label, *counts])
    writer.writerow(["Publication month","Circulars"])
    writer.writerows(months.items())
    return stream.getvalue()
