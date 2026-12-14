from __future__ import annotations

import hashlib
import os
import uuid
from datetime import date, datetime
from pathlib import Path

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, send_from_directory, url_for
from flask_login import current_user
from sqlalchemy import desc, func, or_
from werkzeug.utils import secure_filename

from ..ai import AIAnalysisError, analyze_circular
from ..ai.service import local_fallback_analysis
from ..authz import admin_required
from ..extensions import db
from ..models import (AuditLog, Circular, CircularAction, CircularDeadline,
                      CircularDocumentRequirement, CircularEligibility,
                      CircularRecipient, StudentProfile, User)
from ..services.circular_service import archive_circular, audit, publish_circular
from ..services.document_processor import DocumentProcessingError, extract_document
from ..services.information_extractor import extract_candidates
from ..services.matching import suggest_recipients

admin_bp = Blueprint("admin", __name__)


@admin_bp.get("/")
@admin_required
def dashboard():
    stats = {
        "total": Circular.query.count(),
        "published": Circular.query.filter_by(publication_status="PUBLISHED").count(),
        "review": Circular.query.filter(Circular.publication_status.in_(["DRAFT", "PENDING_REVIEW"])).count(),
        "students": StudentProfile.query.count(),
    }
    recent = Circular.query.order_by(desc(Circular.updated_at)).limit(6).all()
    return render_template("admin/dashboard.html", stats=stats, recent=recent)


@admin_bp.route("/circulars", methods=["GET"])
@admin_required
def circulars():
    query = Circular.query
    search = request.args.get("q", "").strip()
    status = request.args.get("status", "").strip()
    if search:
        query = query.filter(Circular.title.ilike(f"%{search}%"))
    if status:
        query = query.filter_by(publication_status=status)
    page = query.order_by(desc(Circular.updated_at)).paginate(page=request.args.get("page", 1, type=int), per_page=12, error_out=False)
    return render_template("admin/circulars.html", page=page, search=search, status=status)


@admin_bp.route("/circulars/upload", methods=["GET", "POST"])
@admin_required
def upload_circular():
    if request.method == "GET":
        return render_template("admin/upload.html")
    upload = request.files.get("document")
    if not upload or not upload.filename:
        flash("Choose a PDF, image, or text file to upload.", "danger")
        return redirect(request.url)
    filename = secure_filename(upload.filename)
    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if extension not in current_app.config["ALLOWED_EXTENSIONS"]:
        flash("Unsupported file type. Upload PDF, PNG, JPG/JPEG, or TXT.", "danger")
        return redirect(request.url)
    contents = upload.read()
    if not contents:
        flash("The uploaded file is empty.", "danger")
        return redirect(request.url)
    digest = hashlib.sha256(contents).hexdigest()
    # Avoid repeat uploads by the same filename/content pair without relying on user-controlled paths.
    existing = Circular.query.filter_by(content_hash=digest).first()
    if existing:
        flash("This exact file was already uploaded. Open the existing circular instead.", "warning")
        return redirect(url_for("admin.review_circular", circular_id=existing.id))
    storage_name = f"{uuid.uuid4().hex}.{extension}"
    destination = Path(current_app.config["UPLOAD_FOLDER"]) / storage_name
    destination.write_bytes(contents)
    try:
        extraction = extract_document(str(destination), extension, current_app.config["TESSERACT_CMD"])
    except DocumentProcessingError as exc:
        circular = Circular(title=request.form.get("title", "Untitled circular").strip() or "Untitled circular", original_filename=filename,
                            stored_file_path=storage_name, source_type=extension, extracted_text=None, processing_status="FAILED",
                            publication_status="DRAFT", uploaded_by_id=current_user.id)
        db.session.add(circular)
        audit(current_user.id, "upload_failed", "circular", None, str(exc))
        db.session.commit()
        flash(str(exc), "danger")
        return redirect(url_for("admin.review_circular", circular_id=circular.id))
    candidates = extract_candidates(extraction.text)
    title = request.form.get("title", "").strip() or candidates.title or filename
    circular = Circular(title=title, original_filename=filename, stored_file_path=storage_name, source_type=extraction.source_type,
                        content_hash=digest, extracted_text=extraction.text, processing_status="TEXT_EXTRACTED",
                        publication_status="PENDING_REVIEW", uploaded_by_id=current_user.id)
    db.session.add(circular)
    db.session.flush()
    _store_candidates(circular, candidates)
    # Keep upload focused on file extraction and deterministic field detection.
    # Gemini is triggered from the review workspace, after this transaction has
    # committed, so a slow provider request cannot hold a SQLite write lock.
    audit(current_user.id, "uploaded", "circular", circular.id, f"{extraction.source_type}; {', '.join(extraction.warnings)}")
    db.session.commit()
    flash("Text extracted and draft saved. Generate the summary from the review workspace when ready.", "success")
    return redirect(url_for("admin.review_circular", circular_id=circular.id))


