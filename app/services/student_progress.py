"""Read-only student views over published assignments and saved checklist progress."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import or_
from sqlalchemy.orm import defer, joinedload, selectinload

from ..models import Circular, CircularDeadline, CircularRecipient, StudentTask

try:
    IST = ZoneInfo("Asia/Kolkata")
except ZoneInfoNotFoundError:
    # Windows may have no IANA database. Modern Indian dates use UTC+05:30 year-round.
    IST = timezone(timedelta(hours=5, minutes=30), "Asia/Kolkata")


def india_today(now: datetime | None = None) -> date:
    return (now or datetime.now(IST)).astimezone(IST).date()


def visible_circulars(student_id: int):
    return Circular.query.join(CircularRecipient).filter(
        CircularRecipient.student_id == student_id,
        CircularRecipient.matching_status == "selected",
        Circular.publication_status == "PUBLISHED",
    )


@dataclass(frozen=True)
class TaskProgress:
    task: StudentTask
    title: str
    due: date | None
    days_until: int | None

    @property
    def overdue_days(self) -> int:
        return max(0, -(self.days_until or 0))

    @property
    def status(self) -> str:
        if self.task.status == "completed":
            return "completed"
        return "missed" if self.overdue_days else "pending"


@dataclass(frozen=True)
class NoticeProgress:
    circular: Circular
    recipient: CircularRecipient
    deadline: date | None
    expired: bool
    tasks: list[TaskProgress]

    @property
    def unread(self):
        return not self.recipient.engagement or self.recipient.engagement.unread

    @property
    def saved(self):
        return bool(self.recipient.engagement and self.recipient.engagement.saved)

    @property
    def display_dates(self) -> list[CircularDeadline]:
        return [d for d in self.circular.deadlines if d.deadline_date and d.verification_status != "rejected"]

    @property
    def completed(self) -> int:
        return sum(item.status == "completed" for item in self.tasks)

    @property
    def badge(self) -> str:
        if not self.tasks:
            return "Informational"
        if self.completed == len(self.tasks):
            return "Completed"
        return "Partially Completed" if self.completed else "Missed"


def classify(circular: Circular, recipient: CircularRecipient, tasks: list[StudentTask],
             today: date) -> NoticeProgress:
    # Publication alone does not verify extracted dates. Explicit action dates
    # and this recipient's saved task dates can extend the final deadline.
    dates = [d.deadline_date for d in circular.deadlines
             if d.deadline_type == "submission_deadline" and d.verification_status == "reviewed"]
    dates.extend(action.due_date for action in circular.actions)
    dates.extend(task.due_date for task in tasks)
    deadline = max((d for d in dates if d is not None), default=None)
    items = []
    for task in tasks:
        due = task.due_date or deadline
        days = (due - today).days if due else None
        items.append(TaskProgress(task, circular.title, due, days))
    return NoticeProgress(circular, recipient, deadline, deadline is not None and deadline < today, items)


def student_notices(student_id: int, *, search: str = "", circular_id: int | None = None,
                    include_documents: bool = False) -> list[NoticeProgress]:
    """Batch load the same selected notices and personal tasks for all student pages."""
    today = india_today()
    query = visible_circulars(student_id)
    if circular_id is not None:
        query = query.filter(Circular.id == circular_id)
    if search:
        query = query.filter(or_(Circular.title.ilike(f"%{search}%"),
                                 Circular.generated_summary.ilike(f"%{search}%")))

    tasks = defaultdict(list)
    visible_ids = query.with_entities(Circular.id).statement
    for task in StudentTask.query.filter(
        StudentTask.student_id == student_id, StudentTask.circular_id.in_(visible_ids)
    ).order_by(StudentTask.id):
        tasks[task.circular_id].append(task)

    query = query.add_columns(CircularRecipient).options(
        selectinload(CircularRecipient.reads), joinedload(CircularRecipient.engagement), joinedload(Circular.revision),
        defer(Circular.extracted_text), defer(Circular.detailed_summary),
        selectinload(Circular.deadlines), selectinload(Circular.actions)
    )
    if include_documents:
        query = query.options(selectinload(Circular.document_requirements))
    rows = query.order_by(Circular.published_at.desc(), Circular.id.desc())
    return [classify(c, recipient, tasks[c.id], today) for c, recipient in rows]


def group_tasks(notices: list[NoticeProgress]) -> dict[str, list[TaskProgress]]:
    groups = {"pending": [], "completed": [], "missed": []}
    for notice in notices:
        for item in notice.tasks:
            groups[item.status].append(item)
    for status, items in groups.items():
        items.sort(key=lambda item: item.due or date.max, reverse=status == "missed")
    return groups
