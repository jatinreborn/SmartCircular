from __future__ import annotations

import hashlib
import os
import uuid
from datetime import date
from pathlib import Path

from flask import Blueprint, Response, abort, current_app, flash, g, redirect, render_template, request, send_from_directory, url_for
from flask_login import current_user
from sqlalchemy import desc, func, or_
from sqlalchemy.orm import defer, joinedload
from werkzeug.utils import secure_filename

from ..ai import AIAnalysisError, analyze_circular
from ..ai.service import SOURCE_LIMIT, local_fallback_analysis
from ..authz import admin_required
from ..extensions import db
from ..models import (AuditLog, Circular, CircularAction, CircularDeadline,
                      CircularDocumentRequirement, CircularEligibility,
                      CircularRecipient, Revision, SignatureReview, StudentProfile, User, utc_timestamp)
from ..services.circular_service import (DRAFTS, SELECTED, archive_circular, audit, draft_version,
                                        edit_actions, publication_issues, publish_circular)
from ..services.document_processor import DocumentProcessingError, extract_document
from ..services.signatures import detect_signature
from ..services.information_extractor import extract_candidates, review_type
from ..services.academic import SEM_WARNING, valid_range
from ..services.matching import (candidate_eligibility, criteria_key, rules_for,
                                 store_rules, suggest_recipients)

admin_bp = Blueprint("admin", __name__)


def _page_size(default):
    size = request.cookies.get("sc-records")
    return int(size) if size in {"10", "25", "50", "100"} else default


def _notice_list():
    return Circular.query.options(defer(Circular.extracted_text), defer(Circular.detailed_summary),
                                  defer(Circular.generated_summary))


@admin_bp.before_request
def lock_draft():
    """Serialize edits and publication even on SQLite, which ignores FOR UPDATE."""
    if request.endpoint not in {
        "admin.review_circular", "admin.update_deadline", "admin.rerun_analysis",
        "admin.recipients", "admin.publish", "admin.manage_dates",
    }:
        return
    if not current_user.is_authenticated or not current_user.is_admin:
        return
    key = request.view_args["circular_id"]
    if request.method != "POST":
        g.draft_version = draft_version(key)
        return
    locked = Circular.query.filter(Circular.id == key, Circular.publication_status.in_(DRAFTS),
                                   Circular.processing_status != "FAILED").update(
        {Circular.id: Circular.id, Circular.updated_at: Circular.updated_at}, synchronize_session=False)
    if not locked:
        db.session.rollback()
        db.get_or_404(Circular, key)
        flash("Only editable drafts can be reviewed or published.", "warning")
        return redirect(url_for("admin.review_circular", circular_id=key))
    db.session.expire_all()
    if request.form.get("draft_version") != draft_version(key, lock=True):
        db.session.rollback()
        flash("This draft changed or the form expired. Review the latest version and try again.", "warning")
        return redirect(url_for("admin.review_circular", circular_id=key))


@admin_bp.get("/")
@admin_required
def dashboard():
    counts = dict(db.session.query(Circular.publication_status, func.count(Circular.id))
                  .group_by(Circular.publication_status).all())
    stats = {
        "total": sum(counts.values()),
        "published": counts.get("PUBLISHED", 0),
        "review": sum(counts.get(status, 0) for status in DRAFTS),
        "students": StudentProfile.query.count(),
    }
    recent = _notice_list().order_by(desc(Circular.updated_at)).limit(6).all()
    queue = _notice_list().filter(Circular.publication_status.in_(DRAFTS)).order_by(
        desc(Circular.created_at)).limit(4).all()
    activity = AuditLog.query.order_by(desc(AuditLog.timestamp)).limit(5).all()
    return render_template("admin/dashboard.html", stats=stats, recent=recent, queue=queue, activity=activity)


@admin_bp.route("/circulars", methods=["GET"])
@admin_required
def circulars():
    query = _notice_list()
    search = request.args.get("q", "").strip()
    status = request.args.get("status", "").strip()
    if search:
        query = query.filter(Circular.title.ilike(f"%{search}%"))
    if status == "REVIEW":
        query = query.filter(Circular.publication_status.in_(DRAFTS))
    elif status:
        query = query.filter_by(publication_status=status)
    page = query.order_by(desc(Circular.updated_at)).paginate(
        page=request.args.get("page", 1, type=int), per_page=_page_size(12), error_out=False, count=False)
    page.total = query.with_entities(func.count(Circular.id)).scalar()
    return render_template("admin/circulars.html", page=page, search=search, status=status)


