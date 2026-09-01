# Resume Optimizer (`resume-optimizer`)

A multi-agent AI resume tailoring application built with **Python**, **FastAPI**, and the **Google Gemini API**. It solves a core problem with AI resume tools—**skill hallucination**—by introducing a human-in-the-loop skill-selection step and an independent Evaluator Agent that audits truthfulness and ATS alignment.

---

## Key Features

- **Dual Input Support:** Upload a **PDF** resume (`pypdf` text extraction) or paste/upload **LaTeX** (`.tex`) code, along with any target Job Description.
- **Interactive Gap Analysis:** Identifies matched skills, missing ATS keywords, and **missing skills as clickable chips**—only skills you explicitly confirm you know are added.
- **Dual Output (LaTeX + PDF):**
  - **Editable LaTeX Code:** Copyable code editor + `.tex` download so you can make fine-grained tweaks.
  - **Instant PDF Preview & Download:** Automatically compiles via `pdflatex` if installed, or falls back to a built-in **ReportLab** ATS-friendly PDF renderer so it works out of the box.
- **Independent Evaluator Agent:** Audits the final tailored resume against the Job Description and original resume for match score, keyword coverage, bullet impact, and **truthfulness**.

---

## Multi-Agent Architecture

The system orchestrates **three specialized Gemini agents** using structured JSON outputs (`pydantic` schemas via `google-genai`):

| Agent | Role | Inputs | Outputs |
| :--- | :--- | :--- | :--- |
| **1. Analyzer Agent** | Scans resume & JD for gaps | Base resume (PDF text or LaTeX) + JD | Baseline match %, matched skills, clickable missing skills, missing ATS keywords, improvement notes |
| **2. Builder Agent** | Tailors resume truthfully | Base resume + JD + **user-selected skills/keywords** + notes | Complete compilable `latex_code`, `structured_resume` JSON (for PDF), and list of `changes_made` |
| **3. Evaluator Agent** | Independent ATS & truthfulness critic | Original resume + tailored LaTeX + JD + approved skills | Overall score, keyword coverage, impact score, `truthfulness_passed` flag, strengths, remaining gaps, verdict |

---

## System Flow Diagram

```mermaid
flowchart TD
    A["User Input: PDF or LaTeX Resume + Job Description"] --> B{"Input Format?"}
    B -- PDF --> C["pypdf: Extract Text"]
    B -- LaTeX --> D["Read .tex / Pasted Code"]
    C --> E["Agent 1: Analyzer Agent (Gemini)"]
    D --> E

    E --> F["Step 2 UI: Match Score + Clickable Missing Skills & Keywords"]
    F --> G["Human-in-the-Loop: User Clicks Skills They Actually Know"]
    G --> H["Agent 2: Builder Agent (Gemini)"]

    H --> I["Tailored LaTeX Code (.tex)"]
    H --> J["Structured Resume JSON"]

    I --> K{"pdflatex Installed?"}
    K -- Yes --> L["Compile LaTeX to PDF"]
    K -- No --> M["ReportLab Fallback PDF Renderer"]
    J --> M

    I --> N["Agent 3: Evaluator Agent (Gemini)"]
    N --> O["ATS Score + Keyword Coverage + Truthfulness Audit"]

    L --> P["Step 3 UI: Editable LaTeX + Live PDF Preview + Evaluator Scorecard"]
    M --> P
    O --> P
```

---

## Request Sequence Diagram

```mermaid
sequenceDiagram
    actor User
    participant UI as Web UI (HTML/JS)
    participant API as FastAPI Backend
    participant A1 as Analyzer Agent
    participant A2 as Builder Agent
    participant A3 as Evaluator Agent
    participant PDF as PDF Service

    User->>UI: Upload PDF or paste LaTeX + JD
    UI->>API: POST /api/analyze
    API->>A1: analyze_resume_and_jd()
    A1-->>API: AnalysisResult (missing skills & keywords)
    API-->>UI: Render clickable skill chips

    User->>UI: Click known missing skills & click Build
    UI->>API: POST /api/build
    API->>A2: build_tailored_resume(selected_skills)
    A2-->>API: TailoredResumeResult (LaTeX + StructuredResume)
    API->>A3: evaluate_resume(original, tailored, approved_skills)
    A3-->>API: EvaluationResult (scores + truthfulness audit)
    API->>PDF: generate_pdf(latex_code, structured_resume)
    PDF-->>API: PDF bytes (pdflatex or ReportLab)
    API-->>UI: LaTeX editor + PDF preview + Evaluation scorecard
```

---

## Project Structure

```text
resume-optimizer/
├── main.py                 # FastAPI app, static file serving, and API routes
├── requirements.txt        # Python dependencies
├── .env.example            # Environment variable template (GEMINI_API_KEY, GEMINI_MODEL)
├── app/
│   ├── __init__.py
│   ├── config.py           # Environment loading & model configuration
│   ├── models.py           # Pydantic schemas for all 3 agents & API payloads
│   ├── agents.py           # Analyzer, Builder, and Evaluator Gemini agents
│   └── pdf_service.py      # pypdf extraction, pdflatex compiler, ReportLab fallback
├── static/
│   ├── index.html          # 3-step wizard UI
│   ├── style.css           # Responsive dark-theme styling
│   └── app.js              # Interactive state, chip selection, PDF preview & downloads
└── tests/
    └── test_app.py         # Endpoint & PDF round-trip tests
```

---

## API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/` | Serves the 3-step Web UI (`static/index.html`) |
| `GET` | `/api/health` | Checks server status, `.env` API key presence, and `pdflatex` availability |
| `POST` | `/api/analyze` | Extracts PDF/LaTeX text and runs **Agent 1 (Analyzer)** |
| `POST` | `/api/build` | Runs **Agent 2 (Builder)**, **Agent 3 (Evaluator)**, and generates the PDF |
| `POST` | `/api/compile-latex` | Re-compiles user-edited LaTeX into a fresh PDF |

---

## Setup & Running Locally

1. **Create and activate a virtual environment:**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```

2. **Configure your Gemini API key** (or enter it directly in the Web UI):
   ```powershell
   copy .env.example .env
   # Edit .env and set GEMINI_API_KEY=your_key_here
   ```

3. **Start the server:**
   ```powershell
   uvicorn main:app --reload
   ```
   Open `http://127.0.0.1:8000` in your browser.

4. **Run tests:**
   ```powershell
   python -m pytest -v
   ```
