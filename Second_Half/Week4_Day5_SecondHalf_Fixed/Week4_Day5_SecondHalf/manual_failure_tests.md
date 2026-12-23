# Manual failure test checklist (Task 2)

Perform these in Swagger at `/docs`. Use your configured API key only in your local `.env`.

| Failure case | How to trigger | Expected status | Expected message |
|---|---|---:|---|
| Unsupported file type | Upload `.exe` or `.jpg` | 415 | Unsupported resume file type. Upload PDF, TXT, or DOCX. |
| Empty upload | Upload a zero-byte `.txt` | 400 | Uploaded resume file is empty. |
| File too large | Upload a file larger than `MAX_FILE_MB` | 413 | Resume file exceeds the configured MB size limit. |
| Resume token limit | Set a small `MAX_RESUME_TOKENS`, restart API, submit longer text | 413 | Resume exceeds the configured token limit. |
| LLM timeout | Temporarily set a very low `LLM_TIMEOUT_SECONDS` and restart | 504 | The AI analysis timed out. Please try again. |
| LLM unavailable/rate-limited | Use invalid key or temporarily exceed provider quota | 503 or 502 | Friendly upstream service message. |

Record the actual status and response body from your own run before submitting screenshots.
