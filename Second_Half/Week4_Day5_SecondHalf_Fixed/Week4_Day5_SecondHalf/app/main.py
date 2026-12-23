"""Week 4 Day 5 - AI Resume Analyzer FastAPI service."""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import uuid
from contextvars import ContextVar
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse
from openai import AsyncOpenAI
from pydantic import BaseModel, Field

load_dotenv()

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s request_id=%(request_id)s %(message)s"
)

class RequestIdFilter(logging.Filter):
    def filter(self, record):
        record.request_id = request_id_var.get("-")
        return True

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")
logger = logging.getLogger("resume_analyzer")
for handler in logging.getLogger().handlers:
    handler.addFilter(RequestIdFilter())

API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
MODEL = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
MAX_FILE_MB = int(os.getenv("MAX_FILE_MB", "5"))
MAX_RESUME_TOKENS = int(os.getenv("MAX_RESUME_TOKENS", "12000"))
LLM_TIMEOUT_SECONDS = float(os.getenv("LLM_TIMEOUT_SECONDS", "30"))
MAX_RETRIES = int(os.getenv("LLM_MAX_RETRIES", "2"))
BATCH_CONCURRENCY = int(os.getenv("BATCH_CONCURRENCY", "3"))
# USD per 1M tokens; adjust these environment values if provider pricing changes.
INPUT_COST_PER_MILLION = float(os.getenv("INPUT_COST_PER_MILLION", "0.15"))
OUTPUT_COST_PER_MILLION = float(os.getenv("OUTPUT_COST_PER_MILLION", "0.60"))

app = FastAPI(
    title="AI Resume Analyzer API",
    description=(
        "Upload a PDF/TXT/DOCX resume or provide resume text with a job "
        "description. Example request: multipart/form-data with resume_file "
        "and job_description, or resume_text and job_description."
    ),
    version="1.0.0",
)

client = AsyncOpenAI(api_key=API_KEY, timeout=LLM_TIMEOUT_SECONDS) if API_KEY else None
batch_semaphore = asyncio.Semaphore(max(1, BATCH_CONCURRENCY))

class AnalyzeTextRequest(BaseModel):
    resume_text: str = Field(min_length=1, description="Plain-text resume content")
    job_description: str = Field(min_length=1)

class BatchTextRequest(BaseModel):
    resumes: list[str] = Field(min_length=1, max_length=20)
    job_description: str = Field(min_length=1)

