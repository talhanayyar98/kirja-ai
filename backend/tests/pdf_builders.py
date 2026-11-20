"""Builds small PDFs in memory for tests that need a specific page layout."""

import io

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas


def text_pdf(pages: list[list[str]], *, password: str | None = None) -> bytes:
    """A PDF with a real text layer: one page per entry, one line of text per string."""
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4, invariant=1, encrypt=password)
    for lines in pages:
        y = A4[1] - 72
        for line in lines:
            pdf.drawString(72, y, line)
            y -= 16
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()
