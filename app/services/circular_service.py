from __future__ import annotations

from datetime import datetime

from sqlalchemy import select

from ..extensions import db
from ..models import AuditLog, Circular, CircularRecipient, StudentTask


def audit(user_id: int | None, action: str, entity_type: str, entity_id: int | None, details: str = "") -> None:
    db.session.add(AuditLog(user_id=user_id, action=action, entity_type=entity_type, entity_id=entity_id, details=details))


def publish_circular(circular: Circular, publisher_id: int) -> None:
    if circular.publication_status == "PUBLISHED":
        raise ValueError("This circular has already been published.")
    selected = [recipient for recipient in circular.recipients if recipient.matching_status == "selected"]
    if not selected:
        raise ValueError("Select at least one recipient before publishing.")
    if not circular.generated_summary:
        raise ValueError("Review and save a summary before publishing.")
    circular.publication_status = "PUBLISHED"
    circular.processing_status = "APPROVED"
    circular.published_at = datetime.utcnow()
    circular.published_by_id = publisher_id
    circular.reviewed_at = datetime.utcnow()
    for recipient in selected:
        for action in circular.actions:
            exists = db.session.scalar(select(StudentTask).where(
                StudentTask.student_id == recipient.student_id,
                StudentTask.circular_id == circular.id,
                StudentTask.action_id == action.id,
            ))
            if not exists:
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
