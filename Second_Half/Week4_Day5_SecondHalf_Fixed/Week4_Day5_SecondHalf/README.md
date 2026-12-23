# Week 4 Day 5 – AI Resume Analyzer

FastAPI service that compares resume evidence with a job description and returns
structured candidate information, matched/missing skills, a score, reasoning,
token usage and an estimated API cost.

> **Fairness and responsible use:** This is a decision-support prototype, not an
> automated hiring decision-maker. Do not use the score as the sole basis for
> screening. Human review is required. The prompt instructs the model to ignore
> protected personal characteristics, but prompts cannot guarantee bias-free
> results. Validate outcomes across groups before any real deployment, minimize
> personal data, obtain appropriate consent, and provide a way to challenge errors.

## Architecture

1. Client uploads PDF/TXT/DOCX or submits plain resume text.
2. FastAPI validates file type, size and approximate token length.
3. Text is sent to the configured LLM with an evidence-only structured-output prompt.
4. The response is validated as JSON and returned with score, skills, reasoning,
   token usage and estimated cost.
5. `/analyze-batch` supports up to 20 text resumes with bounded concurrency.

## Project structure

```text
app/main.py                    FastAPI endpoints and LLM integration
tests/test_api.py              API and mocked-LLM tests
sample_resumes/                Eight sample resumes
evaluation/golden_set.json     Human-reviewed expected skill labels
evaluation/evaluate.py         Precision, recall, F1 and exact-resume accuracy
evaluation/score_runs.py       Mean absolute score difference between runs
.env.example                   Environment variable template
```

## Setup (Windows PowerShell)

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
notepad .env
```

Add your own `OPENAI_API_KEY` to `.env`. Never commit `.env` or share screenshots
containing the key. If PowerShell blocks activation, run
`Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` and activate again.

## Run the API

```powershell
uvicorn app.main:app --reload
```

- Health: http://127.0.0.1:8000/health
- Swagger UI: http://127.0.0.1:8000/docs

## Example request

```powershell
$body = @{
  resume_text = "ARUN KUMAR. Python, Django, SQL, HTML, CSS and Git. Built REST APIs."
  job_description = "Python developer with Django, SQL, REST APIs and Docker."
} | ConvertTo-Json

Invoke-RestMethod -Uri http://127.0.0.1:8000/analyze-text `
  -Method Post -ContentType "application/json" -Body $body
```

For a file upload, use Swagger UI `/docs`, select `POST /analyze`, upload one
`.pdf`, `.txt` or `.docx` file, and enter the job description. Provide exactly one
of `resume_file` or `resume_text`.

## Task 1 – tests and coverage

The tests use FastAPI `TestClient` and replace the external LLM client with a
local asynchronous fake. They cover successful extraction, invalid JSON followed
by a successful retry, empty upload, unsupported file type, input validation,
token limits and request IDs. No API key or paid LLM call is required.

```powershell
pytest -q
pytest --cov=app --cov-report=term-missing
```

## Skill extraction evaluation

`evaluation/golden_set.json` contains eight manually labelled sample resumes.
The expected skills are the reference labels; review them before treating them
as ground truth for a real evaluation.

1. Run the analyzer against all eight resumes and save each response's
   `matched_skills` as `predicted_skills` in a JSON file shaped like
   `evaluation/predictions_template.json`.
2. Run:

```powershell
python evaluation/evaluate.py evaluation/predictions_run1.json
```

The script reports micro-averaged skill precision, recall, F1 and exact-resume
accuracy. Precision = TP/(TP+FP); recall = TP/(TP+FN). Empty prediction sets
produce zero precision rather than a division error.

### Prompt improvement experiment

The prompt in `app/main.py` was strengthened to require explicit resume evidence,
avoid inferring skills from titles or personality traits, normalize only clear
skill equivalents, and list each skill once. To demonstrate improvement fairly:

1. Save predictions from the original prompt as `predictions_baseline.json`.
2. Save predictions from the updated prompt as `predictions_improved.json`.
3. Run the evaluation script on both files and compare precision/recall/F1.
4. Keep the same resumes, job descriptions and model settings for both runs.
5. Report actual measured values; do not copy the example values in the assignment.

### Score stability across two runs

Save model scores for the same resume IDs in two JSON files, for example
`[{"resume_id":"resume_01","score":82}]`, then run:

```powershell
python evaluation/score_runs.py evaluation/scores_run1.json evaluation/scores_run2.json
```

This reports the mean absolute score difference in points for matching resume IDs.

## Limitations

- LLM output can be incorrect, incomplete or inconsistent; JSON validation only
  checks structure and basic types, not factual correctness.
- Scores are estimates, not calibrated probabilities or proof of job performance.
- PDF text extraction may fail for scanned/image-only PDFs; OCR is not included.
- Token count is an approximate character-based estimate.
- Cost is estimated from configurable rates and may differ from actual billing.
- The golden set is small and illustrative; broader, representative human-labelled
  evaluation is needed before deployment.

## Five-minute demo plan

- **0:00–0:40** Explain the purpose and show the API architecture.
- **0:40–1:40** Open `/docs`, upload a sample resume and enter a job description.
- **1:40–2:40** Show candidate name, score, matched/missing skills and evidence reasoning.
- **2:40–3:30** Explain that the score is an estimate and show token/cost fields.
- **3:30–4:20** Demonstrate a failure case, such as an unsupported `.exe` file (415)
  or empty `.txt` file (400).
- **4:20–5:00** Show automated tests, evaluation metrics, limitations and fairness note.

## Demo questions

**Can it be wrong?** Yes. The model may miss skills, misread context or produce an
inconsistent score. The API validates the response structure, but a human must
verify the resume evidence. Candidates should have a way to correct errors.

**How do you stop bias?** We do not claim bias can be fully eliminated. The system
should avoid using protected characteristics, use job-related criteria only,
test outcomes on representative data, audit disparities, minimize personal data,
and keep a human reviewer accountable for every decision.

## Pull Request and submission

Create a feature branch, commit the changes, push it, and open a PR on GitHub.
Ask a reviewer to inspect the tests, prompt change, evaluation method and fairness
note; merge only after review. Submit the repository URL and merged PR URL to the
trainer. The PR and merge must be completed in your own GitHub account.

## Bonus

Record a short screen video showing one successful upload, the structured output,
and one failure case. Do not show `.env`, API keys, or real candidates' personal data.
