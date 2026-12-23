# Week 4 – Day 5: AI Resume Analyzer (FastAPI)

This project continues the Week 4 Day 4 resume-analysis work. It exposes the analyzer as an API.

## 1. Setup (Windows PowerShell)

```powershell
cd Week4_Day5_AI_Resume_Analyzer
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
notepad .env
```

Put your own API key in `OPENAI_API_KEY`. Do not share `.env`, screenshots showing the key, or logs containing secrets.

## 2. Start the API

```powershell
uvicorn app.main:app --reload
```

Open:
- Health: http://127.0.0.1:8000/health
- Interactive API docs: http://127.0.0.1:8000/docs

## 3. Test Task 1

In `/docs`, open `POST /analyze`. Choose exactly one input:
- `resume_file`: upload a `.pdf`, `.txt`, or `.docx`; or
- `resume_text`: paste resume text.

Also enter `job_description`, then execute. Example text request using PowerShell:

```powershell
$body = @{
  resume_text = "ARUN KUMAR. Python, Django, SQL, Git. 3 years experience."
  job_description = "Python developer with Python, Django, REST API, SQL and Git."
} | ConvertTo-Json
Invoke-RestMethod -Uri http://127.0.0.1:8000/analyze-text -Method Post -ContentType "application/json" -Body $body
```

Successful response includes `candidate_name`, `score`, `matched_skills`, `missing_skills`,
`reasoning`, `token_usage`, and `estimated_cost_usd`. Cost is an estimate based on the
configurable rates in `.env`; update rates if provider pricing changes.

## 4. Task 2 error handling

- Unsupported file type: 415
- Empty file / missing or conflicting input: 400
- File too large or estimated resume token limit exceeded: 413
- LLM rate limit / unavailable configuration: 503
- Invalid LLM response / other upstream failure: 502
- LLM timeout: 504
- Every response includes `X-Request-ID`; request IDs are included in application logs.
- LLM calls have a timeout and retry with exponential backoff.
- API keys are loaded from `.env`; the key is never included in API responses or logs.

## 5. Bonus: batch analysis

`POST /analyze-batch` accepts JSON:

```json
{
  "resumes": [
    "Candidate A: Python, SQL, Django",
    "Candidate B: Excel, Power BI, SQL"
  ],
  "job_description": "Python developer with Python and SQL"
}
```

The `BATCH_CONCURRENCY` setting limits simultaneous LLM calls.

## 6. Automated tests

```powershell
pytest -q
```

Tests mock the LLM so they do not require an API key or spend API credits.

## 7. Failure-case submission table

| Failure case | Status code | Message |
|---|---:|---|
| Unsupported file extension | 415 | Unsupported resume file type. Upload PDF, TXT, or DOCX. |
| Empty resume upload | 400 | Uploaded resume file is empty. |
| File exceeds configured size | 413 | Resume file exceeds the configured MB size limit. |
| Resume text exceeds token limit | 413 | Resume exceeds the configured token limit. |
| LLM rate limit | 503 | The AI service is busy. Please try again shortly. |
| LLM timeout | 504 | The AI analysis timed out. Please try again. |
| Invalid JSON / upstream LLM failure | 502 | The AI service could not complete the analysis. |

Note: The table documents expected API behavior. Run the manual checks in `/docs` to
capture actual evidence from your machine and configured provider.
