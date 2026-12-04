const form = document.getElementById("research-form");
const companyInput = document.getElementById("company-input");
const objectiveInput = document.getElementById("objective-input");
const researchButton = document.getElementById("research-button");
const loading = document.getElementById("loading");
const loadingMessage = document.getElementById("loading-message");
const errorBox = document.getElementById("error-box");
const candidateList = document.getElementById("candidate-list");
const results = document.getElementById("results");
let latestResult = null;

function clearMessages() {
  errorBox.hidden = true;
  errorBox.textContent = "";
  candidateList.hidden = true;
  candidateList.replaceChildren();
}

function setLoading(isLoading) {
  researchButton.disabled = isLoading;
  companyInput.disabled = isLoading;
  objectiveInput.disabled = isLoading;
  loading.hidden = !isLoading;
  if (isLoading) {
    loadingMessage.textContent = "ScoutDesk is researching and preparing your report…";
  }
}

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

function showError(message) {
  errorBox.textContent = message || "ScoutDesk could not complete this request. Please try again.";
  errorBox.hidden = false;
}

function renderCandidates(candidates) {
  if (!Array.isArray(candidates) || candidates.length === 0) return;
  const title = element("p", "empty-note", "Possible matches — choose a specific domain to research:");
  candidateList.append(title);
  candidates.forEach((candidate) => {
    const card = element("div", "candidate-card");
    const detail = element("div");
    detail.append(element("div", "candidate-name", candidate.name || "Unnamed company"));
    detail.append(element("div", "candidate-domain", candidate.primary_domain || "No domain returned"));
    card.append(detail);
    if (candidate.primary_domain) {
      const choose = element("button", "", "Research this domain");
      choose.type = "button";
      choose.addEventListener("click", () => {
        companyInput.value = candidate.primary_domain;
        form.requestSubmit();
      });
      card.append(choose);
    }
    candidateList.append(card);
  });
  candidateList.hidden = false;
}

function addReferences(container, ids) {
  if (!Array.isArray(ids) || ids.length === 0) return;
  const row = element("div", "reference-list");
  ids.forEach((id) => {
    const button = element("button", "reference-link", id);
    button.type = "button";
    button.addEventListener("click", () => {
      const target = document.getElementById(`evidence-${id}`);
      if (!target) return;
      target.scrollIntoView({ behavior: "smooth", block: "center" });
      target.classList.add("highlight");
      window.setTimeout(() => target.classList.remove("highlight"), 1700);
    });
    row.append(button);
  });
  container.append(row);
}

function renderAnalysisList(targetId, items, badgeText = "") {
  const target = document.getElementById(targetId);
  target.replaceChildren();
  if (!Array.isArray(items) || items.length === 0) {
    target.append(element("p", "empty-note", "No evidence-supported analysis was returned for this section."));
    return;
  }
  const list = element("div", "analysis-list");
  items.forEach((item) => {
    const card = element("div", "analysis-item");
    if (badgeText) card.append(element("span", "hypothesis-badge", badgeText));
    const heading = item.hypothesis || item.risk || item.recommendation || item.statement || item.analysis;
    if (heading) card.append(element("strong", "", heading));
    if (item.rationale) card.append(element("p", "", item.rationale));
    if (item.validation_needed) {
      const steps = Array.isArray(item.validation_needed) ? item.validation_needed : [];
      if (steps.length) {
        const p = element("p", "");
        p.append(element("b", "", "Validate: "));
        p.append(document.createTextNode(steps.join("; ")));
        card.append(p);
      }
    }
    addReferences(card, item.evidence_ids);
    list.append(card);
  });
  target.append(list);
}

function renderOverview(report) {
  const target = document.getElementById("overview-content");
  target.replaceChildren();
  const overview = report.overview;
  if (!overview || !overview.summary) {
    target.append(element("p", "empty-note", "No overview could be grounded in the available evidence."));
    return;
  }
  target.append(element("p", "analysis-summary", overview.summary));
  addReferences(target, overview.evidence_ids);
}

function renderFacts(facts) {
  const target = document.getElementById("facts-content");
  target.replaceChildren();
  if (!Array.isArray(facts) || facts.length === 0) {
    target.append(element("p", "empty-note", "No company facts were returned."));
    return;
  }
  const list = element("ul", "fact-list");
  facts.forEach((fact) => {
    const row = element("li", "fact-row");
    row.append(element("span", "fact-path", `${fact.field_path} · ${fact.evidence_id}`));
    row.append(element("span", "fact-value", fact.value));
    list.append(row);
  });
  target.append(list);
}

