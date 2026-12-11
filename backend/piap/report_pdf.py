"""Printable report layout for PIAP exports."""

from io import BytesIO
from xml.sax.saxutils import escape

from fastapi import HTTPException
from fastapi.responses import Response
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

MAX_PDF_ROWS = 2000
INK = colors.HexColor("#172d28")
GREEN = colors.HexColor("#226451")


def pdf_report(name, metadata, totals, rows):
    if len(rows) > MAX_PDF_ROWS + 1:
        raise HTTPException(413, "PDF supports up to 2,000 rows. Narrow the report or download CSV or Excel.")
    buffer = BytesIO()
    title = f"PIAP | {name.replace('-', ' ').title()}"
    document = SimpleDocTemplate(buffer, pagesize=landscape(A4), title=title, author="PIAP",
                                 leftMargin=30, rightMargin=30, topMargin=32, bottomMargin=38)
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("PIAP title", parent=styles["Title"], textColor=GREEN,
                                 alignment=0, spaceAfter=12)
    body = ParagraphStyle("PIAP cell", fontName="Helvetica", textColor=INK, fontSize=8, leading=10)
    thick = ParagraphStyle("PIAP label", parent=body, fontName="Helvetica-Bold")
    white = ParagraphStyle("PIAP header", parent=thick, textColor=colors.white)

    def label(value):
        words = str(value).replace("_", " ").capitalize().split()
        return " ".join(word.upper() if word.lower() in {"cogs", "id", "sku", "utc", "usd"} else word
                        for word in words)

    def paragraph(value, style=body):
        return Paragraph(escape("Unavailable" if value is None else str(value)), style)

    story = [Paragraph(escape(title), title_style)]
    context = [(label(key), "All dates" if value is None and "date inclusive" in key else value)
               for key, value in metadata if key != "PIAP report"]
    table = Table([(paragraph(label(key), thick), paragraph(value)) for key, value in [*context, *totals]],
                  colWidths=[document.width * 0.29, document.width * 0.71], hAlign="LEFT")
    table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                               ("ROWBACKGROUNDS", (0, 0), (-1, -1),
                                [colors.HexColor("#f1f6f3"), colors.white])]))
    story.extend([table, Spacer(1, 12)])
    if len(rows) <= 1:
        story.append(Paragraph("No rows match this report.", body))
    else:
        width_weights = [
            min(3.8, max(1, len(str(header)) / 17,
                         *(len(str(row[index])) / 24 for row in rows[1:31])))
            for index, header in enumerate(rows[0])
        ]
        minimum = min(60, document.width / len(width_weights) * 0.8)
        remaining = document.width - minimum * len(width_weights)
        widths = [minimum + remaining * weight / sum(width_weights) for weight in width_weights]
        cells = [[paragraph(label(cell), white) for cell in rows[0]],
                 *[[paragraph(cell) for cell in row] for row in rows[1:]]]
        table = LongTable(cells, colWidths=widths, repeatRows=1, splitInRow=1, hAlign="LEFT")
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), GREEN),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f1f6f3")]),
            ("LINEBELOW", (0, 0), (-1, 0), 0.6, GREEN),
        ]))
        story.append(table)

    def footer(canvas, doc):
        canvas.setFillColor(INK)
        canvas.setFont("Helvetica", 8)
        canvas.drawString(30, 20, "PIAP | Demonstration data")
        canvas.drawRightString(doc.pagesize[0] - 30, 20, f"Page {doc.page}")

    document.build(story, onFirstPage=footer, onLaterPages=footer)
    return Response(buffer.getvalue(), media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="piap-{name}.pdf"',
        "X-Content-Type-Options": "nosniff",
    })
