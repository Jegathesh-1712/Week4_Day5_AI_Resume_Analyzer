import io
import pytest
from fastapi.testclient import TestClient
from app import main

client = TestClient(main.app)

def test_health_endpoint():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"

def test_requires_exactly_one_resume_input():
    response = client.post("/analyze", data={"job_description": "Python developer"})
    assert response.status_code == 400

def test_rejects_unsupported_file_type():
    response = client.post(
        "/analyze",
        data={"job_description": "Python developer"},
        files={"resume_file": ("resume.exe", b"not a resume", "application/octet-stream")},
    )
    assert response.status_code == 415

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
        json={"resume_text": "This resume text is too long for limit.", "job_description": "Developer"},
    )
    assert response.status_code == 413

def test_request_id_header_is_returned():
    response = client.get("/health", headers={"X-Request-ID": "test-request-123"})
    assert response.headers["X-Request-ID"] == "test-request-123"

def test_invalid_llm_json_is_rejected():
    with pytest.raises(ValueError):
        main.parse_json_object("this is not json")