function renderWebResearch(sources) {
  const target = document.getElementById("web-research-content");
  target.replaceChildren();
  if (!Array.isArray(sources) || sources.length === 0) {
    target.append(element("p", "empty-note", "No web sources were available. Review limitations for details."));
    return;
  }
  sources.forEach((source) => {
    const card = element("article", "web-source-card");
    card.id = `evidence-${source.evidence_id}`;
    const title = element("a", "web-source-title", source.title || source.url);
    if (/^https?:\/\//i.test(source.url || "")) {
      title.href = source.url;
      title.target = "_blank";
      title.rel = "noopener noreferrer";
      const url = element("a", "web-source-url", source.url);
      url.href = source.url;
      url.target = "_blank";
      url.rel = "noopener noreferrer";
      card.append(title, url);
    } else {
      card.append(title);
    }
    card.append(element("span", "web-source-id", source.evidence_id));
    card.append(element("p", "web-source-summary", source.evidence_summary || "No source summary was returned."));
    card.append(element("span", "web-source-attribution", source.source_attribution || "Olostep web extraction"));
    if (!source.summary_evidence_ids?.includes(source.evidence_id)) {
      card.append(element("span", "web-summary-note", "Summary reference unavailable; verify details at source."));
    }
    target.append(card);
  });
}

function renderEvidence(evidence) {
  const target = document.getElementById("evidence-content");
  target.replaceChildren();
  if (!Array.isArray(evidence) || evidence.length === 0) {
    target.append(element("p", "empty-note", "No evidence records are available."));
    return;
  }
  evidence.forEach((item) => {
    const card = element("article", "evidence-item");
    card.id = `evidence-${item.id}`;
    const heading = element("div");
    heading.append(element("span", "evidence-id", item.id));
    heading.append(element("span", "evidence-source", `${item.source} · ${item.field_path}`));
    card.append(heading);
    card.append(element("div", "evidence-value", item.value));
    if (item.source_url && /^https?:\/\//i.test(item.source_url)) {
      const link = element("a", "", "Open source URL");
      link.href = item.source_url;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      card.append(link);
    }
    target.append(card);
  });
}

function renderLimitations(report) {
  const target = document.getElementById("limitations-content");
  target.replaceChildren();
  const groups = element("div", "limitation-group");
  const missing = element("div");
  missing.append(element("h4", "", "Unavailable fields"));
  if (Array.isArray(report.missing_information) && report.missing_information.length) {
    const list = element("ul", "plain-list");
    report.missing_information.forEach((item) => list.append(element("li", "", item)));
    missing.append(list);
  } else {
    missing.append(element("p", "empty-note", "No requested profile sections were reported as empty."));
  }
  const limitations = element("div");
  limitations.append(element("h4", "", "Limitations"));
  if (Array.isArray(report.limitations) && report.limitations.length) {
    const list = element("ul", "plain-list");
    report.limitations.forEach((item) => list.append(element("li", "", item)));
    limitations.append(list);
  } else {
    limitations.append(element("p", "empty-note", "No additional limitations were reported."));
  }
  groups.append(missing, limitations);
  target.append(groups);
}

function renderResult(result) {
  latestResult = result;
  const report = result.report;
  document.getElementById("result-company").textContent = result.company.name || "Company research";
  const domain = result.company.primary_domain || "Domain not provided by Crustdata";
  const timestamp = new Date(result.created_at).toLocaleString();
  document.getElementById("result-meta").textContent = `${domain} · Researched ${timestamp}`;
  document.getElementById("interpretation-note").textContent = report.interpretation_note || "AI-generated interpretations require validation.";
  renderOverview(report);
  renderFacts(report.important_facts);
  renderWebResearch(report.web_research);
  renderAnalysisList("products-content", report.products_and_services);
  renderAnalysisList("positioning-content", report.industry_and_market_positioning);
  renderAnalysisList("strengths-content", report.strengths);
  renderAnalysisList("opportunities-content", report.opportunities, "Hypothesis · validate");
  renderAnalysisList("risks-content", report.risks, "AI assessment · validate");
  renderAnalysisList("recommendations-content", report.recommendations, "Recommendation · validate");
  renderEvidence(report.evidence);
  renderLimitations(report);
  results.hidden = false;
  results.scrollIntoView({ behavior: "smooth", block: "start" });
}

