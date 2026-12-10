#!/usr/bin/env python3
"""Compare baseline/agent outputs (raw and human-corrected) with final annotations.

Writes a machine-readable report used by reports/report.md.  Evidence metrics use
exact bid overlap, which is informative but not exhaustive: several claims have
more than one valid evidence chain, so the report also records how many cited
ID sets were accepted by the human reviewer.
"""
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


def _evidence(record: dict) -> set[str]:
    if "supporting_eids" in record:
        return set(record["supporting_eids"])
    return set(record.get("predicted_eids", []))


def _verdict(record: dict) -> str:
    return str(record.get("verdict"))


def metrics(gold: dict[str, dict], predictions: dict[str, dict]) -> dict:
    ids = sorted(gold)
    correct = sum(_verdict(gold[key]) == _verdict(predictions[key]) for key in ids)
    per_class: dict[str, dict[str, float | int]] = {}
    present_f1: list[float] = []
    for label in LABELS:
        tp = sum(_verdict(gold[k]) == label and _verdict(predictions[k]) == label for k in ids)
        fp = sum(_verdict(gold[k]) != label and _verdict(predictions[k]) == label for k in ids)
        fn = sum(_verdict(gold[k]) == label and _verdict(predictions[k]) != label for k in ids)
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        per_class[label] = {"tp": tp, "fp": fp, "fn": fn,
                            "precision": precision, "recall": recall, "f1": _f1(precision, recall)}
        if any(_verdict(gold[k]) == label for k in ids):
            present_f1.append(_f1(precision, recall))
    tp = fp = fn = exact = 0
    for key in ids:
        expected = _evidence(gold[key])
        predicted = _evidence(predictions[key])
        tp += len(expected & predicted)
        fp += len(predicted - expected)
        fn += len(expected - predicted)
        exact += expected == predicted
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    return {
        "n": len(ids),
        "verdict_correct": correct,
        "verdict_accuracy": correct / len(ids),
        "macro_f1_present_gold_classes": sum(present_f1) / len(present_f1) if present_f1 else 0.0,
        "per_class": per_class,
        "evidence_micro": {
            "tp": tp, "fp": fp, "fn": fn,
            "precision": precision, "recall": recall, "f1": _f1(precision, recall),
            "exact_set_matches": exact, "exact_set_accuracy": exact / len(ids),
            "mean_cited_blocks": sum(len(_evidence(predictions[k])) for k in ids) / len(ids),
        },
        "verdict_errors": [
            {"instance_id": k, "gold": _verdict(gold[k]), "predicted": _verdict(predictions[k])}
            for k in ids if _verdict(gold[k]) != _verdict(predictions[k])
        ],
        "evidence_misses": [
            {"instance_id": k,
             "missing": sorted(_evidence(gold[k]) - _evidence(predictions[k])),
             "extra": sorted(_evidence(predictions[k]) - _evidence(gold[k]))}
            for k in ids if _evidence(gold[k]) != _evidence(predictions[k])
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gold", default="data/submission/final_annotations.jsonl")
    parser.add_argument("--output", default="reports/metrics.json")
    parser.add_argument(
        "--method", action="append", default=[],
        help="label=path pairs; defaults cover the four compared files",
    )
    args = parser.parse_args()
    default_methods = [
        "llm_raw=data/submission/llm_raw.jsonl",
        "llm_corrected=data/submission/llm_corrected.jsonl",
        "agent_raw=data/submission/agent_raw.jsonl",
        "agent_corrected=data/submission/agent_corrected.jsonl",
    ]
    method_args = args.method or default_methods
    gold_records = read_jsonl(args.gold)
    gold = {record["instance_id"]: record for record in gold_records}

    report: dict = {"gold": args.gold, "methods": {}}
    for spec in method_args:
        label, path = spec.split("=", 1)
        records = read_jsonl(path)
        predictions = {record["instance_id"]: record for record in records}
        if set(predictions) != set(gold):
            raise SystemExit(f"{label}: instance_id coverage mismatch")
        result = metrics(gold, predictions)
        result["path"] = path
        report["methods"][label] = result
        print(f"[{label}] verdict {result['verdict_correct']}/{result['n']} "
              f"evidence P={result['evidence_micro']['precision']:.3f} "
              f"R={result['evidence_micro']['recall']:.3f}")

    # Human-correction statistics for files that record changes_from_raw.
    corrections: dict[str, dict] = {}
    for spec in method_args:
        label, path = spec.split("=", 1)
        if label.endswith("_corrected"):
            records = read_jsonl(path)
            changed = [record for record in records if record.get("changes_from_raw")]
            minutes = [float(record.get("human_minutes", 0.0)) for record in records]
            corrections[label] = {
                "records": len(records),
                "records_with_changes": len(changed),
                "changed_ids": [record["instance_id"] for record in changed],
                "mean_human_minutes": sum(minutes) / len(minutes) if minutes else 0.0,
                "total_human_minutes": sum(minutes),
            }
    report["human_corrections"] = corrections
    output = ROOT / args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"report written: {output.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