@admin_bp.route("/circulars/<int:circular_id>/review", methods=["GET", "POST"])
@admin_required
def review_circular(circular_id: int):
    circular = db.get_or_404(Circular, circular_id)
    if request.method == "POST":
        if circular.publication_status == "PUBLISHED":
            flash("Published circulars are immutable. Archive this notice and upload a reviewed revision instead.", "warning")
            return redirect(url_for("admin.review_circular", circular_id=circular.id))
        circular.title = request.form.get("title", "").strip() or circular.title
        circular.generated_summary = request.form.get("summary", "").strip()
        circular.detailed_summary = request.form.get("detailed_summary", "").strip()
        criteria = circular.eligibility or CircularEligibility(circular=circular)
        criteria.branches_csv = ",".join(request.form.getlist("branches"))
        criteria.semesters_csv = ",".join(request.form.getlist("semesters"))
        minimum_cgpa = _number_or_none(request.form.get("minimum_cgpa", "")) if request.form.get("min_cgpa_enabled") == "yes" else None
        maximum_cgpa = _number_or_none(request.form.get("maximum_cgpa", "")) if request.form.get("max_cgpa_enabled") == "yes" else None
        if minimum_cgpa is not None and maximum_cgpa is not None and minimum_cgpa > maximum_cgpa:
            flash("Minimum CGPA cannot be greater than maximum CGPA.", "danger")
            return redirect(url_for("admin.review_circular", circular_id=circular.id))
        criteria.minimum_cgpa = minimum_cgpa
        criteria.maximum_cgpa = maximum_cgpa
        criteria.exclusions = None
        criteria.verification_status = "reviewed"
        for item in list(circular.document_requirements):
            db.session.delete(item)
        for line in _lines(request.form.get("documents", "")):
            db.session.add(CircularDocumentRequirement(circular=circular, document_name=line, verification_status="reviewed"))
        for item in list(circular.actions):
            db.session.delete(item)
        for index, line in enumerate(_lines(request.form.get("actions", ""))):
            db.session.add(CircularAction(circular=circular, action_description=line, sort_order=index))
        circular.reviewed_at = datetime.utcnow()
        circular.processing_status = "PENDING_REVIEW"
        audit(current_user.id, "review_saved", "circular", circular.id)
        db.session.commit()
        flash("Review draft saved. Publication still requires explicit confirmation.", "success")
        return redirect(url_for("admin.review_circular", circular_id=circular.id))
    branch_options = [row[0] for row in db.session.query(StudentProfile.branch).distinct().order_by(StudentProfile.branch).all()]
    semester_options = [row[0] for row in db.session.query(StudentProfile.semester).distinct().order_by(StudentProfile.semester).all()]
    suggestions = suggest_recipients(circular.eligibility, StudentProfile.query.order_by(StudentProfile.full_name).all())
    return render_template("admin/review.html", circular=circular, suggestions=suggestions,
                           branch_options=branch_options, semester_options=semester_options)


