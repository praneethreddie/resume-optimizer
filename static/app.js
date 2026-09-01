const state = {
  inputFormat: "pdf",
  resumeText: "",
  jobDescription: "",
  analysis: null,
  selectedSkills: new Set(),
  selectedKeywords: new Set(),
  structuredResume: null,
  pdfBase64: "",
};

const el = (id) => document.getElementById(id);

function showError(msg) {
  const banner = el("errorBanner");
  banner.textContent = msg;
  banner.classList.remove("hidden");
}

function clearError() {
  el("errorBanner").classList.add("hidden");
}

function setLoading(active, text = "Working...") {
  el("loadingText").textContent = text;
  el("loadingOverlay").classList.toggle("hidden", !active);
}

function goToStep(step) {
  [1, 2, 3].forEach((n) => {
    el(`panel${n}`).classList.toggle("hidden", n !== step);
    const badge = el(`stepBadge${n}`);
    badge.classList.toggle("active", n === step);
    badge.classList.toggle("done", n < step);
  });
}

async function checkHealth() {
  try {
    const res = await fetch("/api/health");
    const data = await res.json();
    const badge = el("envStatus");
    if (data.has_env_api_key) {
      badge.textContent = "API Key Ready (.env)";
      badge.className = "badge badge-ok";
    } else {
      badge.textContent = "Enter API Key";
      badge.className = "badge badge-muted";
    }
  } catch {
    el("envStatus").textContent = "Server Offline";
  }
}

// Format tabs
el("tabPdf").addEventListener("click", () => {
  state.inputFormat = "pdf";
  el("tabPdf").classList.add("active");
  el("tabLatex").classList.remove("active");
  el("pdfInputGroup").classList.remove("hidden");
  el("latexInputGroup").classList.add("hidden");
});

el("tabLatex").addEventListener("click", () => {
  state.inputFormat = "latex";
  el("tabLatex").classList.add("active");
  el("tabPdf").classList.remove("active");
  el("latexInputGroup").classList.remove("hidden");
  el("pdfInputGroup").classList.add("hidden");
});

el("pdfFileInput").addEventListener("change", (e) => {
  const file = e.target.files[0];
  el("pdfFileName").textContent = file ? `Selected: ${file.name}` : "Click or drop your resume PDF here";
});

el("texFileInput").addEventListener("change", async (e) => {
  const file = e.target.files[0];
  if (file) {
    el("latexInput").value = await file.text();
  }
});

// Step 1: Analyze
el("analyzeBtn").addEventListener("click", async () => {
  clearError();
  const jd = el("jdInput").value.trim();
  if (!jd) return showError("Please paste the target job description.");

  const formData = new FormData();
  formData.append("job_description", jd);
  formData.append("input_format", state.inputFormat);
  formData.append("api_key", el("apiKeyInput").value.trim());

  if (state.inputFormat === "pdf") {
    const file = el("pdfFileInput").files[0];
    if (!file) return showError("Please upload your resume PDF.");
    formData.append("resume_file", file);
  } else {
    const latex = el("latexInput").value.trim();
    if (!latex) return showError("Please paste your LaTeX resume code.");
    formData.append("latex_code", latex);
  }

  setLoading(true, "Analyzer Agent is scanning your resume & job description...");
  try {
    const res = await fetch("/api/analyze", { method: "POST", body: formData });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Analysis failed.");

    state.resumeText = data.resume_text;
    state.jobDescription = jd;
    state.analysis = data.analysis;
    state.selectedSkills.clear();
    state.selectedKeywords.clear();

    renderAnalysis(data.analysis);
    goToStep(2);
  } catch (err) {
    showError(err.message);
  } finally {
    setLoading(false);
  }
});

function renderAnalysis(analysis) {
  el("currentMatchScore").textContent = `${analysis.current_match_score}%`;

  const missingSkillsEl = el("missingSkillsList");
  missingSkillsEl.innerHTML = "";
  if (!analysis.missing_skills.length) {
    missingSkillsEl.innerHTML = `<span class="muted">No major missing skills detected!</span>`;
  } else {
    analysis.missing_skills.forEach((item) => {
      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = "chip selectable";
      chip.title = `${item.category} (${item.importance}) — ${item.reason}`;
      chip.textContent = `+ ${item.skill}`;
      chip.addEventListener("click", () => {
        if (state.selectedSkills.has(item.skill)) {
          state.selectedSkills.delete(item.skill);
          chip.classList.remove("selected");
          chip.textContent = `+ ${item.skill}`;
        } else {
          state.selectedSkills.add(item.skill);
          chip.classList.add("selected");
          chip.textContent = `✓ ${item.skill}`;
        }
      });
      missingSkillsEl.appendChild(chip);
    });
  }

  const missingKwEl = el("missingKeywordsList");
  missingKwEl.innerHTML = "";
  if (!analysis.missing_keywords.length) {
    missingKwEl.innerHTML = `<span class="muted">Good keyword coverage already.</span>`;
  } else {
    analysis.missing_keywords.forEach((kw) => {
      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = "chip selectable";
      chip.title = kw.context;
      chip.textContent = `+ ${kw.keyword}`;
      chip.addEventListener("click", () => {
        if (state.selectedKeywords.has(kw.keyword)) {
          state.selectedKeywords.delete(kw.keyword);
          chip.classList.remove("selected");
          chip.textContent = `+ ${kw.keyword}`;
        } else {
          state.selectedKeywords.add(kw.keyword);
          chip.classList.add("selected");
          chip.textContent = `✓ ${kw.keyword}`;
        }
      });
      missingKwEl.appendChild(chip);
    });
  }

  const matchedEl = el("matchedSkillsList");
  matchedEl.innerHTML = "";
  analysis.matched_skills.forEach((skill) => {
    const span = document.createElement("span");
    span.className = "chip matched";
    span.textContent = skill;
    matchedEl.appendChild(span);
  });

  const notesEl = el("improvementNotesList");
  notesEl.innerHTML = "";
  analysis.improvement_notes.forEach((note) => {
    const li = document.createElement("li");
    li.textContent = note;
    notesEl.appendChild(li);
  });
}

