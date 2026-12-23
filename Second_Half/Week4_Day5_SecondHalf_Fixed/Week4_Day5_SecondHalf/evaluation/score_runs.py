"""Compare score values across two prediction runs.

Input JSON format: [{"resume_id":"resume_01","score":82}, ...]
Reports mean absolute score difference for resume IDs present in both runs.
"""
import json
import sys
from pathlib import Path

def load(path):
    rows = json.loads(Path(path).read_text(encoding="utf-8"))
    return {x["resume_id"]: float(x["score"]) for x in rows}

if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: python evaluation/score_runs.py run1.json run2.json")
    a, b = load(sys.argv[1]), load(sys.argv[2])
    ids = sorted(a.keys() & b.keys())
    if not ids:
        raise SystemExit("No common resume_id values found.")
    mean_diff = sum(abs(a[i] - b[i]) for i in ids) / len(ids)
    print(f"Resumes compared: {len(ids)}")
    print(f"Average absolute score difference: {mean_diff:.2f} points")
