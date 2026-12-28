"""Bounded synthetic directory import. Preview and commit run the same validation."""
import csv
import io
import math
import re

from itsdangerous import URLSafeTimedSerializer
from flask import current_app

from ..models import StudentProfile, User

FIELDS = "email,full_name,usn,branch,semester,section,academic_year,cgpa"
TEMPLATE = FIELDS + "\r\nlearner1@example.invalid,Example Learner,DEMO001,CSE,5,A,2026-27,8.2\r\n"


def signer():
    return URLSafeTimedSerializer(current_app.secret_key, salt="synthetic-directory-v1")


def validate(source):
    if len(source.encode()) > 65536:
        raise ValueError("Use a CSV smaller than 64 KiB.")
    reader = csv.reader(io.StringIO(source), strict=True)
    if next(reader, []) != FIELDS.split(","):
        raise ValueError("Use the exact template header and column order.")
    rows, errors = [], []
    emails = {e.lower() for e, in User.query.with_entities(User.email)}
    usns = {u.upper() for u, in StudentProfile.query.with_entities(StudentProfile.usn)}
    for index, values in enumerate(reader, 2):
        if index > 201:
            raise ValueError("Import at most 200 profiles at once.")
        if len(values) != 8:
            errors.append(f"Row {index} · expected eight fields.")
            continue
        email, name, usn, branch, semester, section, year, cgpa = (v.strip() for v in values)
        email, usn, branch = email.lower(), usn.upper(), branch.upper()
        issues = []
        if not re.fullmatch(r"[a-z0-9][a-z0-9._+-]{0,63}@example\.invalid", email):
            issues.append("use a synthetic @example.invalid address")
        if not re.fullmatch(r"[A-Z0-9_-]{1,40}", usn):
            issues.append("invalid USN")
        if not name or len(name)>160 or not name.isprintable():
            issues.append("invalid name")
        if email in emails or usn in usns:
            issues.append("duplicate email or USN")
        emails.add(email)
        usns.add(usn)
        if branch not in {"CSE","AIDS","AIML","ECE","MECH"}:
            issues.append("invalid branch")
        if semester not in list("12345678") or section not in {"A","B","C","D"}:
            issues.append("invalid semester or section")
        if not re.fullmatch(r"\d{4}-\d{2}", year):
            issues.append("expected YYYY-YY")
        try:
            score = float(cgpa)
            if not math.isfinite(score) or not 0 <= score <= 10:
                raise ValueError
        except ValueError:
            issues.append("CGPA must be between 0 and 10")
        if issues:
            errors.append(f"Row {index} · " + ", ".join(issues))
        else:
            rows.append(dict(email=email, full_name=name, usn=usn, branch=branch, semester=int(semester),
                             section=section, academic_year=year, cgpa=score))
    if not rows and not errors:
        errors.append("The file has no profiles.")
    return rows, errors
