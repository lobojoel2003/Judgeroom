"""Awards ceremony slides, as data for the HTML deck and as a 16:9 PDF."""

from __future__ import annotations

import io

from django.db.models import Prefetch
from reportlab.lib.colors import HexColor, white
from reportlab.pdfgen import canvas

from judgeroom.projects.models import Project, Student

from .models import Award

PLACE_REVEAL_ORDER = ["hm", "3", "2", "1"]
ENTRIES_PER_SLIDE = 6
PLACE_LABELS = {
    "1": "First place",
    "2": "Second place",
    "3": "Third place",
    "hm": "Honorable mention",
}


def _entry(project: Project, label: str) -> dict:
    return {
        "label": label,
        "code": project.code,
        "title": project.title,
        "students": ", ".join(s.full_name for s in project.students.all()),
        "school": str(project.school) if project.school else "",
    }


def _paged(slide: dict) -> list[dict]:
    """Split a long list (special awards, advancing projects) across several slides."""
    entries = slide["entries"]
    if len(entries) <= ENTRIES_PER_SLIDE:
        return [slide]
    pages = [entries[i : i + ENTRIES_PER_SLIDE] for i in range(0, len(entries), ENTRIES_PER_SLIDE)]
    return [
        {**slide, "entries": page, "heading": f"{slide['heading']} ({n} of {len(pages)})"}
        for n, page in enumerate(pages, start=1)
    ]


def build_slides(fair) -> list[dict]:
    awards = list(
        Award.objects.filter(fair=fair)
        .select_related("project__category", "project__school")
        .prefetch_related(Prefetch("project__students", queryset=Student.objects.order_by("order")))
    )
    slides: list[dict] = [
        {
            "kind": "title",
            "heading": fair.name,
            "subheading": "Awards ceremony",
            "note": f"{fair.fair_date:%B} {fair.fair_date.day}, {fair.fair_date.year}"
            + (f" · {fair.location}" if fair.location else ""),
        }
    ]
    for category in fair.categories.all():
        items = [
            a for a in awards if a.project.category_id == category.pk and a.place in PLACE_LABELS
        ]
        if not items:
            continue
        items.sort(key=lambda a: (PLACE_REVEAL_ORDER.index(a.place), a.project.number))
        slides.append(
            {
                "kind": "category",
                "heading": category.name,
                "subheading": category.code,
                "entries": [_entry(a.project, PLACE_LABELS[a.place]) for a in items],
            }
        )
    specials = [a for a in awards if a.place == Award.Place.SPECIAL]
    if specials:
        slides += _paged(
            {
                "kind": "special",
                "heading": "Special awards",
                "subheading": "Recognized by our sponsors and partners",
                "entries": [_entry(a.project, a.name or "Special award") for a in specials],
            }
        )
    advancing = (
        Project.objects.filter(fair=fair, advances=True)
        .select_related("category", "school")
        .prefetch_related("students")
        .order_by("category__order", "number")
    )
    if advancing:
        slides += _paged(
            {
                "kind": "advancing",
                "heading": f"Advancing to {fair.next_fair_name}"
                if fair.next_fair_name
                else "Advancing to the next fair",
                "subheading": "Congratulations and good luck!",
                "entries": [_entry(p, p.category.name if p.category else "") for p in advancing],
            }
        )
    best = [a for a in awards if a.place == Award.Place.BEST]
    if best:
        slides.append(
            {
                "kind": "best",
                "heading": "Best in fair",
                "subheading": fair.name,
                "entries": [_entry(best[0].project, "Best in fair")],
            }
        )
    slides.append(
        {
            "kind": "closing",
            "heading": "Thank you",
            "subheading": "To every student, judge, volunteer and family who made today happen.",
            "note": "",
        }
    )
    return slides


# --- PDF -------------------------------------------------------------------------

W, H = 1280, 720
BRAND = HexColor("#0e7c66")
BRAND_DARK = HexColor("#0a3d33")
AMBER = HexColor("#f2a93b")
SOFT = HexColor("#cfe9e1")


def _fit(c: canvas.Canvas, text: str, font: str, size: float, width: float) -> float:
    while size > 10 and c.stringWidth(text, font, size) > width:
        size -= 1
    return size


def _truncate(c: canvas.Canvas, text: str, font: str, size: float, width: float) -> str:
    if c.stringWidth(text, font, size) <= width:
        return text
    while text and c.stringWidth(text + "…", font, size) > width:
        text = text[:-1]
    return text.rstrip() + "…"


def slides_pdf(fair) -> bytes:
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=(W, H))
    c.setTitle(f"{fair.name} — awards")
    c.setAuthor("Judgeroom")
    for slide in build_slides(fair):
        c.setFillColor(BRAND_DARK)
        c.rect(0, 0, W, H, stroke=0, fill=1)
        c.setFillColor(BRAND)
        c.rect(0, 0, W, 14, stroke=0, fill=1)
        c.setFillColor(AMBER)
        c.rect(0, 14, 220, 6, stroke=0, fill=1)
        entries = slide.get("entries") or []
        if not entries:
            c.setFillColor(white)
            size = _fit(c, slide["heading"], "Helvetica-Bold", 72, W - 160)
            c.setFont("Helvetica-Bold", size)
            c.drawCentredString(W / 2, H / 2 + 20, slide["heading"])
            c.setFillColor(SOFT)
            c.setFont("Helvetica", 30)
            c.drawCentredString(W / 2, H / 2 - 40, slide.get("subheading", ""))
            if slide.get("note"):
                c.setFont("Helvetica", 22)
                c.drawCentredString(W / 2, H / 2 - 90, slide["note"])
            c.showPage()
            continue
        c.setFillColor(AMBER)
        c.setFont("Helvetica-Bold", 20)
        c.drawString(80, H - 90, slide.get("subheading", "").upper())
        c.setFillColor(white)
        size = _fit(c, slide["heading"], "Helvetica-Bold", 54, W - 160)
        c.setFont("Helvetica-Bold", size)
        c.drawString(80, H - 150, slide["heading"])
        ordered = list(reversed(entries)) if slide["kind"] == "category" else entries
        rows = ordered[:6]
        row_h = min(92, (H - 230) / max(len(rows), 1))
        y = H - 210
        for entry in rows:
            c.setFillColor(AMBER)
            c.setFont("Helvetica-Bold", 16)
            c.drawString(80, y, entry["label"].upper())
            c.setFillColor(white)
            c.setFont("Helvetica-Bold", 26)
            c.drawString(80, y - 30, _truncate(c, entry["title"], "Helvetica-Bold", 26, W - 360))
            c.setFillColor(SOFT)
            c.setFont("Helvetica", 18)
            who = entry["students"] + (f" · {entry['school']}" if entry["school"] else "")
            c.drawString(80, y - 54, _truncate(c, who, "Helvetica", 18, W - 360))
            c.setFont("Helvetica-Bold", 22)
            c.drawRightString(W - 80, y - 30, entry["code"])
            y -= row_h
        if len(ordered) > len(rows):
            c.setFillColor(SOFT)
            c.setFont("Helvetica", 16)
            c.drawString(80, 40, f"…and {len(ordered) - len(rows)} more")
        c.showPage()
    c.save()
    return buffer.getvalue()
