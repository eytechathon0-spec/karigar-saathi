from __future__ import annotations

import hashlib
import io
from datetime import datetime

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import BaseDocTemplate, Frame, PageTemplate, Paragraph, Spacer

from app.application import ApplicationDraft
from app.reports.pdf import (
    AMBER,
    AMBER_LIGHT,
    BLUE_LIGHT,
    CONTENT_WIDTH,
    GREEN,
    GREEN_LIGHT,
    MARGIN,
    MUTED,
    NAVY,
    PAGE_HEIGHT,
    RED,
    RED_LIGHT,
    _callout,
    _head,
    _section,
    _styles,
    _table,
    page_decorator,
    pdf_text,
)

ORIGIN_LABELS = {
    "you": "Typed by you",
    "spoken": "Said by you",
    "conversation": "From your conversation",
    "document": "Read from your document",
    "earlier_answer": "Same as above",
    "suggested": "Suggested; please check",
    "derived": "Filled in for you",
    "rulebook": "From the rulebook",
}
DECLARATION = (
    "I hereby solemnly affirm and declare that the information given herein above is true and correct "
    "to the best of my knowledge and belief and nothing has been concealed therefrom."
)
DRAFT_WARNING = (
    "This is a mock draft prepared from your answers so you, or your chartered accountant, can check every "
    "detail before filing. It has NOT been submitted to the GST portal or any government system. It is not a "
    "GST registration, a GSTIN or an approval. Fill and sign the real FORM GST REG-01 yourself on www.gst.gov.in."
)


def _value_cell(row, styles: dict[str, ParagraphStyle]) -> Paragraph:
    if row.state == "missing":
        return Paragraph('<font color="#a12c2c"><b>Missing</b></font>', styles["cell"])
    if row.state == "problem":
        return Paragraph(f'{pdf_text(row.value)} <font color="#8a4b08"><b>(check)</b></font>', styles["cell"])
    if not row.value:
        return Paragraph('<font color="#5b6275">Not given (optional)</font>', styles["cell"])
    style = styles["cell_bold"] if row.state != "fixed" else styles["cell"]
    return Paragraph(pdf_text(row.value), style)


def render_application_pdf(draft: ApplicationDraft, generated_at: datetime, session_id: str) -> bytes:
    styles = _styles()
    reference = hashlib.sha256(session_id.encode()).hexdigest()[:8].upper()
    buffer = io.BytesIO()
    document = BaseDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=20 * mm,
        bottomMargin=18 * mm,
        title="Mock FORM GST REG-01 (DRAFT ONLY)",
        author="Karigar Saathi",
        subject="Mock application for GST registration. Not submitted. Not GST approval.",
        creator="Karigar Saathi",
    )
    frame = Frame(MARGIN, 18 * mm, CONTENT_WIDTH, PAGE_HEIGHT - 38 * mm, id="body", showBoundary=0)
    decorate = page_decorator(reference, generated_at, draft.ruleset_version)
    document.addPageTemplates([PageTemplate(id="page", frames=[frame], onPage=decorate)])
    story: list[object] = []

    story.append(Paragraph("MOCK APPLICATION - DRAFT ONLY", styles["kicker"]))
    story.append(Spacer(1, 3))
    story.append(Paragraph(f"{pdf_text(draft.form)}: Application for registration", styles["h1"]))
    story.append(
        Paragraph(
            f"Proprietorship  |  Form fields as of {pdf_text(draft.version)}  |  Prepared by Karigar Saathi",
            styles["small"],
        )
    )
    story.append(Spacer(1, 10))
    story.append(_callout([Paragraph(pdf_text(DRAFT_WARNING), styles["base"])], AMBER, AMBER_LIGHT))
    story.append(Spacer(1, 8))
    story.append(
        _callout(
            [
                Paragraph(
                    f"Why you are applying: {pdf_text(draft.pathway_label)}",
                    ParagraphStyle("why", parent=styles["headline"], textColor=NAVY),
                ),
                Spacer(1, 3),
                Paragraph(pdf_text(draft.registration_explanation), styles["base"]),
            ],
            NAVY,
            BLUE_LIGHT,
        )
    )
    story.append(Spacer(1, 8))
    if draft.complete:
        status = [
            Paragraph(
                f"All {draft.required_total} required details are filled.",
                ParagraphStyle("ok", parent=styles["headline"], textColor=GREEN),
            ),
            Spacer(1, 3),
            Paragraph(
                "Check entries marked 'Suggested; please check' before you copy them to the portal.", styles["base"]
            ),
        ]
        story.append(_callout(status, GREEN, GREEN_LIGHT))
    else:
        missing = ", ".join(pdf_text(item) for item in draft.missing)
        status = [
            Paragraph(
                f"{len(draft.missing)} required details are still missing "
                f"({draft.required_filled} of {draft.required_total} filled).",
                ParagraphStyle("miss", parent=styles["headline"], textColor=RED),
            ),
            Spacer(1, 3),
            Paragraph(missing, styles["base"]),
        ]
        story.append(_callout(status, RED, RED_LIGHT))

    widths = [CONTENT_WIDTH * 0.36, CONTENT_WIDTH * 0.40, CONTENT_WIDTH * 0.24]
    for number, section in enumerate(draft.sections, start=1):
        rows: list[list[object]] = [_head(["Detail", "Entry", "Where it came from"], styles)]
        for row in section.rows:
            label = pdf_text(row.label) + (' <font color="#a12c2c">*</font>' if row.required else "")
            detail = [Paragraph(label, styles["cell"])]
            if row.note:
                detail.append(Paragraph(pdf_text(row.note), styles["small"]))
            origin = ORIGIN_LABELS.get(row.origin or "", "") if row.state != "missing" else ""
            rows.append([detail, _value_cell(row, styles), Paragraph(pdf_text(origin), styles["small"])])
        heading = _section(section.title, number, styles)
        heading.keepWithNext = 1
        reference_line = Paragraph(
            pdf_text(section.form_ref), ParagraphStyle("ref", parent=styles["small"], keepWithNext=1)
        )
        story.extend([heading, reference_line, Spacer(1, 4), _table(rows, widths, styles)])
    story.append(Spacer(1, 6))
    story.append(Paragraph('<font color="#a12c2c">*</font> Required on the portal for your case.', styles["small"]))

    place = next((row.value for section in draft.sections for row in section.rows if row.id == "place"), "")
    story.append(_section("Declaration you will sign on the portal", len(draft.sections) + 1, styles))
    story.append(Spacer(1, 4))
    story.append(Paragraph(pdf_text(DECLARATION), styles["base"]))
    story.append(Spacer(1, 8))
    story.append(
        Paragraph(
            f"Place: <b>{pdf_text(place) or '__________'}</b>&nbsp;&nbsp;&nbsp;&nbsp;Date: __________"
            "&nbsp;&nbsp;&nbsp;&nbsp;Signature: to be given by you with an OTP (EVC) on the GST portal",
            styles["base"],
        )
    )

    story.append(_section("Sources", len(draft.sections) + 2, styles))
    for source in draft.sources:
        story.append(
            Paragraph(
                f"<b>{pdf_text(source.title)}</b>, {pdf_text(source.clause)}. "
                f'<font color="#5b6275">{pdf_text(source.url)}</font>',
                styles["small"],
            )
        )
        story.append(Spacer(1, 2))
    story.append(Spacer(1, 6))
    story.append(
        Paragraph(
            "Karigar Saathi never submits anything to the GST portal and never asks for OTPs or passwords.",
            ParagraphStyle("foot", parent=styles["small"], textColor=MUTED),
        )
    )
    document.build(story)
    return buffer.getvalue()
