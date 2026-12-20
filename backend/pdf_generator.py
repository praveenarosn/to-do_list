import io
from datetime import datetime
from typing import Optional
from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.colors import HexColor, black, white
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_JUSTIFY
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    HRFlowable, KeepTogether, PageBreak
)

from backend.models import MeetingStructure

# Minimal clean palette
INK = HexColor("#1a1a1a")
MUTED = HexColor("#6b6b6b")
RULE = HexColor("#d9d9d9")
ACCENT = HexColor("#2f5d8a")
SECTION_BG = HexColor("#f4f6f8")


def _styles():
    styles = getSampleStyleSheet()

    styles.add(ParagraphStyle(
        name="DocTitle",
        fontName="Helvetica-Bold",
        fontSize=22,
        leading=27,
        textColor=INK,
        spaceAfter=4,
    ))
    styles.add(ParagraphStyle(
        name="DocMeta",
        fontName="Helvetica",
        fontSize=9.5,
        leading=13,
        textColor=MUTED,
        spaceAfter=2,
    ))
    styles.add(ParagraphStyle(
        name="SectionHeading",
        fontName="Helvetica-Bold",
        fontSize=11.5,
        leading=14,
        textColor=ACCENT,
        spaceBefore=14,
        spaceAfter=6,
        textTransform="uppercase",
    ))
    styles.add(ParagraphStyle(
        name="Body",
        fontName="Helvetica",
        fontSize=10,
        leading=15,
        textColor=INK,
        alignment=TA_JUSTIFY,
        spaceAfter=6,
    ))
    styles.add(ParagraphStyle(
        name="ListBullet",
        fontName="Helvetica",
        fontSize=10,
        leading=15,
        textColor=INK,
        leftIndent=14,
        bulletIndent=4,
        spaceAfter=4,
    ))
    styles.add(ParagraphStyle(
        name="ListBulletMuted",
        fontName="Helvetica",
        fontSize=10,
        leading=15,
        textColor=INK,
        leftIndent=14,
        bulletIndent=4,
        spaceAfter=4,
    ))
    styles.add(ParagraphStyle(
        name="TableCell",
        fontName="Helvetica",
        fontSize=9.5,
        leading=13,
        textColor=INK,
    ))
    styles.add(ParagraphStyle(
        name="TableHead",
        fontName="Helvetica-Bold",
        fontSize=9,
        leading=12,
        textColor=white,
    ))
    styles.add(ParagraphStyle(
        name="Footer",
        fontName="Helvetica",
        fontSize=8,
        leading=10,
        textColor=MUTED,
        alignment=TA_CENTER,
    ))
    return styles


def _on_page(canvas, doc):
    """Footer with page number and small header rule."""
    canvas.saveState()
    page_w, page_h = A4
    margin = 20 * mm
    # Header
    canvas.setFillColor(MUTED)
    canvas.setFont("Helvetica", 7.5)
    canvas.drawString(margin, page_h - 12 * mm, "MEETING NOTES")
    canvas.setStrokeColor(RULE)
    canvas.setLineWidth(0.5)
    canvas.line(margin, page_h - 14 * mm, page_w - margin, page_h - 14 * mm)
    # Footer
    canvas.line(margin, 16 * mm, page_w - margin, 16 * mm)
    canvas.setFillColor(MUTED)
    canvas.setFont("Helvetica", 7.5)
    canvas.drawString(margin, 11 * mm, datetime.now().strftime("%B %d, %Y"))
    canvas.drawRightString(page_w - margin, 11 * mm, f"Page {doc.page}")
    canvas.restoreState()


def _bullets(items, style):
    """Render a list of strings as bullet paragraphs using a real bullet char."""
    out = []
    for item in items:
        item = (item or "").strip()
        if not item:
            continue
        out.append(Paragraph(escape(item), style, bulletText="\u2022"))
    return out


def generate_pdf(meeting: MeetingStructure) -> bytes:
    """Build a minimal, cleanly formatted PDF and return it as bytes."""
    buffer = io.BytesIO()
    styles = _styles()
    content_width = A4[0] - 40 * mm

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=22 * mm,
        bottomMargin=22 * mm,
        title=meeting.title or "Meeting Notes",
        author="Local Meeting Notes",
    )

    story = []

    # ---------- Title block ----------
    story.append(Paragraph(escape(meeting.title or "Meeting Notes"), styles["DocTitle"]))
    meta_bits = []
    if meeting.date:
        meta_bits.append(escape(meeting.date))
    if meeting.attendees:
        meta_bits.append("Attendees: " + escape(", ".join(meeting.attendees)))
    if meta_bits:
        for bit in meta_bits:
            story.append(Paragraph(bit, styles["DocMeta"]))

    story.append(Spacer(1, 6))
    story.append(HRFlowable(width="100%", thickness=0.8, color=RULE, spaceBefore=2, spaceAfter=10))

    # ---------- Executive summary ----------
    if meeting.summary:
        story.append(Paragraph("Executive Summary", styles["SectionHeading"]))
        story.append(Paragraph(escape(meeting.summary), styles["Body"]))

    # ---------- Key discussion ----------
    if meeting.key_points:
        story.append(Paragraph("Key Discussion", styles["SectionHeading"]))
        story.extend(_bullets(meeting.key_points, styles["ListBullet"]))

    # ---------- Decisions ----------
    if meeting.decisions:
        story.append(Paragraph("Decisions Made", styles["SectionHeading"]))
        story.extend(_bullets(meeting.decisions, styles["ListBulletMuted"]))

    # ---------- Action items table ----------
    if meeting.action_items:
        story.append(Paragraph("Action Items", styles["SectionHeading"]))
        data = [[
            Paragraph("TASK", styles["TableHead"]),
            Paragraph("OWNER", styles["TableHead"]),
            Paragraph("DUE", styles["TableHead"]),
        ]]
        for item in meeting.action_items:
            data.append([
                Paragraph(escape(item.task or ""), styles["TableCell"]),
                Paragraph(escape(item.owner or "Unassigned"), styles["TableCell"]),
                Paragraph(escape(item.due_date or "TBD"), styles["TableCell"]),
            ])
        col_widths = [content_width * 0.58, content_width * 0.24, content_width * 0.18]
        table = Table(data, colWidths=col_widths, repeatRows=1)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), ACCENT),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [white, SECTION_BG]),
            ("LINEBELOW", (0, 0), (-1, -1), 0.4, RULE),
            ("BOX", (0, 0), (-1, -1), 0.5, RULE),
        ]))
        story.append(table)

    # ---------- Open questions ----------
    if meeting.open_questions:
        story.append(Paragraph("Open Questions & Risks", styles["SectionHeading"]))
        story.extend(_bullets(meeting.open_questions, styles["ListBullet"]))

    # ---------- Next steps ----------
    if meeting.next_steps:
        story.append(Paragraph("Next Steps", styles["SectionHeading"]))
        story.extend(_bullets(meeting.next_steps, styles["ListBullet"]))

    def build():
        doc.build(story, onFirstPage=_on_page, onLaterPages=_on_page)

    build()
    pdf_bytes = buffer.getvalue()
    buffer.close()
    return pdf_bytes