@admin_bp.route("/circulars/upload", methods=["GET", "POST"])
@admin_required
def upload_circular():
    previous = None
    raw_id = request.values.get("revision_of")
    if raw_id:
        if not raw_id.isdecimal():
            abort(400)
        previous = Circular.query.filter_by(id=int(raw_id), publication_status="PUBLISHED").first_or_404()
    if request.method == "GET":
        return render_template("admin/upload.html", previous=previous)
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
    # Hash the bytes regardless of filename. Allow retries after failed extraction.
    existing = Circular.query.filter_by(content_hash=digest).filter(Circular.processing_status != "FAILED").first()
    if existing and (not previous or previous.content_hash != digest):
        flash("This exact file was already uploaded. Open the existing circular instead.", "warning")
        return redirect(url_for("admin.review_circular", circular_id=existing.id))
    if existing:
        flash("Identical source retained for an explicit revision. Review corrections before publishing.", "warning")
    storage_name = f"{uuid.uuid4().hex}.{extension}"
    destination = Path(current_app.config["UPLOAD_FOLDER"]) / storage_name
    destination.write_bytes(contents)
    try:
        extraction = extract_document(str(destination), extension, current_app.config["TESSERACT_CMD"])
    except DocumentProcessingError as exc:
        circular = Circular(title=request.form.get("title", "Untitled circular").strip() or "Untitled circular", original_filename=filename,
                            stored_file_path=storage_name, source_type=extension, extracted_text=None, processing_status="FAILED",
                            publication_status="DRAFT", uploaded_by_id=current_user.id)
        circular.content_hash = digest
        if previous:
            circular.revision = Revision(previous_id=previous.id)
        db.session.add(circular)
        audit(current_user.id, "upload_failed", "circular", None, str(exc))
        db.session.commit()
        flash(str(exc), "danger")
        return redirect(url_for("admin.review_circular", circular_id=circular.id))
    candidates = extract_candidates(extraction.text)
    finding = detect_signature(destination, extraction, current_app.config["TESSERACT_CMD"]) if extension != "txt" else None
    title = request.form.get("title", "").strip() or candidates.title or filename
    circular = Circular(title=title, original_filename=filename, stored_file_path=storage_name, source_type=extraction.source_type,
                        content_hash=digest, extracted_text=extraction.text, processing_status="TEXT_EXTRACTED",
                        publication_status="PENDING_REVIEW", uploaded_by_id=current_user.id)
    db.session.add(circular)
    db.session.flush()
    if previous:
        circular.revision = Revision(previous_id=previous.id)
        audit(current_user.id, "revision_created", "circular", circular.id, f"Revision of #{previous.id}")
    _store_candidates(circular, candidates)
    if finding:
        circular.signature = SignatureReview(result=finding.result, evidence=finding.evidence,
                                             authority=finding.authority, preview=finding.preview)
    try:
        analysis, mode = analyze_circular(extraction.text, candidates)
    except AIAnalysisError as exc:
        # Only a new upload can receive a fallback automatically. Regeneration preserves saved work.
        analysis, mode = local_fallback_analysis(extraction.text), "local_fallback"
        flash(f"{exc} Local fallback used. Review the source excerpts.", "warning")
        audit(current_user.id, "local_fallback", "circular", circular.id)
    circular.generated_summary = analysis.summary
    circular.detailed_summary = analysis.detailed_summary
    circular.ai_mode = mode
    circular.processing_status = "ANALYZED"
    audit(current_user.id, "uploaded", "circular", circular.id, f"{extraction.source_type}; {', '.join(extraction.warnings)}")
    db.session.commit()
    flash("Circular uploaded and prepared for administrator review. It is not published.", "success")
    return redirect(url_for("admin.review_circular", circular_id=circular.id))


