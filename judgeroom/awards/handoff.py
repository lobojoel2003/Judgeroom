"""Hand-off files that carry advancing projects to the next-level fair.

The JSON format is documented in docs/handoff-format.md. The receiving fair can
import it (Director → Import hand-off, or ``manage.py import_handoff``) to
pre-register every advancing project, with students invited to claim their
accounts by resetting their password.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from judgeroom.fairs.models import Category, School
from judgeroom.projects.models import Project, Student
from judgeroom.safety.models import ReviewEvent
from judgeroom.safety.services import sync_required_forms
from judgeroom.version import get_build_info

from .exports import to_csv
from .results import fair_results

FORMAT = "judgeroom.handoff"
FORMAT_VERSION = 1


class HandoffError(ValueError):
    pass


def _iso(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, dt.datetime):
        return timezone.localtime(value).isoformat(timespec="seconds")
    return value.isoformat()


def build_handoff(fair) -> dict:
    results = fair_results(fair)
    by_project = {row.project.pk: (cat, row) for cat in results.categories for row in cat.rows}
    advancing = (
        Project.objects.filter(fair=fair, advances=True)
        .select_related("category", "school", "owner")
        .prefetch_related("students", "forms__reviewed_by", "awards__project__category")
        .order_by("category__order", "number")
    )
    projects = []
    for p in advancing:
        _cat, row = by_project.get(p.pk, (None, None))
        standing = row.standing if row else None
        projects.append(
            {
                "source_code": p.code,
                "title": p.title,
                "summary": p.summary,
                "category": {"code": p.category.code, "name": p.category.name}
                if p.category
                else None,
                "school": {
                    "name": p.school.name,
                    "city": p.school.city,
                    "region": p.school.region,
                }
                if p.school
                else None,
                "students": [
                    {
                        "first_name": s.first_name,
                        "last_name": s.last_name,
                        "grade": s.grade,
                        "email": s.email,
                    }
                    for s in p.students.all()
                ],
                "contact_email": p.owner.email,
                "adult_sponsor": {"name": p.adult_sponsor_name, "email": p.adult_sponsor_email},
                "qualified_scientist": {
                    "name": p.qualified_scientist_name,
                    "email": p.qualified_scientist_email,
                },
                "answers": p.answers,
                "flags": p.flags,
                "awards": [a.label for a in sorted(p.awards.all(), key=lambda a: a.sort_key)],
                "rank_in_category": row.rank if row else None,
                "normalized_score": round(standing.normalized, 2) if standing else None,
                "judge_count": standing.judge_count if standing else 0,
                "safety": {
                    "status": p.status,
                    "cleared_at": _iso(p.cleared_at),
                    "forms": [
                        {
                            "code": f.code,
                            "title": f.title,
                            "status": f.status,
                            "reviewed_by": str(f.reviewed_by) if f.reviewed_by else None,
                            "reviewed_at": _iso(f.reviewed_at),
                        }
                        for f in p.forms.all()
                        if f.required
                    ],
                },
            }
        )
    build = get_build_info()
    return {
        "format": FORMAT,
        "format_version": FORMAT_VERSION,
        "generated_at": _iso(timezone.now()),
        "generator": f"Judgeroom {build.full}",
        "source_fair": {
            "name": fair.name,
            "slug": fair.slug,
            "level": fair.level,
            "season": fair.season,
            "location": fair.location,
            "fair_date": _iso(fair.fair_date),
            "contact_email": fair.contact_email,
        },
        "destination_fair": fair.next_fair_name,
        "projects": projects,
    }


def handoff_csv(fair) -> str:
    data = build_handoff(fair)
    max_students = max((len(p["students"]) for p in data["projects"]), default=1)
    header = [
        "source_fair", "source_code", "title", "category_code", "category", "school",
        "school_city", "summary",
    ]  # fmt: skip
    for i in range(1, max_students + 1):
        header += [
            f"student{i}_first",
            f"student{i}_last",
            f"student{i}_grade",
            f"student{i}_email",
        ]
    header += [
        "adult_sponsor", "adult_sponsor_email", "qualified_scientist", "qualified_scientist_email",
        "risk_flags", "awards", "rank_in_category", "normalized_score", "safety_status",
        "cleared_at", "forms_approved",
    ]  # fmt: skip
    rows = []
    for p in data["projects"]:
        row = [
            data["source_fair"]["name"],
            p["source_code"],
            p["title"],
            (p["category"] or {}).get("code", ""),
            (p["category"] or {}).get("name", ""),
            (p["school"] or {}).get("name", ""),
            (p["school"] or {}).get("city", ""),
            p["summary"],
        ]
        for i in range(max_students):
            s = p["students"][i] if i < len(p["students"]) else {}
            row += [s.get("first_name", ""), s.get("last_name", ""), s.get("grade", ""),
                    s.get("email", "")]  # fmt: skip
        row += [
            p["adult_sponsor"]["name"],
            p["adult_sponsor"]["email"],
            p["qualified_scientist"]["name"],
            p["qualified_scientist"]["email"],
            "; ".join(p["flags"]),
            "; ".join(p["awards"]),
            p["rank_in_category"] or "",
            p["normalized_score"] if p["normalized_score"] is not None else "",
            p["safety"]["status"],
            p["safety"]["cleared_at"] or "",
            "; ".join(f["code"] for f in p["safety"]["forms"] if f["status"] == "approved"),
        ]
        rows.append(row)
    return to_csv(header, rows)


@dataclass
class ImportReport:
    created: list[Project] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)


def _require(mapping, key, where):
    if not isinstance(mapping, dict) or key not in mapping:
        raise HandoffError(f"{where}: missing '{key}'")
    return mapping[key]


@transaction.atomic
def import_handoff(fair, data: dict, *, actor=None) -> ImportReport:
    """Pre-register projects advancing from a lower-level fair."""
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise HandoffError("This is not a Judgeroom hand-off file.")
    if data.get("format_version") != FORMAT_VERSION:
        raise HandoffError(f"Unsupported hand-off format version {data.get('format_version')!r}.")
    source = _require(data, "source_fair", "file")
    source_name = str(_require(source, "name", "source_fair"))
    User = get_user_model()
    report = ImportReport()
    categories = {c.code: c for c in Category.objects.filter(fair=fair)}
    names = {c.name.lower(): c for c in categories.values()}

    for index, raw in enumerate(_require(data, "projects", "file")):
        where = f"projects[{index}]"
        title = str(_require(raw, "title", where))[:200]
        students = _require(raw, "students", where) or []
        if not students:
            report.skipped.append(f"{title}: no students listed")
            continue
        tag = f"{source_name} {raw.get('source_code', '')}".strip()
        if Project.objects.filter(fair=fair, imported_from=tag).exists():
            report.skipped.append(f"{title}: already imported")
            continue

        lead = students[0]
        lead_email = (lead.get("email") or raw.get("contact_email") or "").strip()
        if not lead_email:
            report.skipped.append(f"{title}: no student email address")
            continue
        owner = User.objects.get_or_invite(
            lead_email, first_name=lead.get("first_name", ""), last_name=lead.get("last_name", "")
        )

        category = None
        cat = raw.get("category") or {}
        if cat:
            category = categories.get(cat.get("code")) or names.get(str(cat.get("name")).lower())
        school = None
        school_data = raw.get("school") or {}
        if school_data.get("name"):
            school, _ = School.objects.get_or_create(
                name=school_data["name"][:200],
                city=(school_data.get("city") or "")[:120],
                defaults={"region": (school_data.get("region") or "")[:120]},
            )
        sponsor = raw.get("adult_sponsor") or {}
        scientist = raw.get("qualified_scientist") or {}
        project = Project.objects.create(
            fair=fair,
            owner=owner,
            title=title,
            summary=str(raw.get("summary") or ""),
            category=category,
            school=school,
            adult_sponsor_name=(sponsor.get("name") or "")[:160],
            adult_sponsor_email=sponsor.get("email") or "",
            qualified_scientist_name=(scientist.get("name") or "")[:160],
            qualified_scientist_email=scientist.get("email") or "",
            answers=raw.get("answers") or {},
            answered_at=timezone.now() if raw.get("answers") else None,
            imported_from=tag,
        )
        for order, s in enumerate(students):
            Student.objects.create(
                project=project,
                first_name=str(s.get("first_name") or "")[:80],
                last_name=str(s.get("last_name") or "")[:80],
                grade=min(12, max(1, int(s.get("grade") or 9))),
                email=s.get("email") or "",
                order=order,
            )
        sync_required_forms(project)
        safety = raw.get("safety") or {}
        approved = [f["code"] for f in safety.get("forms", []) if f.get("status") == "approved"]
        awards = "; ".join(raw.get("awards") or [])
        message = f"Advanced from {source_name} ({raw.get('source_code', '')})."
        if awards:
            message += f" Awards: {awards}."
        if approved:
            message += f" Forms approved there: {', '.join(approved)}. Re-review required here."
        ReviewEvent.objects.create(
            project=project, actor=actor, kind=ReviewEvent.Kind.IMPORTED, message=message
        )
        project.status = Project.Status.SUBMITTED if category else Project.Status.DRAFT
        project.submitted_at = timezone.now() if category else None
        project.save(update_fields=["status", "submitted_at", "updated_at"])
        report.created.append(project)
    return report
