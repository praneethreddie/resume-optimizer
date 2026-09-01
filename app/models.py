"""Pydantic data models for the Resume Tailoring Agent pipeline."""

from typing import Literal
from pydantic import BaseModel, Field


class MissingSkillItem(BaseModel):
    skill: str = Field(description="Name of the missing technical or domain skill.")
    category: str = Field(description="Category such as Language, Framework, Cloud, Tool, or Soft Skill.")
    importance: Literal["high", "medium", "low"] = Field(description="Priority based on the job description.")
    reason: str = Field(description="Brief explanation of where/why the job description asks for it.")


class KeywordSuggestion(BaseModel):
    keyword: str = Field(description="ATS keyword or phrase from the job description.")
    context: str = Field(description="How it can be naturally reflected in the resume.")


class AnalysisResult(BaseModel):
    current_match_score: int = Field(ge=0, le=100, description="Estimated ATS/role match score before tailoring.")
    matched_skills: list[str] = Field(default_factory=list, description="Skills already present in the resume.")
    missing_skills: list[MissingSkillItem] = Field(default_factory=list, description="Skills in JD missing from resume.")
    missing_keywords: list[KeywordSuggestion] = Field(default_factory=list, description="Important JD phrases/keywords missing.")
    improvement_notes: list[str] = Field(default_factory=list, description="High-level observations on resume alignment.")


class SkillGroup(BaseModel):
    category: str
    items: list[str] = Field(default_factory=list)


class ResumeSectionItem(BaseModel):
    title: str = Field(description="Role/Degree/Project title.")
    subtitle: str = Field(default="", description="Company, institution, or tech stack.")
    date_range: str = Field(default="", description="Dates, e.g. Jan 2023 - Present.")
    location: str = Field(default="", description="City/Remote if present.")
    bullets: list[str] = Field(default_factory=list, description="Impactful resume bullet points.")


class StructuredResume(BaseModel):
    full_name: str
    contact_line: str = Field(description="Email, phone, LinkedIn, GitHub, location separated by |.")
    summary: str = Field(default="", description="Concise tailored professional summary.")
    skills: list[SkillGroup] = Field(default_factory=list)
    experience: list[ResumeSectionItem] = Field(default_factory=list)
    projects: list[ResumeSectionItem] = Field(default_factory=list)
    education: list[ResumeSectionItem] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)


class TailoredResumeResult(BaseModel):
    latex_code: str = Field(description="Complete, compilable, clean LaTeX resume document.")
    structured_resume: StructuredResume
    changes_made: list[str] = Field(default_factory=list, description="Summary of tailoring edits applied.")


class EvaluationResult(BaseModel):
    overall_score: int = Field(ge=0, le=100, description="Overall match score after tailoring (0-100).")
    keyword_coverage_score: int = Field(ge=0, le=100, description="How well JD keywords are covered (0-100).")
    impact_score: int = Field(ge=0, le=100, description="Clarity, quantification, and action-verb strength (0-100).")
    truthfulness_passed: bool = Field(description="True only if no unapproved/fabricated skills or roles were added.")
    truthfulness_notes: str = Field(description="Explanation of truthfulness verification.")
    strengths: list[str] = Field(default_factory=list)
    remaining_gaps: list[str] = Field(default_factory=list)
    verdict: str = Field(description="Concise final hiring/ATS verdict.")


class BuildRequest(BaseModel):
    resume_text: str
    input_format: Literal["pdf", "latex"]
    job_description: str
    selected_skills: list[str] = Field(default_factory=list)
    selected_keywords: list[str] = Field(default_factory=list)
    custom_notes: str = ""
    api_key: str = ""


class BuildResponse(BaseModel):
    tailored: TailoredResumeResult
    evaluation: EvaluationResult
    pdf_base64: str
    pdf_engine: str
