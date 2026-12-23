"""Evaluate extracted skills against the manually reviewed golden set.

Usage:
  python evaluation/evaluate.py evaluation/predictions_template.json
Predictions must contain one object per resume with resume_id and predicted_skills.
Skill matching is case-insensitive after whitespace normalization.
"""
import json
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent

def normalize(items):
    return {str(x).strip().casefold() for x in items if str(x).strip()}

def evaluate(predictions_path):
    gold = json.loads((BASE / "golden_set.json").read_text(encoding="utf-8"))
    predictions = json.loads(Path(predictions_path).read_text(encoding="utf-8"))
    predicted_by_id = {x["resume_id"]: normalize(x["predicted_skills"]) for x in predictions}
    tp = fp = fn = 0
    for item in gold:
        expected = normalize(item["expected_skills"])
        predicted = predicted_by_id.get(item["resume_id"], set())
        tp += len(expected & predicted)
        fp += len(predicted - expected)
        fn += len(expected - predicted)
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    exact_resume_accuracy = sum(
        normalize(x["expected_skills"]) == predicted_by_id.get(x["resume_id"], set())
        for x in gold
    ) / len(gold)
    print(f"True positives: {tp}")
    print(f"False positives: {fp}")
    print(f"False negatives: {fn}")
    print(f"Skill precision: {precision:.3f}")
    print(f"Skill recall: {recall:.3f}")
    print(f"Skill F1: {f1:.3f}")
    print(f"Exact-resume accuracy: {exact_resume_accuracy:.3f}")
    return {"precision": precision, "recall": recall, "f1": f1,
            "exact_resume_accuracy": exact_resume_accuracy}

if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python evaluation/evaluate.py <predictions.json>")
    evaluate(sys.argv[1])
