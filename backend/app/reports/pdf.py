from __future__ import annotations

import io
from datetime import datetime, timedelta, timezone
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    KeepTogether,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

from app.domain.decision import DecisionStatus, Verdict
from app.reports.pack import ReadinessPack

NAVY = colors.HexColor("#1e2a5a")
NAVY_DARK = colors.HexColor("#141c3d")
INK = colors.HexColor("#1f2430")
MUTED = colors.HexColor("#5b6275")
BRASS = colors.HexColor("#b8892f")
BRASS_LIGHT = colors.HexColor("#f5ead0")
CREAM = colors.HexColor("#fbf8f1")
LINE = colors.HexColor("#e3e7f5")
GREEN = colors.HexColor("#1f6b3a")
GREEN_LIGHT = colors.HexColor("#e8f4ec")
AMBER = colors.HexColor("#8a4b08")
AMBER_LIGHT = colors.HexColor("#fbf0e2")
RED = colors.HexColor("#a12c2c")
RED_LIGHT = colors.HexColor("#fbeaea")
BLUE_LIGHT = colors.HexColor("#f1f3fa")

INDIA_TIME = timezone(timedelta(hours=5, minutes=30))
PAGE_WIDTH, PAGE_HEIGHT = A4
MARGIN = 18 * mm
CONTENT_WIDTH = PAGE_WIDTH - 2 * MARGIN

STATUS_STYLE = {
    "ready": ("Ready", GREEN, GREEN_LIGHT),
    "confirm": ("Check", AMBER, AMBER_LIGHT),
    "missing": ("Missing", RED, RED_LIGHT),
    "on_portal": ("On portal", NAVY, BLUE_LIGHT),
    "check": ("Check", AMBER, AMBER_LIGHT),
    "keep_ready": ("Keep ready", NAVY, BLUE_LIGHT),
    "later": ("Later", NAVY, BLUE_LIGHT),
    "optional": ("Optional", MUTED, BLUE_LIGHT),
    "not_uploaded": ("Not uploaded", MUTED, BLUE_LIGHT),
}
VERDICT_STYLE = {
    Verdict.APPLICABLE: (GREEN, GREEN_LIGHT),
    Verdict.CONDITIONAL: (AMBER, AMBER_LIGHT),
    Verdict.NOT_APPLICABLE: (MUTED, BLUE_LIGHT),
    Verdict.UNRESOLVED: (RED, RED_LIGHT),
}
HEADLINE_STYLE = {
    DecisionStatus.DETERMINED: (GREEN, GREEN_LIGHT),
    DecisionStatus.INCOMPLETE: (AMBER, AMBER_LIGHT),
    DecisionStatus.HUMAN_REVIEW: (RED, RED_LIGHT),
}


def pdf_text(value: object) -> str:
    text = str(value).replace("₹", "Rs. ").replace("\u2011", "-")
    kept = []
    dropped = 0
    for char in text:
        try:
            char.encode("cp1252")
        except UnicodeEncodeError:
            dropped += 1
            continue
        kept.append(char)
    if dropped and dropped >= max(3, len(text) // 3):
        return "(written in your language; see the app)"
    return escape(" ".join("".join(kept).split()))


def _styles() -> dict[str, ParagraphStyle]:
    base = ParagraphStyle("base", fontName="Helvetica", fontSize=9.2, leading=12.6, textColor=INK, alignment=TA_LEFT)
    return {
        "base": base,
        "small": ParagraphStyle("small", parent=base, fontSize=8, leading=10.6, textColor=MUTED),
        "cell": ParagraphStyle("cell", parent=base, fontSize=8.6, leading=11.2),
        "cell_bold": ParagraphStyle("cell_bold", parent=base, fontSize=8.6, leading=11.2, fontName="Helvetica-Bold"),
        "head": ParagraphStyle(
            "head", parent=base, fontSize=7.6, leading=9.6, textColor=MUTED, fontName="Helvetica-Bold"
        ),
        "h1": ParagraphStyle(
            "h1", parent=base, fontName="Helvetica-Bold", fontSize=21, leading=25, textColor=NAVY_DARK
        ),
        "h2": ParagraphStyle(
            "h2", parent=base, fontName="Helvetica-Bold", fontSize=12.5, leading=16, textColor=NAVY_DARK, spaceBefore=14
        ),
        "kicker": ParagraphStyle("kicker", parent=base, fontName="Helvetica-Bold", fontSize=7.6, textColor=BRASS),
        "headline": ParagraphStyle("headline", parent=base, fontName="Helvetica-Bold", fontSize=13.5, leading=17),
        "chip": ParagraphStyle("chip", parent=base, fontName="Helvetica-Bold", fontSize=7.4, leading=9),
    }


def _chip(status: str, styles: dict[str, ParagraphStyle]) -> Table:
    label, ink, fill = STATUS_STYLE.get(status, (status.replace("_", " ").title(), MUTED, BLUE_LIGHT))
    style = ParagraphStyle("c", parent=styles["chip"], textColor=ink)
    chip = Table([[Paragraph(pdf_text(label), style)]], hAlign="LEFT")
    chip.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), fill),
                ("ROUNDEDCORNERS", [4, 4, 4, 4]),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
            ]
        )
    )
    return chip


