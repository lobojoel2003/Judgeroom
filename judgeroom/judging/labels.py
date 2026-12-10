"""Printable board labels with QR codes (US Letter, six per page)."""

from __future__ import annotations

import io

from reportlab.graphics import renderPDF
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas

BRAND = HexColor("#0e7c66")
INK = HexColor("#14201c")
MUTED = HexColor("#5b6b66")
LINE = HexColor("#d5dcd7")


def _wrap(c: canvas.Canvas, text: str, font: str, size: float, width: float, lines: int):
    words, out, current = text.split(), [], ""
    for word in words:
        trial = f"{current} {word}".strip()
        if c.stringWidth(trial, font, size) <= width:
            current = trial
            continue
        if current:
            out.append(current)
        current = word
        if len(out) == lines:
            break
    if current and len(out) < lines:
        out.append(current)
    if len(out) == lines and " ".join(out) != " ".join(words):
        last = out[-1]
        while last and c.stringWidth(last + "…", font, size) > width:
            last = last[:-1]
        out[-1] = last.rstrip() + "…"
    return out


def draw_qr(c: canvas.Canvas, value: str, x: float, y: float, size: float) -> None:
    widget = QrCodeWidget(value, barLevel="M")
    x0, y0, x1, y1 = widget.getBounds()
    drawing = Drawing(size, size, transform=[size / (x1 - x0), 0, 0, size / (y1 - y0), 0, 0])
    drawing.add(widget)
    renderPDF.draw(drawing, c, x, y)


def board_labels_pdf(fair, projects, url_for) -> bytes:
    """Render labels. ``url_for(project)`` returns the absolute URL encoded in the QR code."""
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=letter)
    c.setTitle(f"{fair.name} — board labels")
    c.setAuthor("Judgeroom")
    page_w, page_h = letter
    margin = 0.4 * inch
    cols, rows = 2, 3
    cell_w = (page_w - 2 * margin) / cols
    cell_h = (page_h - 2 * margin) / rows
    projects = list(projects)
    if not projects:
        c.setFont("Helvetica", 14)
        c.drawString(margin, page_h - margin - 20, "No cleared projects yet.")
    for index, project in enumerate(projects):
        slot = index % (cols * rows)
        if index and slot == 0:
            c.showPage()
        col, row = slot % cols, slot // cols
        x = margin + col * cell_w
        y = page_h - margin - (row + 1) * cell_h
        pad = 0.22 * inch
        c.setStrokeColor(LINE)
        c.setLineWidth(0.8)
        c.setDash(3, 3)
        c.roundRect(x + 4, y + 4, cell_w - 8, cell_h - 8, 10, stroke=1, fill=0)
        c.setDash()

        top = y + cell_h - pad - 4
        c.setFillColor(BRAND)
        c.setFont("Helvetica-Bold", 30)
        c.drawString(x + pad, top - 26, project.code)
        c.setFillColor(MUTED)
        c.setFont("Helvetica", 9)
        category = project.category.name if project.category else ""
        c.drawString(x + pad, top - 42, category[:60])

        c.setFillColor(INK)
        c.setFont("Helvetica-Bold", 12)
        text_w = cell_w - 2 * pad
        for i, line in enumerate(_wrap(c, project.title, "Helvetica-Bold", 12, text_w, 2)):
            c.drawString(x + pad, top - 62 - i * 15, line)

        qr = 1.45 * inch
        qr_x = x + pad - 6
        qr_y = y + pad
        draw_qr(c, url_for(project), qr_x, qr_y, qr)
        text_x = qr_x + qr + 10
        avail = x + cell_w - pad - text_x
        c.setFillColor(INK)
        c.setFont("Helvetica-Bold", 10)
        c.drawString(text_x, qr_y + qr - 28, "Judges: scan to score")
        c.setFillColor(MUTED)
        lines = []
        for sentence in (
            "Point your camera at the code.",
            "Conflicts are checked for you.",
            f"Or type {project.code} in Judgeroom.",
        ):
            lines += _wrap(c, sentence, "Helvetica", 8.5, avail, 1)
        c.setFont("Helvetica", 8.5)
        for i, line in enumerate(lines):
            c.drawString(text_x, qr_y + qr - 44 - i * 12, line)
        c.setFont("Helvetica", 7.5)
        c.drawString(text_x, qr_y + 8, _wrap(c, fair.name, "Helvetica", 7.5, avail, 1)[0])
    c.save()
    return buffer.getvalue()
