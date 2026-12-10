#!/usr/bin/env python3
"""Score verdicts and evidence-block overlap against final human annotations."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.validation import read_jsonl  # noqa: E402

LABELS = ("warranted", "overclaimed", "contradicted", "insufficient")


def _f1(precision: float, recall: float) -> float:
    return 0.0 if precision + recall == 0 else 2 * precision * recall / (precision + recall)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gold", required=True, help="final_annotations.jsonl")
    parser.add_argument("--pred", required=True, help="baseline/agent prediction JSONL")
    parser.add_argument("--inputs", default="data/submission/inputs.jsonl")
    parser.add_argument("--output", help="Optional JSON report path")
    args = parser.parse_args()
    try:
        gold_records = read_jsonl(args.gold)
        pred_records = read_jsonl(args.pred)
        inputs = read_jsonl(args.inputs)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    gold = {record["instance_id"]: record for record in gold_records}
    predictions = {record["instance_id"]: record for record in pred_records}
    input_ids = {record["instance_id"] for record in inputs}
    if len(gold) != len(gold_records) or len(predictions) != len(pred_records):
        print("error: duplicate instance_id in gold or predictions", file=sys.stderr)
        return 1
    if set(gold) != set(predictions):
        print(
            f"error: gold/prediction coverage mismatch; missing predictions={sorted(set(gold)-set(predictions))}, "
            f"extra predictions={sorted(set(predictions)-set(gold))}",
            file=sys.stderr,
        )
        return 1
    if not set(gold).issubset(input_ids):
        print(f"error: records not found in inputs: {sorted(set(gold)-input_ids)}", file=sys.stderr)
        return 1

    count = len(gold)
    correct = sum(gold[key].get("verdict") == predictions[key].get("verdict") for key in gold)
    per_class: dict[str, dict[str, int | float]] = {}
    f1_values: list[float] = []
    for label in LABELS:
        tp = sum(gold[key].get("verdict") == label and predictions[key].get("verdict") == label for key in gold)
        fp = sum(gold[key].get("verdict") != label and predictions[key].get("verdict") == label for key in gold)
        fn = sum(gold[key].get("verdict") == label and predictions[key].get("verdict") != label for key in gold)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = _f1(precision, recall)
        per_class[label] = {"tp": tp, "fp": fp, "fn": fn, "precision": precision, "recall": recall, "f1": f1}
        if any(gold[key].get("verdict") == label for key in gold):
            f1_values.append(f1)

    true_positive = false_positive = false_negative = exact = 0
    for key in gold:
        expected = set(gold[key].get("supporting_eids", []))
        predicted = set(predictions[key].get("predicted_eids", []))
        true_positive += len(expected & predicted)
        false_positive += len(predicted - expected)
        false_negative += len(expected - predicted)
        exact += expected == predicted
    evidence_precision = true_positive / (true_positive + false_positive) if true_positive + false_positive else 0.0
    evidence_recall = true_positive / (true_positive + false_negative) if true_positive + false_negative else 0.0
    report = {
        "n": count,
        "verdict_accuracy": correct / count if count else 0.0,
        "verdict_correct": correct,
        "verdict_total": count,
        "macro_f1_present_gold_classes": sum(f1_values) / len(f1_values) if f1_values else 0.0,
        "per_class": per_class,
        "evidence_micro": {
            "tp": true_positive,
            "fp": false_positive,
            "fn": false_negative,
            "precision": evidence_precision,
            "recall": evidence_recall,
            "f1": _f1(evidence_precision, evidence_recall),
            "exact_set_matches": exact,
            "exact_set_accuracy": exact / count if count else 0.0,
        },
        "note": "Exact bid overlap is informative but not exhaustive; manually review alternate valid evidence blocks.",
    }
    text = json.dumps(report, ensure_ascii=False, indent=2)
    print(text)
    if args.output:
        output = Path(args.output)
        if not output.is_absolute():
            output = ROOT / output
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