@admin_bp.route("/circulars/<int:circular_id>/review", methods=["GET", "POST"])
@admin_required
def review_circular(circular_id: int):
    circular = db.get_or_404(Circular, circular_id)
    if request.method == "POST":
        if len(request.form.get("title", "").strip()) > 255 or any(
            len(line) > 160 for line in _lines(request.form.get("documents", ""))
        ):
            flash("Use up to 255 characters for the title and 160 for each document name.", "danger")
            return redirect(request.url)
        if not request.form.get("summary", "").strip() or not request.form.get("title", "").strip():
            flash("Enter a title and summary before saving the reviewed draft.", "danger")
            return redirect(request.url)
        circular.title = request.form.get("title", "").strip() or circular.title
        circular.generated_summary = request.form.get("summary", "").strip()
        circular.detailed_summary = request.form.get("detailed_summary", "").strip()
        criteria = circular.eligibility or CircularEligibility(circular=circular)
        previous_key = criteria_key(criteria)
        rules = rules_for(criteria)
        db.session.add(criteria)
        criteria.branches_csv = ",".join(request.form.getlist("branches"))
        semesters = request.form.getlist("semesters")
        if any(len(s) != 1 or s not in "12345678" for s in semesters):
            abort(400)
        if (semesters and rules.get("warnings") == [SEM_WARNING]
                and set(semesters) != set((criteria.semesters_csv or "").split(","))):
            rules.update(state="restricted", warnings=[])
        criteria.semesters_csv = ",".join(semesters)
        minimum_cgpa = _number_or_none(request.form.get("minimum_cgpa", "")) if request.form.get("min_cgpa_enabled") == "yes" else None
        maximum_cgpa = _number_or_none(request.form.get("maximum_cgpa", "")) if request.form.get("max_cgpa_enabled") == "yes" else None
        if any(request.form.get(key + "_cgpa_enabled") == "yes" and
               (value is None or not 0 <= value <= 10)
               for key, value in (("min", minimum_cgpa), ("max", maximum_cgpa))):
            db.session.rollback()
            flash("Enter a CGPA between 0 and 10 for each enabled limit.", "danger")
            return redirect(request.url)
        rules["minimum_exclusive"] = minimum_cgpa is not None and request.form.get("minimum_exclusive") == "yes"
        rules["maximum_exclusive"] = maximum_cgpa is not None and request.form.get("maximum_exclusive") == "yes"
        if not valid_range(minimum_cgpa, maximum_cgpa, rules["minimum_exclusive"], rules["maximum_exclusive"]):
            db.session.rollback()
            flash("The CGPA range must admit at least one value between 0 and 10.", "danger")
            return redirect(url_for("admin.review_circular", circular_id=circular.id))
        criteria.minimum_cgpa = minimum_cgpa
        criteria.maximum_cgpa = maximum_cgpa
        if request.form.get("replace_rules") == "yes":
            rules.update(warnings=[], legacy_text="", excluded_branches=[], excluded_semesters=[], state="unrestricted")
            criteria.academic_years_csv = None
        if rules["state"] != "unsupported":
            if (criteria.branches_csv or criteria.semesters_csv or minimum_cgpa is not None
                    or maximum_cgpa is not None or rules["excluded_branches"] or rules["excluded_semesters"]):
                rules["state"] = "restricted"
            elif rules["state"] == "restricted":
                rules["state"] = "unrestricted"
        store_rules(criteria, rules)
        criteria.verification_status = "reviewed"
        for item in list(circular.document_requirements):
            db.session.delete(item)
        for line in _lines(request.form.get("documents", "")):
            db.session.add(CircularDocumentRequirement(circular=circular, document_name=line, verification_status="reviewed"))
        try:
            edit_actions(circular, request.form)
        except ValueError as exc:
            db.session.rollback()
            flash(str(exc), "danger")
            return redirect(request.url)
        if previous_key != criteria_key(criteria):
            for recipient in circular.recipients:
                if recipient.matching_status in SELECTED:
                    recipient.matching_status = "selected_stale"
        decision = request.form.get("signature_decision")
        if decision:
            if decision not in {"present", "absent", "unclear"}:
                abort(400)
            if circular.signature is None:
                circular.signature = SignatureReview()
            if circular.signature.decision != decision:
                circular.signature.decision = decision
                audit(current_user.id, "signature_reviewed", "circular", circular.id, decision)
        circular.reviewed_at = utc_timestamp()
        circular.processing_status = "PENDING_REVIEW"
        audit(current_user.id, "review_saved", "circular", circular.id)
        db.session.commit()
        flash("Review draft saved. Publication still requires explicit confirmation.", "success")
        return redirect(url_for("admin.review_circular", circular_id=circular.id))
    branch_options = [row[0] for row in db.session.query(StudentProfile.branch).distinct().order_by(StudentProfile.branch).all()]
    semester_options = list(range(1, 9))
    if circular.eligibility:
        # Preserve reviewed criteria even when no current profile matches them.
        for value in (circular.eligibility.branches_csv or "").split(","):
            if value.strip() and value.strip() not in branch_options:
                branch_options.append(value.strip())
        for value in (circular.eligibility.semesters_csv or "").split(","):
            if value.strip().isdecimal() and int(value) not in semester_options:
                semester_options.append(int(value))
    selected_count = sum(r.matching_status in SELECTED for r in circular.recipients)
    return render_template("admin/review.html", circular=circular, rules=rules_for(circular.eligibility),
                           partial_analysis=(len(circular.extracted_text or "") > SOURCE_LIMIT
                                             and circular.ai_mode in {"gemini", "groq"}),
                           selected_count=selected_count, issues=publication_issues(circular),
                           date_types=DATE_TYPES, review_type=review_type,
                           branch_options=branch_options, semester_options=semester_options)