def _table(rows: list[list[object]], widths: list[float], styles: dict[str, ParagraphStyle]) -> Table:
    table = Table(rows, colWidths=widths, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), CREAM),
                ("LINEBELOW", (0, 0), (-1, 0), 0.8, BRASS),
                ("LINEBELOW", (0, 1), (-1, -1), 0.4, LINE),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    return table


def _head(cells: list[str], styles: dict[str, ParagraphStyle]) -> list[Paragraph]:
    return [Paragraph(pdf_text(cell).upper(), styles["head"]) for cell in cells]


def _callout(flowables: list[object], ink: colors.Color, fill: colors.Color) -> Table:
    box = Table([[flowables]], colWidths=[CONTENT_WIDTH])
    box.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), fill),
                ("LINEBEFORE", (0, 0), (0, -1), 3, ink),
                ("LEFTPADDING", (0, 0), (-1, -1), 12),
                ("RIGHTPADDING", (0, 0), (-1, -1), 12),
                ("TOPPADDING", (0, 0), (-1, -1), 10),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
            ]
        )
    )
    return box


def _section(title: str, number: int, styles: dict[str, ParagraphStyle]) -> Paragraph:
    return Paragraph(f'<font color="#b8892f">{number:02d}</font>&nbsp;&nbsp;{pdf_text(title)}', styles["h2"])


def _decorate(pack: ReadinessPack):
    return page_decorator(pack.reference, pack.generated_at, pack.ruleset_version)


def page_decorator(reference: str, generated_at: datetime, ruleset_version: str):
    stamp = generated_at.astimezone(INDIA_TIME).strftime("%d %b %Y, %H:%M IST")

    def draw(canvas, document) -> None:
        canvas.saveState()
        canvas.setFillColor(NAVY_DARK)
        canvas.rect(0, PAGE_HEIGHT - 11 * mm, PAGE_WIDTH, 11 * mm, stroke=0, fill=1)
        canvas.setFillColor(BRASS)
        canvas.rect(0, PAGE_HEIGHT - 11.8 * mm, PAGE_WIDTH, 0.8 * mm, stroke=0, fill=1)
        canvas.setFillColor(colors.white)
        canvas.setFont("Helvetica-Bold", 8.4)
        canvas.drawString(MARGIN, PAGE_HEIGHT - 7 * mm, "KARIGAR SAATHI")
        canvas.setFont("Helvetica-Bold", 7.6)
        canvas.drawRightString(
            PAGE_WIDTH - MARGIN,
            PAGE_HEIGHT - 7 * mm,
            "DRAFT ONLY - NOT SUBMITTED TO ANY GOVERNMENT PORTAL - NOT GST APPROVAL",
        )
        canvas.setFillColor(colors.Color(0.72, 0.54, 0.18, alpha=0.07))
        canvas.setFont("Helvetica-Bold", 92)
        canvas.translate(PAGE_WIDTH / 2, PAGE_HEIGHT / 2)
        canvas.rotate(38)
        canvas.drawCentredString(0, -30, "DRAFT ONLY")
        canvas.restoreState()
        canvas.saveState()
        canvas.setStrokeColor(LINE)
        canvas.setLineWidth(0.6)
        canvas.line(MARGIN, 13 * mm, PAGE_WIDTH - MARGIN, 13 * mm)
        canvas.setFont("Helvetica", 7.2)
        canvas.setFillColor(MUTED)
        canvas.drawString(MARGIN, 9 * mm, f"Reference {reference}  |  Prepared {stamp}  |  Rules {ruleset_version}")
        canvas.drawRightString(PAGE_WIDTH - MARGIN, 9 * mm, f"Page {document.page}")
        canvas.restoreState()

    return draw


