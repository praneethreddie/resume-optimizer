"""Tests for Resume Tailoring AI Agent endpoints, PDF extraction, and PDF generation."""

import asyncio
import base64
import httpx

from app.models import (
    AnalysisResult,
    EvaluationResult,
    KeywordSuggestion,
    MissingSkillItem,
    ResumeSectionItem,
    SkillGroup,
    StructuredResume,
    TailoredResumeResult,
)
from app.pdf_service import extract_text_from_pdf, generate_pdf, render_structured_resume_pdf
from main import app


def _request(method: str, url: str, **kwargs) -> httpx.Response:
    async def _do():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as ac:
            return await ac.request(method, url, **kwargs)

    return asyncio.run(_do())


def _sample_structured_resume() -> StructuredResume:
    return StructuredResume(
        full_name="Jane Doe",
        contact_line="jane@example.com | github.com/janedoe | San Francisco, CA",
        summary="Backend engineer focused on Python APIs and distributed systems.",
        skills=[SkillGroup(category="Languages", items=["Python", "SQL"])],
        experience=[
            ResumeSectionItem(
                title="Software Engineer",
                subtitle="Acme Corp",
                date_range="2022 - Present",
                location="Remote",
                bullets=["Built FastAPI microservices handling 5k req/min."],
            )
        ],
        projects=[],
        education=[
            ResumeSectionItem(
                title="B.S. Computer Science",
                subtitle="State University",
                date_range="2018 - 2022",
                bullets=[],
            )
        ],
        certifications=[],
    )


def test_health_and_index():
    res_index = _request("GET", "/")
    assert res_index.status_code == 200
    assert "Resume Tailor AI" in res_index.text

    res_health = _request("GET", "/api/health")
    assert res_health.status_code == 200
    data = res_health.json()
    assert data["status"] == "ok"


def test_pdf_roundtrip_generation_and_extraction():
    resume = _sample_structured_resume()
    pdf_bytes = render_structured_resume_pdf(resume)
    assert pdf_bytes.startswith(b"%PDF-")

    extracted = extract_text_from_pdf(pdf_bytes)
    assert "Jane Doe" in extracted
    assert "FastAPI" in extracted


def test_analyze_latex_endpoint(monkeypatch):
    mock_analysis = AnalysisResult(
        current_match_score=68,
        matched_skills=["SQL"],
        missing_skills=[
            MissingSkillItem(
                skill="Python",
                category="Language",
                importance="high",
                reason="Required for backend services.",
            )
        ],
        missing_keywords=[
            KeywordSuggestion(keyword="REST APIs", context="Highlight API design in experience.")
        ],
        improvement_notes=["Quantify latency improvements."],
    )

    monkeypatch.setattr("main.analyze_resume_and_jd", lambda **kwargs: mock_analysis)

    res = _request(
        "POST",
        "/api/analyze",
        data={
            "job_description": "Looking for a Python backend engineer with REST APIs.",
            "input_format": "latex",
            "latex_code": r"\documentclass{article}\begin{document}Jane Doe - SQL\end{document}",
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["analysis"]["current_match_score"] == 68
    assert body["analysis"]["missing_skills"][0]["skill"] == "Python"


def test_analyze_pdf_upload_endpoint(monkeypatch):
    mock_analysis = AnalysisResult(
        current_match_score=75,
        matched_skills=["Python"],
        missing_skills=[],
        missing_keywords=[],
        improvement_notes=[],
    )
    monkeypatch.setattr("main.analyze_resume_and_jd", lambda **kwargs: mock_analysis)

    pdf_bytes = render_structured_resume_pdf(_sample_structured_resume())
    res = _request(
        "POST",
        "/api/analyze",
        data={
            "job_description": "Python FastAPI engineer",
            "input_format": "pdf",
        },
        files={"resume_file": ("resume.pdf", pdf_bytes, "application/pdf")},
    )
    assert res.status_code == 200
    assert "Jane Doe" in res.json()["resume_text"]


def test_build_and_evaluate_endpoint(monkeypatch):
    structured = _sample_structured_resume()
    sample_latex = r"\documentclass{article}\begin{document}Jane Doe - Python\end{document}"

    mock_tailored = TailoredResumeResult(
        latex_code=sample_latex,
        structured_resume=structured,
        changes_made=["Added user-selected skill: Python"],
    )
    mock_eval = EvaluationResult(
        overall_score=91,
        keyword_coverage_score=90,
        impact_score=88,
        truthfulness_passed=True,
        truthfulness_notes="Only user-approved skill Python was added.",
        strengths=["Strong backend alignment"],
        remaining_gaps=[],
        verdict="Strong match for the role.",
    )

    monkeypatch.setattr("main.build_tailored_resume", lambda **kwargs: mock_tailored)
    monkeypatch.setattr("main.evaluate_resume", lambda **kwargs: mock_eval)

    res = _request(
        "POST",
        "/api/build",
        json={
            "resume_text": "Jane Doe - SQL",
            "input_format": "latex",
            "job_description": "Python backend engineer",
            "selected_skills": ["Python"],
            "selected_keywords": ["REST APIs"],
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert data["tailored"]["latex_code"] == sample_latex
    assert data["evaluation"]["overall_score"] == 91
    assert data["evaluation"]["truthfulness_passed"] is True

    decoded_pdf = base64.b64decode(data["pdf_base64"])
    assert decoded_pdf.startswith(b"%PDF-")
    _, engine = generate_pdf(sample_latex, structured)
    assert engine in ("pdflatex", "reportlab")