DATE_TYPES = ("submission_deadline", "event_date", "exam_date", "issue_date")


@admin_bp.post("/circulars/<int:circular_id>/dates")
@admin_required
def manage_dates(circular_id):
    circular = db.get_or_404(Circular, circular_id)
    operation = request.form.get("operation")
    if operation == "add":
        kind = request.form.get("deadline_type")
        if kind not in DATE_TYPES:
            abort(400)
        try:
            day = date.fromisoformat(request.form.get("deadline_date", ""))
        except ValueError:
            abort(400)
        circular.deadlines.append(CircularDeadline(deadline_type=kind, deadline_date=day,
            description=request.form.get("description", "").strip()[:255], verification_status="reviewed"))
    elif operation == "verify":
        candidates = [d for d in circular.deadlines if d.verification_status != "rejected"]
        if any(not d.deadline_date or review_type(d) not in DATE_TYPES for d in candidates):
            flash("Correct or reject invalid dates before verifying all.", "danger")
            return redirect(url_for("admin.review_circular", circular_id=circular_id, _anchor="dates"))
        for d in candidates:
            d.deadline_type = review_type(d)
            d.verification_status = "reviewed"
    elif operation == "reject":
        item = CircularDeadline.query.filter_by(circular_id=circular_id,
            id=request.form.get("date_id", type=int)).first_or_404()
        item.verification_status = "rejected"
    else:
        abort(400)
    audit(current_user.id, "dates_" + operation, "circular", circular_id, request.form.get("date_id", ""))
    db.session.commit()
    flash("Dates updated.", "success")
    return redirect(url_for("admin.review_circular", circular_id=circular_id, _anchor="dates"))


@admin_bp.post("/circulars/<int:circular_id>/deadlines/<int:deadline_id>")
@admin_required
def update_deadline(circular_id: int, deadline_id: int):
    circular = db.get_or_404(Circular, circular_id)

    deadline = db.get_or_404(CircularDeadline, deadline_id)
    if deadline.circular_id != circular.id:
        abort(404)

    raw_date = request.form.get("deadline_date", "").strip()
    try:
        deadline.deadline_date = date.fromisoformat(raw_date)
    except ValueError:
        flash("Enter a valid date.", "danger")
        return redirect(url_for("admin.review_circular", circular_id=circular.id))

    deadline_type = request.form.get("deadline_type", "").strip()
    if deadline_type not in DATE_TYPES:
        flash("Choose a valid date type.", "danger")
        return redirect(url_for("admin.review_circular", circular_id=circular.id))

    deadline.deadline_type = deadline_type
    deadline.description = request.form.get("description", "").strip()[:255] or None
    deadline.verification_status = "reviewed"
    audit(current_user.id, "deadline_edited", "circular", circular.id, f"Updated date candidate {deadline.id}")
    db.session.flush()
    saved_version = draft_version(circular.id)
    db.session.commit()
    flash("Date updated and marked as verified. Check it against the original notice before publication.", "success")
    return redirect(url_for("admin.review_circular", circular_id=circular.id, saved=saved_version))


