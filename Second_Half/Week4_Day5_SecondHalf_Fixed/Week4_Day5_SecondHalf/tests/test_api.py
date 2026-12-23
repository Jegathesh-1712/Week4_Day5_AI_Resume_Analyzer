import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import main

client = TestClient(main.app)

VALID_RESULT = {
    "candidate_name": "Arun Kumar",
    "score": 86,
    "matched_skills": ["Python", "SQL"],
    "missing_skills": ["Docker"],
    "reasoning": "Python and SQL are listed in the resume.",
}

def fake_response(content):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))],
        usage=SimpleNamespace(prompt_tokens=100, completion_tokens=40),
    )

class FakeCompletions:
    def __init__(self, contents):
        self.contents = list(contents)
        self.calls = 0

    async def create(self, **kwargs):
        self.calls += 1
        content = self.contents.pop(0)
        return fake_response(content)

def install_mock_llm(monkeypatch, contents):
    completions = FakeCompletions(contents)
    fake_client = SimpleNamespace(
        chat=SimpleNamespace(completions=completions)
    )
    monkeypatch.setattr(main, "client", fake_client)
    async def no_wait(_seconds):
        return None
    monkeypatch.setattr(main.asyncio, "sleep", no_wait)
    return completions

def test_health_endpoint():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"

def test_successful_analysis_with_mocked_llm(monkeypatch):
    install_mock_llm(monkeypatch, [json.dumps(VALID_RESULT)])
    response = client.post(
        "/analyze-text",
        json={"resume_text": "Arun Kumar. Python and SQL.", "job_description": "Python SQL Docker"},
    )
    assert response.status_code == 200
    assert response.json()["candidate_name"] == "Arun Kumar"
    assert response.json()["matched_skills"] == ["Python", "SQL"]
    assert response.json()["token_usage"]["total_tokens"] == 140

def test_invalid_json_then_successful_retry(monkeypatch):
    mock = install_mock_llm(monkeypatch, ["not valid json", json.dumps(VALID_RESULT)])
    monkeypatch.setattr(main, "MAX_RETRIES", 1)
    response = client.post(
        "/analyze-text",
        json={"resume_text": "Python developer", "job_description": "Python"},
    )
    assert response.status_code == 200
    assert mock.calls == 2

def test_empty_file_returns_400():
    response = client.post(
        "/analyze",
        data={"job_description": "Python developer"},
        files={"resume_file": ("empty.txt", b"", "text/plain")},
    )
    assert response.status_code == 400
    assert "empty" in response.json()["detail"].lower()

def test_wrong_file_type_returns_415():
    response = client.post(
        "/analyze",
        data={"job_description": "Python developer"},
        files={"resume_file": ("resume.exe", b"not a resume", "application/octet-stream")},
    )
    assert response.status_code == 415

def test_requires_exactly_one_resume_input():
    response = client.post("/analyze", data={"job_description": "Python developer"})
    assert response.status_code == 400

def test_rejects_empty_resume_text():
    response = client.post(
        "/analyze-text",
        json={"resume_text": "   ", "job_description": "Python developer"},
    )
    assert response.status_code == 400

def test_rejects_resume_over_token_limit(monkeypatch):
    monkeypatch.setattr(main, "MAX_RESUME_TOKENS", 2)
    response = client.post(
        "/analyze-text",
        json={"resume_text": "This resume text is too long.", "job_description": "Developer"},
    )
    assert response.status_code == 413

def test_request_id_header_is_returned():
    response = client.get("/health", headers={"X-Request-ID": "test-request-123"})
    assert response.headers["X-Request-ID"] == "test-request-123"

def test_parse_json_from_markdown_fence():
    result = main.parse_json_object("```json\\n" + json.dumps(VALID_RESULT) + "\\n```")
    assert result["candidate_name"] == "Arun Kumar"

def test_parse_invalid_json_raises_value_error():
    with pytest.raises(ValueError):
        main.parse_json_object("this is not json")
