"""Three-agent Gemini pipeline: Analyzer, Builder, and Evaluator."""

from typing import TypeVar
from google import genai
from google.genai import types
from pydantic import BaseModel

from app.config import GEMINI_API_KEY, GEMINI_MODEL
from app.models import AnalysisResult, EvaluationResult, TailoredResumeResult

T = TypeVar("T", bound=BaseModel)


def get_gemini_client(api_key: str | None = None) -> genai.Client:
    """Create a Gemini client using the provided key or configured environment key."""
    resolved_key = (api_key or "").strip() or GEMINI_API_KEY
    if not resolved_key:
        raise ValueError(
            "Gemini API key is missing. Set GEMINI_API_KEY in .env or enter it in the UI."
        )
    return genai.Client(api_key=resolved_key)


def _call_structured_agent(
    client: genai.Client,
    system_instruction: str,
    user_prompt: str,
    schema_cls: type[T],
    temperature: float = 0.2,
) -> T:
    """Invoke Gemini with structured JSON output validated against a Pydantic schema."""
    response = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=user_prompt,
        config=types.GenerateContentConfig(
            system_instruction=system_instruction,
            response_mime_type="application/json",
            response_schema=schema_cls,
            temperature=temperature,
        ),
    )
    if not response.text:
        raise RuntimeError("Gemini returned an empty response.")
    return schema_cls.model_validate_json(response.text)


def analyze_resume_and_jd(
    resume_text: str,
    input_format: str,
    job_description: str,
    api_key: str | None = None,
    client: genai.Client | None = None,
) -> AnalysisResult:
    """Agent 1: Scan resume and JD to identify matched skills, missing skills, and ATS keywords."""
    active_client = client or get_gemini_client(api_key)

    system_instruction = (
        "You are an expert ATS & Technical Recruiter Analyzer Agent. "
        "Compare the candidate's resume against the target job description accurately. "
        "Do NOT assume the candidate has skills not listed in the resume. "
        "Identify concrete missing skills (so the user can select which ones they actually know) "
        "and missing ATS keywords/phrases. Be specific, concise, and practical."
    )

    user_prompt = (
        f"INPUT FORMAT: {input_format.upper()}\n\n"
        f"=== CANDIDATE RESUME ===\n{resume_text}\n\n"
        f"=== TARGET JOB DESCRIPTION ===\n{job_description}\n\n"
        "Analyze the gap between the resume and the job description."
    )

    return _call_structured_agent(
        active_client, system_instruction, user_prompt, AnalysisResult, temperature=0.1
    )


def build_tailored_resume(
    resume_text: str,
    input_format: str,
    job_description: str,
    selected_skills: list[str],
    selected_keywords: list[str],
    custom_notes: str = "",
    api_key: str | None = None,
    client: genai.Client | None = None,
) -> TailoredResumeResult:
    """Agent 2: Tailor the resume into both clean LaTeX code and structured JSON."""
    active_client = client or get_gemini_client(api_key)

    system_instruction = (
        "You are an expert Resume Builder Agent. Your job is to tailor a candidate's resume "
        "to a target job description while remaining 100% truthful.\n"
        "STRICT RULES:\n"
        "1. NEVER fabricate jobs, companies, degrees, dates, metrics, or unapproved skills.\n"
        "2. You MAY add ONLY the missing skills explicitly listed in APPROVED_ADDITIONAL_SKILLS "
        "(integrate them into the Skills section and, where truthful, into relevant bullets).\n"
        "3. Naturally weave in APPROVED_KEYWORDS where they accurately describe the candidate's work.\n"
        "4. Output BOTH:\n"
        "   - `latex_code`: A complete, clean, compilable LaTeX document "
        "(using standard packages like geometry, enumitem, titlesec, hyperref; ATS-friendly single-column layout). "
        "If the original input was LaTeX, preserve its style/structure where sensible.\n"
        "   - `structured_resume`: The exact same tailored content in structured fields for PDF rendering.\n"
        "5. Escape LaTeX special characters properly (&, %, $, #, _, {, }) inside text."
    )

    skills_str = ", ".join(selected_skills) if selected_skills else "None"
    keywords_str = ", ".join(selected_keywords) if selected_keywords else "None"
    notes_str = custom_notes.strip() or "None"

    user_prompt = (
        f"ORIGINAL FORMAT: {input_format.upper()}\n"
        f"APPROVED_ADDITIONAL_SKILLS (user confirmed they know these): {skills_str}\n"
        f"APPROVED_KEYWORDS: {keywords_str}\n"
        f"USER_NOTES: {notes_str}\n\n"
        f"=== ORIGINAL RESUME ===\n{resume_text}\n\n"
        f"=== TARGET JOB DESCRIPTION ===\n{job_description}\n\n"
        "Build the tailored resume now."
    )

    return _call_structured_agent(
        active_client, system_instruction, user_prompt, TailoredResumeResult, temperature=0.2
    )


def evaluate_resume(
    original_resume: str,
    tailored_latex: str,
    job_description: str,
    approved_skills: list[str],
    api_key: str | None = None,
    client: genai.Client | None = None,
) -> EvaluationResult:
    """Agent 3: Independent Critic Agent that evaluates the tailored resume against the JD and truthfulness."""
    active_client = client or get_gemini_client(api_key)

    system_instruction = (
        "You are an independent, strict Hiring Manager & ATS Evaluator Agent. "
        "Evaluate the tailored resume against the job description AND compare it against the original resume.\n"
        "Check:\n"
        "1. Overall match and keyword coverage against the JD.\n"
        "2. Impact, clarity, and action-oriented phrasing of bullets.\n"
        "3. TRUTHFULNESS: Verify that no new skills, roles, or claims were hallucinated beyond "
        "the original resume and the user's APPROVED_ADDITIONAL_SKILLS. "
        "Set `truthfulness_passed` to false if any unapproved skill or fabricated experience was added.\n"
        "Be objective and constructive."
    )

    skills_str = ", ".join(approved_skills) if approved_skills else "None"

    user_prompt = (
        f"APPROVED_ADDITIONAL_SKILLS: {skills_str}\n\n"
        f"=== ORIGINAL RESUME ===\n{original_resume}\n\n"
        f"=== TAILORED RESUME (LaTeX) ===\n{tailored_latex}\n\n"
        f"=== TARGET JOB DESCRIPTION ===\n{job_description}\n\n"
        "Provide your independent evaluation."
    )

    return _call_structured_agent(
        active_client, system_instruction, user_prompt, EvaluationResult, temperature=0.1
    )