@admin_bp.post("/circulars/<int:circular_id>/analyze")
@admin_required
def rerun_analysis(circular_id: int):
    circular = db.get_or_404(Circular, circular_id)
    if not circular.extracted_text:
        flash("Analysis cannot run until text extraction succeeds.", "danger")
        return redirect(url_for("admin.review_circular", circular_id=circular.id))
    if request.form.get("confirm_regenerate") != "yes":
        flash("Confirm replacement of the saved summaries.", "warning")
        return redirect(url_for("admin.review_circular", circular_id=circular.id))
    candidates = extract_candidates(circular.extracted_text)
    try:
        analysis, mode = analyze_circular(circular.extracted_text, candidates)
    except AIAnalysisError as exc:
        flash(f"{exc} Regeneration failed. The saved draft is unchanged.", "danger")
    else:
        circular.generated_summary = analysis.summary
        circular.detailed_summary = analysis.detailed_summary
        circular.ai_mode = mode
        circular.processing_status = "ANALYZED"
        circular.reviewed_at = None
        audit(current_user.id, "analysis_regenerated", "circular", circular.id, mode)
        db.session.commit()
        flash(f"Analysis regenerated using {mode} mode. Review it before publication.", "success")
    return redirect(url_for("admin.review_circular", circular_id=circular.id))


@admin_bp.route("/circulars/<int:circular_id>/recipients", methods=["GET", "POST"])
@admin_required
def recipients(circular_id: int):
    circular = _notice_list().filter_by(id=circular_id).first_or_404()
    if circular.publication_status not in DRAFTS or circular.processing_status == "FAILED":
        flash("Recipient lists can only be edited on valid drafts.", "warning")
        return redirect(url_for("admin.review_circular", circular_id=circular.id))
    student_query, filters = _filtered_students(StudentProfile.query)
    students = student_query.options(joinedload(StudentProfile.user).load_only(User.email)).order_by(
        StudentProfile.branch, StudentProfile.semester, StudentProfile.full_name).all()
    suggested = {result.student.id: result for result in suggest_recipients(circular.eligibility, students)}
    stale_ids = {r.student_id for r in circular.recipients if r.matching_status == "selected_stale"}
    if request.method == "POST":
        if stale_ids.intersection(suggested) and request.form.get("reconfirm") != "yes":
            flash("Review and explicitly reconfirm the changed selections in this view.", "warning")
            return redirect(request.url)
        values = request.form.getlist("student_ids")
        if any(not v.isdecimal() or len(v) > 10 or int(v) not in suggested for v in values):
            abort(400)
        chosen = {int(v) for v in values}
        existing = {recipient.student_id: recipient for recipient in circular.recipients}
        for student in students:
            record = existing.get(student.id)
            result = suggested[student.id]
            if not record:
                record = CircularRecipient(circular=circular, student_id=student.id, match_reason=result.reason)
                db.session.add(record)
            record.match_reason = result.reason
            record.matching_status = "selected" if student.id in chosen else ("suggested" if result.eligible else "removed")
        confirmed = len(stale_ids.intersection(suggested))
        audit(current_user.id, "recipients_reviewed", "circular", circular.id,
              f"{len(chosen)} selected in filtered view, {confirmed} stale choices reviewed")
        db.session.commit()
        flash("Recipient choices saved for the students in the current filtered view.", "success")
        return redirect(url_for("admin.recipients", circular_id=circular.id, q=filters["search"], branch=filters["branch"], semester=filters["semester"], section=filters["section"], academic_year=filters["academic_year"], min_cgpa=filters["min_cgpa"], max_cgpa=filters["max_cgpa"]))
    selected_ids = {item.student_id for item in circular.recipients if item.matching_status in SELECTED}
    all_matches = suggested.values()
    if any(v is not None and v != "" for v in filters.values()):
        profiles = StudentProfile.query.with_entities(
            StudentProfile.id, StudentProfile.branch, StudentProfile.semester, StudentProfile.cgpa)
        all_matches = suggest_recipients(circular.eligibility, profiles)
    eligible_ids = {result.student.id for result in all_matches if result.eligible}
    # Sort on the server as well as in the browser so selected recipients always
    # appear first, even if JavaScript is unavailable.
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
        eligible_ids=eligible_ids, stale_ids=stale_ids, stale_visible=bool(stale_ids.intersection(suggested)),
        rules=rules_for(circular.eligibility),
    )


@admin_bp.post("/circulars/<int:circular_id>/publish")
@admin_required
def publish(circular_id: int):
    circular = db.get_or_404(Circular, circular_id)
    try:
        if request.form.get("approve") != "yes":
            raise ValueError("Explicit approval is required.")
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
    if circular.revision or Revision.query.filter_by(previous_id=circular.id).first():
        flash("Linked revision history is protected. Archive the current publication instead.", "warning")
        return redirect(url_for("admin.circulars"))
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