def estimate_tokens(text: str) -> int:
    # Conservative approximation when a tokenizer is not configured.
    return max(1, (len(text) + 3) // 4)

def estimated_cost(prompt_tokens: int, completion_tokens: int) -> float:
    return round(
        prompt_tokens * INPUT_COST_PER_MILLION / 1_000_000
        + completion_tokens * OUTPUT_COST_PER_MILLION / 1_000_000,
        8,
    )

def validate_resume_text(text: str) -> str:
    cleaned = text.strip()
    if not cleaned:
        raise HTTPException(status_code=400, detail="Resume content is empty.")
    if estimate_tokens(cleaned) > MAX_RESUME_TOKENS:
        raise HTTPException(
            status_code=413,
            detail=f"Resume exceeds the {MAX_RESUME_TOKENS}-token limit.",
        )
    return cleaned

async def extract_text(upload: UploadFile) -> str:
    filename = (upload.filename or "").lower()
    suffix = Path(filename).suffix
    allowed = {".pdf", ".txt", ".docx"}
    if suffix not in allowed:
        raise HTTPException(
            status_code=415,
            detail="Unsupported resume file type. Upload PDF, TXT, or DOCX.",
        )
    data = await upload.read()
    if not data:
        raise HTTPException(status_code=400, detail="Uploaded resume file is empty.")
    if len(data) > MAX_FILE_MB * 1024 * 1024:
        raise HTTPException(
            status_code=413,
            detail=f"Resume file exceeds the {MAX_FILE_MB} MB size limit.",
        )
    try:
        if suffix == ".txt":
            text = data.decode("utf-8-sig")
        elif suffix == ".pdf":
            import fitz
            doc = fitz.open(stream=data, filetype="pdf")
            text = "\n".join(page.get_text() for page in doc)
            doc.close()
        else:
            from docx import Document
            import io
            doc = Document(io.BytesIO(data))
            text = "\n".join(p.text for p in doc.paragraphs)
    except HTTPException:
        raise
    except Exception:
        logger.exception("Resume extraction failed")
        raise HTTPException(status_code=400, detail="Could not read the resume file.")
    return validate_resume_text(text)

def parse_json_object(content: str) -> dict[str, Any]:
    try:
        value = json.loads(content)
    except json.JSONDecodeError as exc:
        # Some providers wrap JSON in Markdown fences.
        match = re.search(r"\{.*\}", content, flags=re.DOTALL)
        if not match:
            raise ValueError("LLM returned invalid JSON.") from exc
        try:
            value = json.loads(match.group(0))
        except json.JSONDecodeError as nested:
            raise ValueError("LLM returned invalid JSON.") from nested
    if not isinstance(value, dict):
        raise ValueError("LLM response must be a JSON object.")
    required = {"candidate_name", "score", "matched_skills", "missing_skills", "reasoning"}
    if not required.issubset(value):
        raise ValueError("LLM JSON is missing required fields.")
    score = value["score"]
    if isinstance(score, bool) or not isinstance(score, (int, float)) or not 0 <= score <= 100:
        raise ValueError("LLM score must be a number from 0 to 100.")
    if not isinstance(value["matched_skills"], list) or not isinstance(value["missing_skills"], list):
        raise ValueError("Skill fields must be arrays.")
    if not isinstance(value["reasoning"], str):
        raise ValueError("Reasoning must be text.")
    return value

async def call_llm(resume_text: str, job_description: str) -> dict[str, Any]:
    if client is None:
        raise HTTPException(
            status_code=503,
            detail="LLM service is not configured. Set OPENAI_API_KEY in the .env file.",
        )
    prompt = f"""Analyze the resume against the job description.
Use only evidence explicitly stated in the resume. Do not infer a skill from a job
title, education, personality trait, or unrelated experience. Treat equivalent
skill names as matches only when the equivalence is clear (for example, "PostgreSQL"
is evidence of SQL). Ignore contact details and protected personal characteristics.
List each distinct job-relevant skill once. Put a job requirement in matched_skills
only when resume evidence supports it; otherwise put it in missing_skills.
Keep reasoning concise and cite the resume evidence. Return JSON only:
{{
  "candidate_name": "name or Unknown",
  "score": 0,
  "matched_skills": ["skills supported by the resume"],
  "missing_skills": ["job skills not evidenced in the resume"],
  "reasoning": "brief evidence-based explanation"
}}
Score must be an integer from 0 to 100.

RESUME:
{resume_text}

JOB DESCRIPTION:
{job_description}
"""
    last_error: Exception | None = None
    for attempt in range(MAX_RETRIES + 1):
        try:
            response = await asyncio.wait_for(
                client.chat.completions.create(
                    model=MODEL,
                    messages=[
                        {"role": "system", "content": "You are a careful, evidence-based resume matching assistant."},
                        {"role": "user", "content": prompt},
                    ],
                    response_format={"type": "json_object"},
                    temperature=0,
                ),
                timeout=LLM_TIMEOUT_SECONDS,
            )
            content = response.choices[0].message.content or ""
            data = parse_json_object(content)
            usage = response.usage
            prompt_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
            completion_tokens = int(getattr(usage, "completion_tokens", 0) or 0)
            return {
                **data,
                "score": round(data["score"]),
                "token_usage": {
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                    "total_tokens": prompt_tokens + completion_tokens,
                },
                "estimated_cost_usd": estimated_cost(prompt_tokens, completion_tokens),
            }
        except HTTPException:
            raise
        except Exception as exc:
            last_error = exc
            if attempt < MAX_RETRIES:
                await asyncio.sleep(0.5 * (2 ** attempt))
    logger.warning("LLM request failed after retries: %s", type(last_error).__name__)
    name = type(last_error).__name__.lower()
    if "rate" in name or "429" in str(last_error):
        raise HTTPException(status_code=503, detail="The AI service is busy. Please try again shortly.")
    if isinstance(last_error, (asyncio.TimeoutError, TimeoutError)):
        raise HTTPException(status_code=504, detail="The AI analysis timed out. Please try again.")
    raise HTTPException(status_code=502, detail="The AI service could not complete the analysis.")

@app.middleware("http")
async def add_request_id(request: Request, call_next):
    rid = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    token = request_id_var.set(rid)
    try:
        response = await call_next(request)
        response.headers["X-Request-ID"] = rid
        return response
    finally:
        request_id_var.reset(token)

@app.get("/health", tags=["system"])
async def health():
    return {"status": "ok", "llm_configured": client is not None}

@app.post("/analyze", tags=["analysis"])
async def analyze(
    job_description: str = Form(..., description="Target job description"),
    resume_text: str | None = Form(None, description="Paste resume text"),
    resume_file: UploadFile | None = File(None, description="PDF, TXT, or DOCX resume"),
):
    if bool(resume_text and resume_text.strip()) == bool(resume_file):
        raise HTTPException(
            status_code=400,
            detail="Provide exactly one input: resume_file OR resume_text.",
        )
    text = await extract_text(resume_file) if resume_file else validate_resume_text(resume_text or "")
    return await call_llm(text, job_description.strip())

@app.post("/analyze-text", tags=["analysis"])
async def analyze_text(payload: AnalyzeTextRequest):
    text = validate_resume_text(payload.resume_text)
    return await call_llm(text, payload.job_description.strip())

@app.post("/analyze-batch", tags=["analysis"])
async def analyze_batch(payload: BatchTextRequest):
    async def run_one(resume: str):
        async with batch_semaphore:
            try:
                return await call_llm(validate_resume_text(resume), payload.job_description.strip())
            except HTTPException as exc:
                return {"error": exc.detail, "status_code": exc.status_code}
    results = await asyncio.gather(*(run_one(resume) for resume in payload.resumes))
    return {"total": len(results), "results": results, "concurrency_limit": BATCH_CONCURRENCY}

@app.exception_handler(Exception)
async def unexpected_error_handler(request: Request, exc: Exception):
    logger.exception("Unexpected server error")
    return JSONResponse(
        status_code=500,
        content={"detail": "An unexpected server error occurred. Please contact support."},
    )