// Step 2 -> Step 3: Build & Evaluate
el("buildBtn").addEventListener("click", async () => {
  clearError();
  setLoading(true, "Builder Agent is tailoring LaTeX + PDF, then Evaluator Agent will audit it...");
  try {
    const res = await fetch("/api/build", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        resume_text: state.resumeText,
        input_format: state.inputFormat,
        job_description: state.jobDescription,
        selected_skills: Array.from(state.selectedSkills),
        selected_keywords: Array.from(state.selectedKeywords),
        custom_notes: el("customNotesInput").value.trim(),
        api_key: el("apiKeyInput").value.trim(),
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Build failed.");

    state.structuredResume = data.tailored.structured_resume;
    el("outputLatex").value = data.tailored.latex_code;
    setPdfPreview(data.pdf_base64, data.pdf_engine);
    renderEvaluation(data.evaluation);
    goToStep(3);
  } catch (err) {
    showError(err.message);
  } finally {
    setLoading(false);
  }
});

function setPdfPreview(base64Str, engine) {
  state.pdfBase64 = base64Str;
  el("pdfPreview").src = `data:application/pdf;base64,${base64Str}`;
  el("pdfEngineBadge").textContent = engine === "pdflatex" ? "Compiled via pdflatex" : "Rendered PDF";
}

function renderEvaluation(ev) {
  el("evalOverall").textContent = `${ev.overall_score}%`;
  el("evalKeywords").textContent = `${ev.keyword_coverage_score}%`;
  el("evalImpact").textContent = `${ev.impact_score}%`;
  el("evalTruthful").textContent = ev.truthfulness_passed ? "PASS" : "CHECK";
  el("evalVerdict").textContent = ev.verdict;

  const noteEl = el("truthfulnessNotes");
  noteEl.textContent = `Truthfulness Audit: ${ev.truthfulness_notes}`;
  noteEl.classList.toggle("fail", !ev.truthfulness_passed);

  el("evalStrengths").innerHTML = ev.strengths.map((s) => `<li>${escapeHtml(s)}</li>`).join("");
  el("evalGaps").innerHTML = ev.remaining_gaps.map((g) => `<li>${escapeHtml(g)}</li>`).join("");
}

function escapeHtml(str) {
  return str.replace(/[&<>"']/g, (m) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[m]));
}

// Output actions
el("copyLatexBtn").addEventListener("click", async () => {
  await navigator.clipboard.writeText(el("outputLatex").value);
  el("copyLatexBtn").textContent = "Copied!";
  setTimeout(() => (el("copyLatexBtn").textContent = "Copy LaTeX"), 1500);
});

el("downloadTexBtn").addEventListener("click", () => {
  const blob = new Blob([el("outputLatex").value], { type: "application/x-tex" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "tailored_resume.tex";
  a.click();
  URL.revokeObjectURL(url);
});

el("downloadPdfBtn").addEventListener("click", () => {
  if (!state.pdfBase64) return;
  const a = document.createElement("a");
  a.href = `data:application/pdf;base64,${state.pdfBase64}`;
  a.download = "tailored_resume.pdf";
  a.click();
});

el("recompileBtn").addEventListener("click", async () => {
  clearError();
  setLoading(true, "Compiling edited LaTeX...");
  try {
    const res = await fetch("/api/compile-latex", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        latex_code: el("outputLatex").value,
        structured_resume: state.structuredResume,
      }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || "Compile failed.");
    setPdfPreview(data.pdf_base64, data.pdf_engine);
    if (data.note) showError(data.note);
  } catch (err) {
    showError(err.message);
  } finally {
    setLoading(false);
  }
});

el("backToStep1Btn").addEventListener("click", () => goToStep(1));
el("backToStep2Btn").addEventListener("click", () => goToStep(2));
el("startOverBtn").addEventListener("click", () => location.reload());

checkHealth();