@admin_bp.get("/circulars/<int:circular_id>/signature-preview")
@admin_required
def signature_preview(circular_id):
    review = db.get_or_404(SignatureReview, circular_id)
    if not review.preview:
        abort(404)
    return Response(review.preview, mimetype="image/jpeg", headers={"Cache-Control": "private, no-store"})


@admin_bp.get("/circulars/<int:circular_id>/original")
@admin_required
def download_original(circular_id: int):
    circular = db.get_or_404(Circular, circular_id)
    return send_from_directory(current_app.config["UPLOAD_FOLDER"], circular.stored_file_path, as_attachment=False, download_name=circular.original_filename)


@admin_bp.get("/students")
@admin_required
def students():
    query, filters = _filtered_students(StudentProfile.query)
    page = query.options(joinedload(StudentProfile.user)).order_by(StudentProfile.branch, StudentProfile.semester, StudentProfile.full_name).paginate(
        page=request.args.get("page", 1, type=int), per_page=_page_size(25), error_out=False
    )
    return render_template(
        "admin/students.html", page=page, students=page.items,
        total_students=StudentProfile.query.count(), filters=filters,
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
    entries = AuditLog.query.options(joinedload(AuditLog.user)).order_by(desc(AuditLog.timestamp)).limit(100).all()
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
        upload_limit_mb=current_app.config["MAX_CONTENT_LENGTH"] / (1024 * 1024),
    )


def _store_candidates(circular: Circular, candidates) -> None:
    circular.eligibility = candidate_eligibility(candidates)
    # Preserve ambiguous/invalid dates for correction or rejection, never bulk verify them.
    for item in candidates.dates:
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

@admin_bp.get("/analytics")
@admin_required
def analytics():
    from flask import Response
    from ..services.analytics import aggregate, csv_report

    filters = {k:request.args.get(k,"") for k in ("notice","branch","semester","start","end")}
    try:
        data = aggregate(filters)
    except ValueError:
        flash("Check the circular and date range.", "danger")
        return redirect(url_for("admin.analytics"))
    if request.args.get("format") == "csv":
        return Response(csv_report(**data), mimetype="text/csv",
                        headers={"Content-Disposition":"attachment; filename=engagement.csv"})
    return render_template("admin/analytics.html", filters=filters, **data)

@admin_bp.route("/students/import", methods=["GET", "POST"])
@admin_required
def import_students():
    import csv
    from secrets import token_urlsafe
    from flask import Response
    from itsdangerous import BadData
    from sqlalchemy.exc import IntegrityError
    from ..services.student_import import TEMPLATE, signer, validate

    if request.method == "GET" and request.args.get("template"):
        return Response(TEMPLATE, mimetype="text/csv",
                        headers={"Content-Disposition":"attachment; filename=student-template.csv"})
    rows, errors, token = [], [], None
    if request.method == "POST":
        confirm = request.form.get("step") == "confirm"
        try:
            if confirm:
                actor, source = signer().loads(request.form.get("preview", ""), max_age=900)
                if actor != current_user.id:
                    abort(403)
            else:
                source = request.files["document"].stream.read(65537).decode("utf-8-sig")
            rows, errors = validate(source)
            if not errors and not confirm:
                token = signer().dumps([current_user.id, source])
            elif not errors:
                passwords = request.form.getlist("password")
                if len(passwords) != len(rows) or any(p and not 12 <= len(p) <= 128 for p in passwords):
                    raise ValueError("Enter one optional 12–128 character password per row.")
                for row, password in zip(rows, passwords):
                    user = User(role="student", email=row.pop("email"))
                    user.set_password(password or token_urlsafe(32))
                    db.session.add(StudentProfile(user=user, **row))
                audit(current_user.id, "synthetic_import", "students", None, f"{len(rows)} profiles")
                db.session.commit()
                flash(f"Student records imported successfully · {len(rows)}", "success")
                return redirect(url_for("admin.students"))
        except (BadData, UnicodeError, csv.Error):
            errors = ["Invalid CSV or expired preview. Upload the UTF-8 template again."]
        except ValueError as exc:
            errors = [str(exc)]
        except IntegrityError:
            db.session.rollback()
            errors = ["A conflicting record was found. Nothing was imported."]
    return render_template("admin/import.html", rows=rows, errors=errors, token=token)
