"""FastAPI application for the Resume Tailoring AI Agent."""

import base64
import shutil
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.agents import analyze_resume_and_jd, build_tailored_resume, evaluate_resume
from app.config import GEMINI_API_KEY
from app.models import BuildRequest, BuildResponse, StructuredResume
from app.pdf_service import compile_latex_to_pdf, extract_text_from_pdf, generate_pdf

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"

app = FastAPI(title="Resume Tailoring AI Agent", version="1.0.0")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


class CompileLatexRequest(BaseModel):
    latex_code: str
    structured_resume: StructuredResume | None = None


@app.get("/")
def read_index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
def health_check():
    return {
        "status": "ok",
        "has_env_api_key": bool(GEMINI_API_KEY),
        "has_pdflatex": bool(shutil.which("pdflatex")),
    }


@app.post("/api/analyze")
async def analyze_endpoint(
    job_description: str = Form(...),
    input_format: Literal["pdf", "latex"] = Form(...),
    latex_code: str = Form(""),
    api_key: str = Form(""),
    resume_file: UploadFile | None = File(None),
):
    """Step 1: Parse resume (PDF or LaTeX) and run the Analyzer Agent against the JD."""
    jd = job_description.strip()
    if not jd:
        raise HTTPException(status_code=400, detail="Job description cannot be empty.")

    resume_text = ""
    if input_format == "pdf":
        if resume_file is None:
            raise HTTPException(status_code=400, detail="Please upload a PDF resume file.")
        file_bytes = await resume_file.read()
        if not file_bytes:
            raise HTTPException(status_code=400, detail="Uploaded PDF file is empty.")
        try:
            resume_text = extract_text_from_pdf(file_bytes)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    else:
        if resume_file is not None and not latex_code.strip():
            raw = await resume_file.read()
            latex_code = raw.decode("utf-8", errors="replace")
        resume_text = latex_code.strip()
        if not resume_text:
            raise HTTPException(
                status_code=400, detail="Please paste LaTeX code or upload a .tex file."
            )

    try:
        analysis = analyze_resume_and_jd(
            resume_text=resume_text,
            input_format=input_format,
            job_description=jd,
            api_key=api_key,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Analyzer Agent error: {exc}") from exc

    return {
        "resume_text": resume_text,
        "input_format": input_format,
        "analysis": analysis.model_dump(),
    }


@app.post("/api/build", response_model=BuildResponse)
def build_endpoint(payload: BuildRequest):
    """Step 2 & 3: Build tailored resume (LaTeX + PDF) and run Evaluator Agent."""
    if not payload.resume_text.strip() or not payload.job_description.strip():
        raise HTTPException(status_code=400, detail="Resume text and job description are required.")

    try:
        tailored = build_tailored_resume(
            resume_text=payload.resume_text,
            input_format=payload.input_format,
            job_description=payload.job_description,
            selected_skills=payload.selected_skills,
            selected_keywords=payload.selected_keywords,
            custom_notes=payload.custom_notes,
            api_key=payload.api_key,
        )

        evaluation = evaluate_resume(
            original_resume=payload.resume_text,
            tailored_latex=tailored.latex_code,
            job_description=payload.job_description,
            approved_skills=payload.selected_skills,
            api_key=payload.api_key,
        )

        pdf_bytes, pdf_engine = generate_pdf(
            tailored.latex_code, tailored.structured_resume
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Build/Evaluation error: {exc}") from exc

    return BuildResponse(
        tailored=tailored,
        evaluation=evaluation,
        pdf_base64=base64.b64encode(pdf_bytes).decode("ascii"),
        pdf_engine=pdf_engine,
    )


@app.post("/api/compile-latex")
def compile_latex_endpoint(payload: CompileLatexRequest):
    """Re-compile user-edited LaTeX to PDF if pdflatex is available."""
    compiled = compile_latex_to_pdf(payload.latex_code)
    if compiled is not None:
        return {
            "pdf_base64": base64.b64encode(compiled).decode("ascii"),
            "pdf_engine": "pdflatex",
        }
    if payload.structured_resume is not None:
        pdf_bytes, engine = generate_pdf(payload.latex_code, payload.structured_resume)
        return {
            "pdf_base64": base64.b64encode(pdf_bytes).decode("ascii"),
            "pdf_engine": engine,
            "note": "pdflatex is not installed; rendered from structured resume.",
        }
    raise HTTPException(
        status_code=400,
        detail="pdflatex is not installed on this machine. You can still download the edited .tex file or compile it on Overleaf.",
    )
