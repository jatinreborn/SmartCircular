"""Calendar events and notifications derived from authorized student notices."""
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone


@dataclass(frozen=True)
class Event:
    notice: object
    day: date
    key: str
    kind: str
    title: str
    status: str = ""

    @property
    def uid(self):
        return f"{self.notice.recipient.id}-{self.key}"

    @property
    def task_anchor(self):
        return "-".join(self.key.split("-")[:2]) if self.key.startswith("task-") else None

    @property
    def read(self):
        return any(r.event_key == self.key for r in self.notice.recipient.reads)


def schedule(notices):
    events = []
    for notice in notices:
        task_dates = set()
        for item in notice.tasks:
            if item.due:
                task_dates.add(item.due)
                events.append(Event(notice, item.due, f"task-{item.task.id}", "Action",
                                    item.task.task_description, item.status))
        kinds = {"submission_deadline": "Submission", "event_date": "Event", "exam_date": "Exam"}
        for row in notice.display_dates:
            kind = kinds.get(row.deadline_type)
            if not kind or row.verification_status != "reviewed":
                continue
            if kind == "Submission" and row.deadline_date in task_dates:
                continue
            events.append(Event(notice, row.deadline_date, f"date-{row.id}", kind,
                                row.description or notice.circular.title))
    return sorted(events, key=lambda e: (e.day, e.key))


def notifications(notices, today):
    from .student_progress import IST
    alerts = []
    for n in notices:
        published = n.circular.published_at
        if published:
            day = published.replace(tzinfo=timezone.utc).astimezone(IST).date()
            kind = "Revised notice" if n.circular.revision else "New circular"
            if kind == "New circular" and (today - day).days > 7:
                kind = "Assigned circular"
            alerts.append(Event(n, day, "assigned", kind, n.circular.title))
    for event in schedule(notices):
        if event.kind not in ("Action", "Submission") or event.status == "completed":
            continue
        days = (event.day - today).days
        if days > 7 or (days < 0 and event.kind != "Action"):
            continue
        kind = "Missed action" if days < 0 else "Due today" if days == 0 else "Upcoming deadline"
        alerts.append(Event(event.notice, event.day, event.key + "-" + kind.replace(" ", "-"),
                            kind, event.title, event.status))
    return sorted(alerts, key=lambda a: (a.read, abs((today - a.day).days), a.uid))


def calendar_file(event):
    def escape(value):
        return value.replace("\\", "\\\\").replace("\r", "").replace("\n", "\\n").replace(",", "\\,").replace(";", "\\;")

    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//SmartCircular//Student Calendar//EN",
             "BEGIN:VEVENT", f"UID:{event.uid}@smartcircular.invalid",
             "DTSTAMP:" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"),
             "DTSTART;VALUE=DATE:" + event.day.strftime("%Y%m%d"),
             "SUMMARY:" + escape(event.kind + " · " + event.title),
             "DESCRIPTION:" + escape(event.notice.circular.title), "END:VEVENT", "END:VCALENDAR"]
    folded = []
    for line in lines:
        part = ""
        for char in line:
            if len((part + char).encode()) > 75:
                folded.append(part)
                part = " "
            part += char
        folded.append(part)
    return "\r\n".join(folded) + "\r\n"
