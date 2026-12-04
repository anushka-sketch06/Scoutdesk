# ScoutDesk — Company Intelligence Agent

ScoutDesk is a Flask MVP for researching one company per request. It uses Gemini to create a bounded research plan and analyze retrieved evidence, Crustdata to identify and enrich the company, and Olostep to search and extract public web pages. The homepage submits to the Flask backend and displays a multi-source, evidence-linked report.

The application does not run autonomous tool loops. A request uses at most two Gemini calls (plan and analysis), one Crustdata identification, one enrichment, one optional Crustdata company search when the plan asks for market context, one Olostep web search, and three Olostep page scrapes. People research and database-backed history are not included in this MVP.

## Requirements and setup (Windows PowerShell)

- Python 3.10 or newer
- pip
- Gemini, Crustdata, and Olostep API keys for full live research. Olostep is optional; without it, the report falls back to Crustdata and Gemini.

From the existing project root:

```powershell
Set-Location "C:\Users\Lenovo\Documents\Codex\2026-11-30\we-are-building-a-hackathon-project"
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

If `.env` already exists, the copy command leaves it untouched. Ensure the root `.env` has `GEMINI_API_KEY`, `CRUSTDATA_API_KEY`, and (optionally) `OLOSTEP_API_KEY`. Do not paste real keys into code or commit `.env`; `.gitignore` excludes it. `.env.example` contains placeholder values only. Provider clients load keys from the project root using `python-dotenv`.

If PowerShell blocks activation, use `.\.venv\Scripts\python.exe` instead of `python` in the commands below.

## Run the application

```powershell
python app.py
```

Open <http://127.0.0.1:5000>. The homepage accepts a company name or domain and an optional research objective. Health check:

```powershell
Invoke-RestMethod http://127.0.0.1:5000/health
```

The research backend is `POST /api/research`. It expects JSON with `company` and optional `research_objective`. For a manual request while Flask is running:

```powershell
$body = @{ company = "your-company-domain.com"; research_objective = "Assess growth signals and partnership opportunities" } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:5000/api/research -ContentType "application/json" -Body $body
```

Live research makes provider calls and may consume Gemini usage and Crustdata credits. The API response from the backend is also rendered in the browser; only use this local development app with trusted users.

## How research works

1. The server validates and classifies the entered company name/domain.
2. Gemini creates a small structured plan. The model cannot call arbitrary tools.
3. ScoutDesk calls Crustdata Identify. If it returns multiple company matches, the workflow stops and asks for a more specific domain instead of choosing one silently.
4. For one match, ScoutDesk enriches the returned Crustdata company ID. If the plan asks for market context, it makes at most one additional ranked company search; search matches are labeled as context and are not asserted to be competitors.
5. ScoutDesk makes one Olostep web search, then scrapes Markdown from at most three distinct public result domains. Search or scrape errors are recorded as limitations and do not stop the Crustdata-based report.
6. ScoutDesk extracts a bounded set of values from only the requested Crustdata sections and sends them alongside bounded Olostep page excerpts to Gemini. The prompt labels structured Crustdata data separately from scraped web text and treats web text as untrusted source material.
7. The report includes direct Crustdata field values as important facts, plus a separate Web Research section with source title, URL, Gemini summary, Olostep attribution, and evidence ID. Analysis may reference either evidence set. Opportunities remain hypotheses and missing information and limitations are reported explicitly.

Crustdata values are cited by provider and field path. Web Research links to the public URLs returned by Olostep Search and uses Markdown content from Olostep Scrapes. Gemini-generated summaries and analysis are interpretations; valid evidence IDs do not prove semantic entailment. Verify claims in the original source pages.

## Run tests (mocked; no API calls or credits)

```powershell
python -m pytest -q
```

The tests mock Gemini output and Crustdata and Olostep HTTP responses. They cover input validation, successful workflows, ambiguous matches, provider errors, missing keys, timeouts, fallback behavior, evidence structure, and the Flask route. They do not use real API keys, contact providers, or consume credits.

## Optional live connectivity scripts

These scripts are separate from the test suite and make real API requests only when explicitly run:

```powershell
python -m scripts.verify_gemini
python -m scripts.verify_crustdata --domain "your-company-domain.com"
```

The Crustdata script identifies the company and enriches only when exactly one match is found. Both scripts print returned output or safe error messages, never API keys. Live requests may consume provider usage or credits.

## Current MVP scope and limitations

- One company per request; no people search, autonomous agent loop, or SQLite report history.
- The report is synchronous and the browser shows a loading indicator while waiting.
- Gemini analysis is constrained to supplied evidence and checked for valid evidence IDs, but semantic entailment cannot be fully proven by code. Treat analysis as interpretation and validate business hypotheses.
- Search results provide ranked market context, not proof of competitive relationships.
- Missing data is reported; the system does not substitute mock or fabricated company facts.