@admin_bp.post("/circulars/<int:circular_id>/analyze")
@admin_required
def rerun_analysis(circular_id: int):
    circular = db.get_or_404(Circular, circular_id)
    if circular.publication_status == "PUBLISHED":
        flash("Published circulars cannot be regenerated. Create a reviewed revision instead.", "warning")
        return redirect(url_for("admin.review_circular", circular_id=circular.id))
    if not circular.extracted_text:
        flash("Analysis cannot run until text extraction succeeds.", "danger")
        return redirect(url_for("admin.review_circular", circular_id=circular.id))
    candidates = extract_candidates(circular.extracted_text)
    try:
        analysis, mode = analyze_circular(circular.extracted_text, candidates)
    except AIAnalysisError as exc:
        # Keep the workflow usable when the configured AI provider is rate-limited or unavailable.
        # The fallback only selects source sentences; it does not invent facts.
        analysis = local_fallback_analysis(circular.extracted_text)
        mode = "local_fallback"
        circular.generated_summary = analysis.summary
        circular.detailed_summary = analysis.detailed_summary
        circular.ai_mode = mode
        circular.processing_status = "ANALYZED"
        audit(current_user.id, "analysis_fallback", "circular", circular.id, str(exc))
        db.session.commit()
        provider_label = current_app.config["AI_PROVIDER"].title()\n        flash(f"{provider_label} is unavailable. A source-based local draft was prepared instead; verify it against the original notice.", "warning")
    else:
        circular.generated_summary = analysis.summary
        circular.detailed_summary = analysis.detailed_summary
        circular.ai_mode = mode
        circular.processing_status = "ANALYZED"
        audit(current_user.id, "analysis_regenerated", "circular", circular.id, mode)
        db.session.commit()
        flash(f"Analysis regenerated using {mode} mode. Review it before publication.", "success")
    return redirect(url_for("admin.review_circular", circular_id=circular.id))


@admin_bp.post("/circulars/<int:circular_id>/deadlines/<int:deadline_id>")
@admin_required
def update_deadline(circular_id: int, deadline_id: int):
    circular = db.get_or_404(Circular, circular_id)
    if circular.publication_status == "PUBLISHED":
        flash("Published circular dates cannot be changed. Create a reviewed revision instead.", "warning")
        return redirect(url_for("admin.review_circular", circular_id=circular.id))

    deadline = db.get_or_404(CircularDeadline, deadline_id)
    if deadline.circular_id != circular.id:
        abort(404)

    raw_date = request.form.get("deadline_date", "").strip()
    try:
        deadline.deadline_date = date.fromisoformat(raw_date) if raw_date else None
    except ValueError:
        flash("Enter a valid date.", "danger")
        return redirect(url_for("admin.review_circular", circular_id=circular.id))

    deadline_type = request.form.get("deadline_type", "").strip()
    if deadline_type not in {"submission_deadline", "event_date"}:
        flash("Choose a valid date type.", "danger")
        return redirect(url_for("admin.review_circular", circular_id=circular.id))

    deadline.deadline_type = deadline_type
    deadline.description = request.form.get("description", "").strip()[:255] or None
    deadline.verification_status = "reviewed"
    audit(current_user.id, "deadline_edited", "circular", circular.id, f"Updated date candidate {deadline.id}")
    db.session.commit()
    flash("Date updated and marked as verified. Check it against the original notice before publication.", "success")
    return redirect(url_for("admin.review_circular", circular_id=circular.id))


