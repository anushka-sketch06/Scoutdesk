# ScoutDesk — Company Intelligence Agent

ScoutDesk is a Flask MVP for researching one company per request. It uses Gemini to create a bounded research plan and analyze retrieved evidence, and Crustdata to identify and enrich the company. The homepage submits to the Flask backend and displays an evidence-linked report.

The application does not run autonomous tool loops. A request uses at most two Gemini calls (plan and analysis), one Crustdata identification, one enrichment, and one optional company search when the plan asks for market context. People research and database-backed history are not included in this MVP.

## Requirements and setup (Windows PowerShell)

- Python 3.10 or newer
- pip
- Gemini and Crustdata API keys for live research

From the existing project root:

```powershell
Set-Location "C:\Users\Lenovo\Documents\Codex\2026-11-30\we-are-building-a-hackathon-project"
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

If `.env` already exists, the copy command leaves it untouched. Ensure the root `.env` has `GEMINI_API_KEY` and `CRUSTDATA_API_KEY`. Do not paste real keys into code or commit `.env`; `.gitignore` excludes it. `.env.example` contains placeholder values only. The Gemini and Crustdata clients load settings from the project root using `python-dotenv`.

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
5. ScoutDesk extracts a bounded set of values from only the requested Crustdata sections and sends those evidence records to Gemini for analysis.
6. The report includes direct field values as important facts. AI-generated overview and analysis items must cite evidence IDs returned with the report. Opportunities and recommendations are labeled as hypotheses or analysis that require validation. Missing requested sections and limitations are shown separately.

Crustdata values are cited by provider and field path. When the returned record includes a URL (for example, a news article URL), it is included as a source link. The client does not invent citations for fields that have no source URL.

## Run tests (mocked; no API calls or credits)

```powershell
python -m pytest -q
```

The tests mock Gemini output and Crustdata HTTP responses. They cover input validation, successful workflow, ambiguous matches, enrichment and key failures, rate limits, evidence structure, and the Flask route. They do not use real API keys or contact either provider.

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