function reportAsMarkdown(result) {
  const { company, report, research_objective: objective, created_at: createdAt } = result;
  const lines = [
    `# ScoutDesk research: ${company.name || "Company"}`,
    ``,
    `- Domain: ${company.primary_domain || "Not available"}`,
    `- Objective: ${objective}`,
    `- Researched: ${new Date(createdAt).toLocaleString()}`,
    ``,
    `## Company overview`,
    report.overview?.summary || "No evidence-supported overview returned.",
    ``,
    `## Important facts`,
    ...report.important_facts.map((fact) => `- **${fact.field_path}**: ${fact.value} [${fact.evidence_id}]`),
    ``,
    `## Web research`,
    ...(report.web_research || []).flatMap((source) => [
      `- **${source.title}** — ${source.url}`,
      `  - ${source.evidence_summary}`,
      `  - Attribution: ${source.source_attribution} [${source.evidence_id}]`,
    ]),
  ];
  const sections = [
    ["Products and services", report.products_and_services, "statement"],
    ["Industry and market positioning", report.industry_and_market_positioning, "statement"],
    ["Strengths", report.strengths, "analysis"],
    ["Opportunities (hypotheses)", report.opportunities, "hypothesis"],
    ["Risks", report.risks, "risk"],
    ["Recommendations", report.recommendations, "recommendation"],
  ];
  sections.forEach(([title, items, field]) => {
    lines.push("", `## ${title}`);
    if (!items.length) lines.push("No evidence-supported analysis returned.");
    items.forEach((item) => {
      lines.push(`- ${item[field]}${item.rationale ? ` — ${item.rationale}` : ""} [${item.evidence_ids.join(", ")}]`);
      if (item.validation_needed?.length) lines.push(`  - Validate: ${item.validation_needed.join("; ")}`);
    });
  });
  lines.push("", "## Evidence");
  report.evidence.forEach((item) => {
    lines.push(`- **${item.id} · ${item.field_path}** (${item.source}): ${item.value}${item.source_url ? ` — ${item.source_url}` : ""}`);
  });
  lines.push("", "## Missing information and limitations");
  lines.push(`- Missing fields: ${report.missing_information.join(", ") || "None reported"}`);
  report.limitations.forEach((item) => lines.push(`- ${item}`));
  lines.push("", `> ${report.interpretation_note}`);
  return lines.join("\n");
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  clearMessages();
  results.hidden = true;
  latestResult = null;
  setLoading(true);
  try {
    const response = await fetch("/api/research", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        company: companyInput.value,
        research_objective: objectiveInput.value,
      }),
    });
    const payload = await response.json();
    if (!response.ok) {
      const error = payload.error || {};
      showError(error.message || "Research failed. Please check your input and try again.");
      if (error.company_candidates) renderCandidates(error.company_candidates);
      return;
    }
    renderResult(payload);
  } catch (_error) {
    showError("ScoutDesk could not reach its server. Check that Flask is running and try again.");
  } finally {
    setLoading(false);
  }
});

document.getElementById("new-research").addEventListener("click", () => {
  results.hidden = true;
  clearMessages();
  companyInput.focus();
  window.scrollTo({ top: 0, behavior: "smooth" });
});

document.getElementById("download-report").addEventListener("click", () => {
  if (!latestResult) return;
  const blob = new Blob([reportAsMarkdown(latestResult)], { type: "text/markdown;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `scoutdesk-${latestResult.company.primary_domain || "report"}.md`;
  link.click();
  URL.revokeObjectURL(url);
});

document.getElementById("copy-report").addEventListener("click", async () => {
  if (!latestResult) return;
  try {
    await navigator.clipboard.writeText(reportAsMarkdown(latestResult));
    document.getElementById("copy-report").textContent = "Copied";
    window.setTimeout(() => { document.getElementById("copy-report").textContent = "Copy report"; }, 1400);
  } catch (_error) {
    showError("Clipboard access is unavailable in this browser. Use Download .md instead.");
  }
});