@admin_bp.route("/circulars/<int:circular_id>/recipients", methods=["GET", "POST"])
@admin_required
def recipients(circular_id: int):
    circular = db.get_or_404(Circular, circular_id)
    if circular.publication_status == "PUBLISHED":
        flash("Published recipient lists are immutable. Archive and publish a reviewed revision if needed.", "warning")
        return redirect(url_for("admin.review_circular", circular_id=circular.id))
    student_query, filters = _filtered_students(StudentProfile.query)
    students = student_query.order_by(StudentProfile.branch, StudentProfile.semester, StudentProfile.full_name).all()
    suggested = {result.student.id: result for result in suggest_recipients(circular.eligibility, students)}
    if request.method == "POST":
        chosen = {int(value) for value in request.form.getlist("student_ids") if value.isdigit()}
        existing = {recipient.student_id: recipient for recipient in circular.recipients}
        for student in students:
            record = existing.get(student.id)
            result = suggested[student.id]
            if not record:
                record = CircularRecipient(circular=circular, student_id=student.id, match_reason=result.reason)
                db.session.add(record)
            record.match_reason = result.reason
            record.matching_status = "selected" if student.id in chosen else ("suggested" if result.eligible else "removed")
        audit(current_user.id, "recipients_reviewed", "circular", circular.id, f"{len(chosen)} selected in filtered view")
        db.session.commit()
        flash("Recipient choices saved for the students in the current filtered view.", "success")
        return redirect(url_for("admin.recipients", circular_id=circular.id, q=filters["search"], branch=filters["branch"], semester=filters["semester"], section=filters["section"], academic_year=filters["academic_year"], min_cgpa=filters["min_cgpa"], max_cgpa=filters["max_cgpa"]))
    selected_ids = {item.student_id for item in circular.recipients if item.matching_status == "selected"}
    # Sort on the server as well as in the browser so selected recipients always
    # appear first, even if JavaScript or the icon CDN fails to load.
    suggested = dict(sorted(
        suggested.items(),
        key=lambda item: (
            item[0] not in selected_ids,
            item[1].student.full_name.casefold(),
        ),
    ))
    eligible_count = sum(1 for result in suggested.values() if result.eligible)
    selected_in_view = len(selected_ids.intersection(suggested.keys()))
    return render_template(
        "admin/recipients.html", circular=circular, suggestions=suggested,
        selected_ids=selected_ids, filters=filters, eligible_count=eligible_count, selected_in_view=selected_in_view,
    )


@admin_bp.post("/circulars/<int:circular_id>/publish")
@admin_required
def publish(circular_id: int):
    circular = db.get_or_404(Circular, circular_id)
    try:
        publish_circular(circular, current_user.id)
        db.session.commit()
        flash("Circular published to its selected recipients.", "success")
    except ValueError as exc:
        db.session.rollback()
        flash(str(exc), "danger")
    return redirect(url_for("admin.review_circular", circular_id=circular.id))


@admin_bp.post("/circulars/<int:circular_id>/archive")
@admin_required
def archive(circular_id: int):
    circular = db.get_or_404(Circular, circular_id)
    try:
        archive_circular(circular, current_user.id)
        db.session.commit()
        flash("Circular archived and removed from student dashboards.", "success")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("admin.circulars"))


@admin_bp.post("/circulars/<int:circular_id>/delete")
@admin_required
def delete_circular(circular_id: int):
    """Permanently remove a circular and its dependent student tasks."""
    circular = db.get_or_404(Circular, circular_id)
    circular_id_for_log = circular.id
    stored_file_path = circular.stored_file_path

    # StudentTask has direct foreign keys to both Circular and CircularAction,
    # so remove those rows explicitly before the circular's cascade deletes.
    from ..models import StudentTask
    StudentTask.query.filter_by(circular_id=circular.id).delete(synchronize_session=False)

    audit(
        current_user.id,
        "deleted",
        "circular",
        circular_id_for_log,
        f"Permanently deleted circular: {circular.title}",
    )
    db.session.delete(circular)
    db.session.commit()

    # Only delete files that resolve directly inside the configured upload folder.
    # The database record is already gone; a missing/unremovable file must not
    # undo the successful database deletion.
    upload_root = Path(current_app.config["UPLOAD_FOLDER"]).resolve()
    stored_path = (upload_root / stored_file_path).resolve()
    if stored_path.parent == upload_root:
        try:
            stored_path.unlink(missing_ok=True)
        except OSError:
            current_app.logger.exception(
                "Could not remove uploaded file for deleted circular %s", circular_id_for_log
            )
            flash("Circular deleted, but its stored upload file could not be removed.", "warning")
            return redirect(url_for("admin.circulars"))

    flash("Circular permanently deleted. Related student tasks were also removed.", "success")
    return redirect(url_for("admin.circulars"))


@admin_bp.get("/circulars/<int:circular_id>/original")
@admin_required
def download_original(circular_id: int):
    circular = db.get_or_404(Circular, circular_id)
    return send_from_directory(current_app.config["UPLOAD_FOLDER"], circular.stored_file_path, as_attachment=False, download_name=circular.original_filename)


