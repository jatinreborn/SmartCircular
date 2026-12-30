"""Database entities for the review-first circular workflow."""
from __future__ import annotations

from datetime import datetime, timezone

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from .extensions import db, login_manager


def utc_timestamp() -> datetime:
    """Match existing naive UTC values on SQLite and MySQL."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class TimestampMixin:
    created_at = db.Column(db.DateTime, nullable=False, default=utc_timestamp)
    updated_at = db.Column(db.DateTime, nullable=False, default=utc_timestamp, onupdate=utc_timestamp)


class User(UserMixin, TimestampMixin, db.Model):
    __tablename__ = "users"
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, index=True)  # admin | student
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    student_profile = db.relationship("StudentProfile", back_populates="user", uselist=False, cascade="all, delete-orphan")

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


@login_manager.user_loader
def load_user(user_id: str):
    return db.session.get(User, int(user_id))


class StudentProfile(TimestampMixin, db.Model):
    __tablename__ = "student_profiles"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, unique=True)
    full_name = db.Column(db.String(160), nullable=False)
    usn = db.Column(db.String(40), unique=True, nullable=False, index=True)
    branch = db.Column(db.String(60), nullable=False, index=True)
    semester = db.Column(db.Integer, nullable=False, index=True)
    academic_year = db.Column(db.String(30), nullable=False)
    section = db.Column(db.String(10), nullable=True)
    cgpa = db.Column(db.Float, nullable=True)
    user = db.relationship("User", back_populates="student_profile")
    recipients = db.relationship("CircularRecipient", back_populates="student")


class Circular(TimestampMixin, db.Model):
    __tablename__ = "circulars"
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(255), nullable=False)
    description = db.Column(db.Text, nullable=True)
    original_filename = db.Column(db.String(255), nullable=False)
    stored_file_path = db.Column(db.String(255), nullable=False, unique=True)
    content_hash = db.Column(db.String(64), nullable=True, index=True)
    source_type = db.Column(db.String(30), nullable=False)
    extracted_text = db.Column(db.Text, nullable=True)
    generated_summary = db.Column(db.Text, nullable=True)
    detailed_summary = db.Column(db.Text, nullable=True)
    ai_mode = db.Column(db.String(30), nullable=True)
    processing_status = db.Column(db.String(30), nullable=False, default="UPLOADED", index=True)
    publication_status = db.Column(db.String(30), nullable=False, default="DRAFT", index=True)
    uploaded_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    reviewed_at = db.Column(db.DateTime, nullable=True)
    published_at = db.Column(db.DateTime, nullable=True)
    published_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    uploader = db.relationship("User", foreign_keys=[uploaded_by_id])
    publisher = db.relationship("User", foreign_keys=[published_by_id])
    eligibility = db.relationship("CircularEligibility", back_populates="circular", uselist=False, cascade="all, delete-orphan")
    deadlines = db.relationship("CircularDeadline", back_populates="circular", cascade="all, delete-orphan", order_by="CircularDeadline.deadline_date")
    document_requirements = db.relationship("CircularDocumentRequirement", back_populates="circular", cascade="all, delete-orphan")
    actions = db.relationship("CircularAction", back_populates="circular", cascade="all, delete-orphan", order_by="CircularAction.sort_order")
    recipients = db.relationship("CircularRecipient", back_populates="circular", cascade="all, delete-orphan")
    signature = db.relationship("SignatureReview", uselist=False, cascade="all, delete-orphan")


class SignatureReview(db.Model):
    __tablename__ = "signature_reviews"
    circular_id = db.Column(db.Integer, db.ForeignKey("circulars.id", ondelete="CASCADE"), primary_key=True)
    result = db.Column(db.String(40), nullable=False, default="Manual review required")
    evidence = db.Column(db.Text)
    authority = db.Column(db.String(60))
    preview = db.deferred(db.Column(db.LargeBinary))
    decision = db.Column(db.String(10))


class CircularEligibility(db.Model):
    __tablename__ = "circular_eligibilities"
    id = db.Column(db.Integer, primary_key=True)
    circular_id = db.Column(db.Integer, db.ForeignKey("circulars.id"), nullable=False, unique=True)
    branches_csv = db.Column(db.String(500), nullable=True)
    semesters_csv = db.Column(db.String(100), nullable=True)
    academic_years_csv = db.Column(db.String(200), nullable=True)
    minimum_cgpa = db.Column(db.Float, nullable=True)
    maximum_cgpa = db.Column(db.Float, nullable=True)
    exclusions = db.Column(db.Text, nullable=True)
    source_text = db.Column(db.Text, nullable=True)
    verification_status = db.Column(db.String(30), nullable=False, default="needs_review")
    circular = db.relationship("Circular", back_populates="eligibility")


class CircularDeadline(db.Model):
    __tablename__ = "circular_deadlines"
    id = db.Column(db.Integer, primary_key=True)
    circular_id = db.Column(db.Integer, db.ForeignKey("circulars.id"), nullable=False, index=True)
    deadline_type = db.Column(db.String(40), nullable=False)
    deadline_date = db.Column(db.Date, nullable=True)
    description = db.Column(db.String(255), nullable=True)
    source_text = db.Column(db.Text, nullable=True)
    confidence = db.Column(db.String(15), nullable=False, default="low")
    verification_status = db.Column(db.String(30), nullable=False, default="needs_review")
    circular = db.relationship("Circular", back_populates="deadlines")


class CircularDocumentRequirement(db.Model):
    __tablename__ = "circular_document_requirements"
    id = db.Column(db.Integer, primary_key=True)
    circular_id = db.Column(db.Integer, db.ForeignKey("circulars.id"), nullable=False, index=True)
    document_name = db.Column(db.String(160), nullable=False)
    description = db.Column(db.Text, nullable=True)
    source_text = db.Column(db.Text, nullable=True)
    verification_status = db.Column(db.String(30), nullable=False, default="needs_review")
    circular = db.relationship("Circular", back_populates="document_requirements")


class CircularAction(db.Model):
    __tablename__ = "circular_actions"
    id = db.Column(db.Integer, primary_key=True)
    circular_id = db.Column(db.Integer, db.ForeignKey("circulars.id"), nullable=False, index=True)
    action_description = db.Column(db.Text, nullable=False)
    action_type = db.Column(db.String(40), nullable=False, default="action")
    due_date = db.Column(db.Date, nullable=True)
    source_text = db.Column(db.Text, nullable=True)
    sort_order = db.Column(db.Integer, nullable=False, default=0)
    circular = db.relationship("Circular", back_populates="actions")


class CircularRecipient(db.Model):
    __tablename__ = "circular_recipients"
    __table_args__ = (db.UniqueConstraint("circular_id", "student_id", name="uq_circular_student"),)
    id = db.Column(db.Integer, primary_key=True)
    circular_id = db.Column(db.Integer, db.ForeignKey("circulars.id"), nullable=False, index=True)
    student_id = db.Column(db.Integer, db.ForeignKey("student_profiles.id"), nullable=False, index=True)
    match_reason = db.Column(db.Text, nullable=True)
    matching_status = db.Column(db.String(30), nullable=False, default="suggested")  # suggested|selected|removed
    created_at = db.Column(db.DateTime, nullable=False, default=utc_timestamp)
    circular = db.relationship("Circular", back_populates="recipients")
    student = db.relationship("StudentProfile", back_populates="recipients")


class StudentTask(TimestampMixin, db.Model):
    __tablename__ = "student_tasks"
    __table_args__ = (db.UniqueConstraint("student_id", "circular_id", "action_id", name="uq_student_circular_action"),)
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("student_profiles.id"), nullable=False, index=True)
    circular_id = db.Column(db.Integer, db.ForeignKey("circulars.id"), nullable=False, index=True)
    action_id = db.Column(db.Integer, db.ForeignKey("circular_actions.id"), nullable=True)
    task_description = db.Column(db.Text, nullable=False)
    due_date = db.Column(db.Date, nullable=True)
    status = db.Column(db.String(20), nullable=False, default="pending", index=True)
    completed_at = db.Column(db.DateTime, nullable=True)
    student = db.relationship("StudentProfile")
    circular = db.relationship("Circular")
    action = db.relationship("CircularAction")


class AuditLog(db.Model):
    __tablename__ = "audit_logs"
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True, index=True)
    action = db.Column(db.String(100), nullable=False, index=True)
    entity_type = db.Column(db.String(50), nullable=False)
    entity_id = db.Column(db.Integer, nullable=True, index=True)
    details = db.Column(db.Text, nullable=True)
    timestamp = db.Column(db.DateTime, nullable=False, default=utc_timestamp, index=True)
    user = db.relationship("User")

class Engagement(db.Model):
    """Personal preferences and the first observed opening of one assignment."""
    __tablename__ = "recipient_engagement"
    recipient_id = db.Column(db.Integer, db.ForeignKey("circular_recipients.id", ondelete="CASCADE"), primary_key=True)
    first_opened_at = db.Column(db.DateTime)
    unread = db.Column(db.Boolean, nullable=False, default=True)
    saved = db.Column(db.Boolean, nullable=False, default=False)
    tracked_from_start = db.Column(db.Boolean, nullable=False, default=False)


class NotificationRead(db.Model):
    __tablename__ = "notification_reads"
    recipient_id = db.Column(db.Integer, db.ForeignKey("circular_recipients.id", ondelete="CASCADE"), primary_key=True)
    event_key = db.Column(db.String(100), primary_key=True)


class Revision(db.Model):
    __tablename__ = "circular_revisions"
    circular_id = db.Column(db.Integer, db.ForeignKey("circulars.id"), primary_key=True)
    previous_id = db.Column(db.Integer, db.ForeignKey("circulars.id"), nullable=False, index=True)


CircularRecipient.engagement = db.relationship(Engagement, uselist=False, cascade="all, delete-orphan")
CircularRecipient.reads = db.relationship(NotificationRead, cascade="all, delete-orphan")
Circular.revision = db.relationship(Revision, foreign_keys=[Revision.circular_id], uselist=False,
                                    cascade="all, delete-orphan")
