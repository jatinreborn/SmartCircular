from __future__ import annotations

from datetime import date

from sqlalchemy import update

from ..extensions import db
from ..models import AuditLog, Circular, CircularAction, Engagement, StudentProfile, StudentTask, User, utc_timestamp
from .matching import suggest_recipients


def audit(user_id: int | None, action: str, entity_type: str, entity_id: int | None, details: str = "") -> None:
    db.session.add(AuditLog(user_id=user_id, action=action, entity_type=entity_type, entity_id=entity_id, details=details))


DRAFTS = ("DRAFT", "PENDING_REVIEW")
SELECTED = {"selected", "selected_stale"}


def draft_version(circular_id, *, lock=False):
    """Every draft write records an audit row in its transaction, even within one second."""
    query = AuditLog.query.with_entities(AuditLog.id).filter_by(
        entity_type="circular", entity_id=circular_id).order_by(AuditLog.id.desc())
    row = (query.with_for_update() if lock else query).first()
    return f"{circular_id}-{row[0] if row else 0}"


def publication_issues(circular: Circular) -> list[str]:
    if circular.publication_status not in DRAFTS:
        return ["Published or archived circulars cannot be published again."]
    issues = []
    if not circular.reviewed_at or circular.processing_status != "PENDING_REVIEW":
        issues.append("Check the details and save the reviewed draft.")
    if not (circular.title or "").strip():
        issues.append("Provide a title.")
    if not (circular.generated_summary or "").strip():
        issues.append("Provide a student-facing summary.")
    if any(d.verification_status != "rejected" and
           (d.verification_status != "reviewed" or not d.deadline_date) for d in circular.deadlines):
        issues.append("Verify or reject every date.")
    if any(r.matching_status == "selected_stale" for r in circular.recipients):
        issues.append("Eligibility changed. Review and reconfirm outstanding recipient choices.")
    elif not any(r.matching_status == "selected" for r in circular.recipients):
        issues.append("Select at least one recipient.")
    return issues


def publish_circular(circular: Circular, publisher_id: int) -> None:
    actor = db.session.get(User, publisher_id)
    if not actor or not actor.is_admin or not actor.is_active:
        raise ValueError("Administrator approval is required.")
    issues = publication_issues(circular)
    if issues:
        raise ValueError(" ".join(issues))
    claimed = db.session.execute(update(Circular).where(
        Circular.id == circular.id, Circular.publication_status.in_(DRAFTS),
        Circular.processing_status == "PENDING_REVIEW", Circular.reviewed_at == circular.reviewed_at
    ).values(publication_status="PUBLISHED", processing_status="APPROVED",
             published_at=utc_timestamp(), published_by_id=publisher_id))
    if not claimed.rowcount:
        raise ValueError("Draft changed. Reload and review before publishing.")
    if circular.revision:
        previous_id = circular.revision.previous_id
        replaced = db.session.execute(update(Circular).where(
            Circular.id == previous_id, Circular.publication_status == "PUBLISHED"
        ).values(publication_status="ARCHIVED"))
        if replaced.rowcount != 1:
            raise ValueError("The previous notice is no longer current. Review the latest publication.")
        audit(publisher_id, "superseded", "circular", previous_id, f"Replaced by #{circular.id}")
    selected = {r.student_id: r for r in circular.recipients if r.matching_status == "selected"}
    students = StudentProfile.query.filter(StudentProfile.id.in_(selected)).all()
    if len(students) != len(selected):
        raise ValueError("Review missing recipient profiles.")
    for match in suggest_recipients(circular.eligibility, students):
        recipient = selected[match.student.id]
        recipient.engagement = Engagement(tracked_from_start=True)
        prefix = "Matched at publication. " if match.eligible else "Manual selection by an administrator. "
        recipient.match_reason = prefix + match.reason
    for recipient in circular.recipients:
        if recipient.matching_status != "selected":
            continue
        for action in circular.actions:
            db.session.add(StudentTask(
                student_id=recipient.student_id, circular_id=circular.id, action_id=action.id,
                task_description=action.action_description, due_date=action.due_date,
            ))
    audit(publisher_id, "published", "circular", circular.id, "Explicit administrator approval")


def archive_circular(circular: Circular, actor_id: int) -> None:
    if circular.publication_status != "PUBLISHED":
        raise ValueError("Only a published circular can be archived.")
    circular.publication_status = "ARCHIVED"
    audit(actor_id, "archived", "circular", circular.id, "Removed from student dashboards")

def edit_actions(circular, form):
    """Validate the whole checklist before changing any draft rows."""

    existing = {a.id: a for a in circular.actions}
    if "checklist" not in form:
        if "actions" not in form:
            return
        raise ValueError("Reload the editor before changing checklist items.")
    ids, texts, dates = (form.getlist(k) for k in ("action_id", "action_text", "action_due"))
    if len(ids) != len(texts) or len(ids) != len(dates):
        raise ValueError("Incomplete checklist fields.")
    rows = []
    for raw, text, day in zip(ids, texts, dates):
        action = existing.pop(int(raw), None) if len(raw) <= 10 and raw.isdecimal() else None
        if raw and not action:
            raise ValueError("Invalid or stale checklist item. Reload the draft.")
        if not text.strip():
            raise ValueError("Describe or remove each action.")
        try:
            due = date.fromisoformat(day) if day else None
        except ValueError as exc:
            raise ValueError("Enter a valid action due date or leave it blank.") from exc
        rows.append((action or CircularAction(), text.strip(), due))
    for index, (action, text, due) in enumerate(rows):
        action.action_description, action.due_date, action.sort_order = text, due, index
    circular.actions = [row[0] for row in rows]