@admin_bp.get("/students")
@admin_required
def students():
    query, filters = _filtered_students(StudentProfile.query)
    page = query.order_by(StudentProfile.branch, StudentProfile.semester, StudentProfile.full_name).paginate(
        page=request.args.get("page", 1, type=int), per_page=25, error_out=False
    )
    return render_template(
        "admin/students.html", page=page, students=page.items,
        total_students=StudentProfile.query.count(), **filters,
    )


def _filtered_students(query):
    """Apply the same searchable profile filters to the directory and recipient picker."""
    filters = {
        "search": request.values.get("q", "").strip(),
        "branch": request.values.get("branch", "").strip().upper(),
        "semester": request.values.get("semester", type=int),
        "section": request.values.get("section", "").strip().upper(),
        "academic_year": request.values.get("academic_year", "").strip(),
        "min_cgpa": request.values.get("min_cgpa", type=float),
        "max_cgpa": request.values.get("max_cgpa", type=float),
    }
    if filters["search"]:
        term = f"%{filters['search']}%"
        query = query.filter(or_(
            StudentProfile.full_name.ilike(term),
            StudentProfile.usn.ilike(term),
            StudentProfile.user.has(User.email.ilike(term)),
        ))
    if filters["branch"]:
        query = query.filter(func.upper(StudentProfile.branch) == filters["branch"])
    if filters["semester"]:
        query = query.filter(StudentProfile.semester == filters["semester"])
    if filters["section"]:
        query = query.filter(func.upper(StudentProfile.section) == filters["section"])
    if filters["academic_year"]:
        query = query.filter(StudentProfile.academic_year == filters["academic_year"])
    if filters["min_cgpa"] is not None:
        query = query.filter(StudentProfile.cgpa >= filters["min_cgpa"])
    if filters["max_cgpa"] is not None:
        query = query.filter(StudentProfile.cgpa <= filters["max_cgpa"])
    return query, filters


@admin_bp.get("/activity")
@admin_required
def activity():
    entries = AuditLog.query.order_by(desc(AuditLog.timestamp)).limit(100).all()
    return render_template("admin/activity.html", entries=entries)


@admin_bp.get("/settings")
@admin_required
def settings():
    return render_template(
        "admin/settings.html",
        ai_enabled=current_app.config["AI_ENABLED"],
        api_key_configured=bool(current_app.config["GROQ_API_KEY"] if current_app.config["AI_PROVIDER"].lower() == "groq" else current_app.config["GEMINI_API_KEY"]),
        provider=current_app.config["AI_PROVIDER"],
        model=current_app.config["GROQ_MODEL"] if current_app.config["AI_PROVIDER"].lower() == "groq" else current_app.config["GEMINI_MODEL"],
        upload_limit_mb=current_app.config["MAX_CONTENT_LENGTH"] // (1024 * 1024),
    )


def _store_candidates(circular: Circular, candidates) -> None:
    circular.eligibility = CircularEligibility(
        branches_csv=", ".join(candidates.branches), semesters_csv=", ".join(map(str, candidates.semesters)),
        minimum_cgpa=candidates.minimum_cgpa, exclusions="\n".join(candidates.exclusions), source_text=candidates.source_text,
    )
    # The review sidebar is for actionable dates, not the circular issue date or
    # unclassified date fragments. Those remain in extracted_text for verification.
    for item in candidates.dates:
        if item.kind not in {"submission_deadline", "event_date"}:
            continue
        db.session.add(CircularDeadline(circular=circular, deadline_type=item.kind, deadline_date=item.value, source_text=item.source_text, confidence=item.confidence))
    for name, source in candidates.documents:
        db.session.add(CircularDocumentRequirement(circular=circular, document_name=name, source_text=source))
    for index, (action, source) in enumerate(candidates.actions):
        db.session.add(CircularAction(circular=circular, action_description=action, source_text=source, sort_order=index))


def _lines(value: str) -> list[str]:
    return [line.strip() for line in value.splitlines() if line.strip()]


def _number_or_none(value: str):
    try:
        return float(value) if value.strip() else None
    except ValueError:
        return None


