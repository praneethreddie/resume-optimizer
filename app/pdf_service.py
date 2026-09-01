"""PDF text extraction, LaTeX compilation (when available), and ReportLab PDF generation."""

import io
import shutil
import subprocess
import tempfile
from pathlib import Path
from xml.sax.saxutils import escape

from pypdf import PdfReader
from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer

from app.models import StructuredResume


def extract_text_from_pdf(pdf_bytes: bytes) -> str:
    """Extract readable text from an uploaded PDF file."""
    reader = PdfReader(io.BytesIO(pdf_bytes))
    pages: list[str] = []
    for page in reader.pages:
        text = page.extract_text() or ""
        if text.strip():
            pages.append(text.strip())
    extracted = "\n\n".join(pages).strip()
    if not extracted:
        raise ValueError(
            "Could not extract text from this PDF. If it is a scanned image PDF, please paste LaTeX or use a text-based PDF."
        )
    return extracted


def compile_latex_to_pdf(latex_code: str) -> bytes | None:
    """Compile LaTeX code with pdflatex if installed on PATH; return PDF bytes or None."""
    pdflatex_path = shutil.which("pdflatex")
    if not pdflatex_path or not latex_code.strip():
        return None

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = Path(tmp_dir)
        tex_file = tmp_path / "resume.tex"
        tex_file.write_text(latex_code, encoding="utf-8")

        try:
            subprocess.run(
                [pdflatex_path, "-interaction=nonstopmode", "-halt-on-error", "resume.tex"],
                cwd=tmp_path,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=25,
                check=False,
            )
        except (subprocess.SubprocessError, OSError):
            return None

        pdf_file = tmp_path / "resume.pdf"
        if pdf_file.exists():
            return pdf_file.read_bytes()
    return None


def _safe(text: str) -> str:
    """Escape XML/HTML characters for ReportLab Paragraph."""
    return escape(text or "")


def render_structured_resume_pdf(resume: StructuredResume) -> bytes:
    """Render a clean, ATS-friendly resume PDF using ReportLab."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=LETTER,
        leftMargin=0.6 * inch,
        rightMargin=0.6 * inch,
        topMargin=0.5 * inch,
        bottomMargin=0.5 * inch,
    )

    base = getSampleStyleSheet()
    name_style = ParagraphStyle(
        "ResumeName",
        parent=base["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=18,
        leading=22,
        textColor=colors.HexColor("#111827"),
        spaceAfter=2,
    )
    contact_style = ParagraphStyle(
        "ResumeContact",
        parent=base["Normal"],
        fontName="Helvetica",
        fontSize=9,
        leading=12,
        textColor=colors.HexColor("#4B5563"),
        spaceAfter=8,
    )
    section_style = ParagraphStyle(
        "ResumeSection",
        parent=base["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=10.5,
        leading=13,
        textColor=colors.HexColor("#1E3A8A"),
        spaceBefore=8,
        spaceAfter=3,
    )
    item_title_style = ParagraphStyle(
        "ItemTitle",
        parent=base["Normal"],
        fontName="Helvetica-Bold",
        fontSize=9.5,
        leading=12.5,
        textColor=colors.HexColor("#111827"),
        spaceBefore=3,
        spaceAfter=1,
    )
    item_sub_style = ParagraphStyle(
        "ItemSub",
        parent=base["Normal"],
        fontName="Helvetica-Oblique",
        fontSize=8.8,
        leading=11.5,
        textColor=colors.HexColor("#374151"),
        spaceAfter=2,
    )
    body_style = ParagraphStyle(
        "ResumeBody",
        parent=base["Normal"],
        fontName="Helvetica",
        fontSize=9,
        leading=12.2,
        textColor=colors.HexColor("#1F2937"),
        spaceAfter=2,
    )
    bullet_style = ParagraphStyle(
        "ResumeBullet",
        parent=body_style,
        leftIndent=12,
        firstLineIndent=-8,
        spaceAfter=1.5,
    )

    story = []

    def add_section_header(title: str) -> None:
        story.append(Paragraph(_safe(title.upper()), section_style))
        story.append(
            HRFlowable(
                width="100%",
                thickness=0.7,
                color=colors.HexColor("#CBD5E1"),
                spaceAfter=4,
            )
        )

    story.append(Paragraph(_safe(resume.full_name), name_style))
    if resume.contact_line:
        story.append(Paragraph(_safe(resume.contact_line), contact_style))

    if resume.summary:
        add_section_header("Summary")
        story.append(Paragraph(_safe(resume.summary), body_style))

    if resume.skills:
        add_section_header("Technical Skills")
        for group in resume.skills:
            items_text = ", ".join(group.items)
            story.append(
                Paragraph(
                    f"<b>{_safe(group.category)}:</b> {_safe(items_text)}",
                    body_style,
                )
            )

    def add_items_section(header: str, items: list) -> None:
        if not items:
            return
        add_section_header(header)
        for item in items:
            meta_parts = [p for p in [item.subtitle, item.location, item.date_range] if p]
            story.append(Paragraph(_safe(item.title), item_title_style))
            if meta_parts:
                story.append(Paragraph(_safe(" | ".join(meta_parts)), item_sub_style))
            for bullet in item.bullets:
                story.append(Paragraph(f"• {_safe(bullet)}", bullet_style))
            story.append(Spacer(1, 3))

    add_items_section("Experience", resume.experience)
    add_items_section("Projects", resume.projects)
    add_items_section("Education", resume.education)

    if resume.certifications:
        add_section_header("Certifications")
        for cert in resume.certifications:
            story.append(Paragraph(f"• {_safe(cert)}", bullet_style))

    doc.build(story)
    return buffer.getvalue()


def generate_pdf(
    latex_code: str,
    structured_resume: StructuredResume | None = None,
) -> tuple[bytes, str]:
    """Generate PDF bytes, preferring pdflatex if installed and falling back to ReportLab."""
    compiled = compile_latex_to_pdf(latex_code)
    if compiled is not None:
        return compiled, "pdflatex"

    if structured_resume is not None:
        return render_structured_resume_pdf(structured_resume), "reportlab"

    raise RuntimeError(
        "pdflatex is not installed on this system and no structured resume was provided for fallback PDF rendering."
    )