def render_pdf(pack: ReadinessPack) -> bytes:
    styles = _styles()
    buffer = io.BytesIO()
    document = BaseDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=20 * mm,
        bottomMargin=18 * mm,
        title=f"{pack.title} (DRAFT ONLY)",
        author="Karigar Saathi",
        subject="Draft readiness pack for FORM GST REG-01. Not submitted. Not GST approval.",
        creator="Karigar Saathi",
    )
    frame = Frame(MARGIN, 18 * mm, CONTENT_WIDTH, PAGE_HEIGHT - 38 * mm, id="body", showBoundary=0)
    document.addPageTemplates([PageTemplate(id="page", frames=[frame], onPage=_decorate(pack))])
    story: list[object] = []

    story.append(Paragraph("GST REGISTRATION READINESS PACK", styles["kicker"]))
    story.append(Spacer(1, 3))
    story.append(Paragraph(pdf_text(pack.title), styles["h1"]))
    story.append(Paragraph(pdf_text(pack.subtitle), styles["small"]))
    story.append(Spacer(1, 10))
    ink, fill = HEADLINE_STYLE[pack.status]
    story.append(
        _callout(
            [
                Paragraph(pdf_text(pack.headline), ParagraphStyle("hl", parent=styles["headline"], textColor=ink)),
                Spacer(1, 4),
                Paragraph(pdf_text(pack.summary), styles["base"]),
            ],
            ink,
            fill,
        )
    )
    story.append(Spacer(1, 8))
    readiness = pack.readiness
    metrics = [
        (str(readiness.ready), "form fields ready"),
        (str(readiness.confirm), "to check"),
        (str(readiness.missing), "missing"),
        (f"{readiness.documents_ready}/{readiness.documents_needed}", "required documents ready"),
    ]
    tiles = Table(
        [
            [Paragraph(f'<font size="16"><b>{value}</b></font>', styles["base"]) for value, _ in metrics],
            [Paragraph(pdf_text(label), styles["small"]) for _, label in metrics],
        ],
        colWidths=[CONTENT_WIDTH / 4] * 4,
    )
    tiles.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), CREAM),
                ("LINEAFTER", (0, 0), (-2, -1), 0.6, colors.white),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, 0), 8),
                ("BOTTOMPADDING", (0, -1), (-1, -1), 8),
            ]
        )
    )
    story.append(tiles)

    number = 1
    story.append(_section("Result from the rulebook", number, styles))
    rows = [_head(["Question", "Result", "What it means"], styles)]
    for verdict in [pack.registration, *pack.options, *pack.requirements]:
        explanation = pdf_text(verdict.explanation)
        if verdict.conditions:
            explanation += "<br/>" + "<br/>".join(f"&bull; {pdf_text(c)}" for c in verdict.conditions)
        v_ink, v_fill = VERDICT_STYLE[verdict.verdict]
        chip = Table(
            [[Paragraph(pdf_text(verdict.verdict_label), ParagraphStyle("v", parent=styles["chip"], textColor=v_ink))]]
        )
        chip.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), v_fill), ("ROUNDEDCORNERS", [4, 4, 4, 4])]))
        rows.append(
            [Paragraph(pdf_text(verdict.title), styles["cell_bold"]), chip, Paragraph(explanation, styles["cell"])]
        )
    story.append(_table(rows, [42 * mm, 34 * mm, CONTENT_WIDTH - 76 * mm], styles))

    number += 1
    story.append(_section("Draft FORM GST REG-01 field sheet", number, styles))
    story.append(
        Paragraph(
            "Copy these into the portal yourself. Fields marked <b>On portal</b> are entered or verified only there.",
            styles["small"],
        )
    )
    for section in pack.reg01:
        rows = [_head([section.title, "Draft value", "Status"], styles)]
        for item in section.fields:
            value = pdf_text(item.value)
            if item.note:
                value += f'<br/><font color="#5b6275" size="7.6">{pdf_text(item.note)}</font>'
            rows.append(
                [
                    Paragraph(pdf_text(item.field), styles["cell_bold"]),
                    Paragraph(value, styles["cell"]),
                    _chip(item.status, styles),
                ]
            )
        story.append(Spacer(1, 6))
        story.append(KeepTogether(_table(rows, [52 * mm, CONTENT_WIDTH - 78 * mm, 26 * mm], styles)))

    number += 1
    story.append(_section("Documents checklist", number, styles))
    story.append(
        Paragraph(
            "From CBIC Circular No. 257/03/2026-GST (Annexures II and III). "
            "Officers are told not to ask for other documents.",
            styles["small"],
        )
    )
    rows = [_head(["Document", "Status", "What is needed"], styles)]
    for item in pack.checklist:
        rows.append(
            [
                Paragraph(pdf_text(item.title), styles["cell_bold"]),
                _chip(item.status, styles),
                Paragraph(pdf_text(item.detail), styles["cell"]),
            ]
        )
    story.append(Spacer(1, 4))
    story.append(_table(rows, [50 * mm, 26 * mm, CONTENT_WIDTH - 76 * mm], styles))

    number += 1
    story.append(_section("What you told us", number, styles))
    rows = [_head(["Fact", "Value", "Status", "Where it came from"], styles)]
    for fact in pack.facts:
        rows.append(
            [Paragraph(pdf_text(x), styles["cell"]) for x in (fact.label, fact.value, fact.status, fact.source)]
        )
    story.append(_table(rows, [52 * mm, 48 * mm, 26 * mm, CONTENT_WIDTH - 126 * mm], styles))

    number += 1
    story.append(_section("For your chartered accountant", number, styles))
    review: list[object] = []
    for title, items in (
        ("Conflicting facts", pack.conflicts),
        ("Why a professional review is needed", pack.escalations),
        ("Questions still open", pack.open_questions),
    ):
        if items:
            review.append(Paragraph(f"<b>{pdf_text(title)}</b>", styles["base"]))
            review.extend(Paragraph(f"&bull; {pdf_text(item)}", styles["cell"]) for item in items)
            review.append(Spacer(1, 5))
    for case in pack.unresolved:
        review.append(Paragraph(f"<b>{pdf_text(case.title)}</b>", styles["base"]))
        review.append(Paragraph(pdf_text(case.description), styles["cell"]))
        review.extend(Paragraph(f"&bull; {pdf_text(q)}", styles["cell"]) for q in case.questions_for_ca)
        review.append(Spacer(1, 5))
    if not review:
        review.append(Paragraph("No conflicts or unresolved questions were found on the facts given.", styles["base"]))
    story.append(_callout(review, BRASS, BRASS_LIGHT))

    number += 1
    story.append(_section("Sources", number, styles))
    for index, citation in enumerate(pack.citations, start=1):
        line = (
            f"<b>[{index}]</b> {pdf_text(citation.document_title)}. {pdf_text(citation.notification)}, "
            f"{pdf_text(citation.clause)}. In force from {citation.effective_date.isoformat()}. "
            f'<font color="#1e2a5a">{pdf_text(citation.source_url)}</font>'
        )
        if citation.source_kind == "secondary":
            line += " <i>(copy hosted by a third party)</i>"
        story.append(Paragraph(line, styles["small"]))
        story.append(Spacer(1, 2))

    story.append(Spacer(1, 10))
    story.append(
        _callout(
            [Paragraph(f"<b>{pdf_text(pack.draft_notice)}</b>", styles["base"]), Spacer(1, 3)]
            + [Paragraph(pdf_text(item), styles["small"]) for item in pack.disclaimers],
            NAVY,
            BLUE_LIGHT,
        )
    )
    document.build(story)
    return buffer.getvalue()
