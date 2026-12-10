#!/usr/bin/env python3
"""Robustness analysis over the two semantics-preserving input transformations.

For every variant input the script compares the agent output with the final
annotation of the source claim, checks stability across repeated runs and
records the cases where the verdict or evidence set changed.
"""
from __future__ import annotations

import argparse
import glob
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.analyze_results import metrics  # noqa: E402
from src.validation import read_jsonl  # noqa: E402


def _by_id(records: list[dict]) -> dict[str, dict]:
    return {record["instance_id"]: record for record in records}


def _eids(record: dict) -> set[str]:
    return set(record.get("supporting_eids", record.get("predicted_eids", [])))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gold", default="data/submission/final_annotations.jsonl")
    parser.add_argument("--inputs", default="data/robustness/inputs.jsonl")
    parser.add_argument("--manifest", default="data/robustness/manifest.jsonl")
    parser.add_argument("--predictions", default="data/robustness/predictions.jsonl")
    parser.add_argument(
        "--repeat", action="append", default=[],
        help="extra repeat prediction files; the main predictions file is always included",
    )
    parser.add_argument("--original-agent", default="data/submission/agent_raw.jsonl")
    parser.add_argument("--output", default="reports/robustness.json")
    args = parser.parse_args()

    gold = _by_id(read_jsonl(args.gold))
    inputs = _by_id(read_jsonl(args.inputs))
    manifest = read_jsonl(args.manifest)
    repeats = args.repeat
    if not repeats:
        repeats = sorted(glob.glob(str(ROOT / "data/robustness/predictions_repeat*.jsonl")))
        if len(repeats) < 2:
            print(
                "warning: no repeat files found; stability is computed over a single run "
                "(pass --repeat or commit data/robustness/predictions_repeat*.jsonl)"
            )
        else:
            print(f"note: auto-discovered {len(repeats)} repeat prediction files")
    prediction_files = [args.predictions] + repeats
    runs = [_by_id(read_jsonl(path)) for path in prediction_files]
    original = _by_id(read_jsonl(args.original_agent))

    expected_variants = set(inputs)
    for index, run in enumerate(runs, start=1):
        if set(run) != expected_variants:
            raise SystemExit(f"repeat {index}: coverage mismatch with robustness inputs")

    transformed_gold: dict[str, dict] = {}
    for entry in manifest:
        source_id = entry["source_instance_id"]
        variant_id = entry["variant_instance_id"]
        if source_id not in gold:
            raise SystemExit(f"manifest references unknown source {source_id}")
        transformed_gold[variant_id] = gold[source_id]

    comparison = metrics(transformed_gold, runs[0])
    # Repeat-stability: identical verdict and identical evidence set across repeats.
    verdict_stable = 0
    evidence_stable = 0
    unstable: list[dict] = []
    for variant_id in sorted(expected_variants):
        verdicts = [run[variant_id]["verdict"] for run in runs]
        eids = [sorted(_eids(run[variant_id])) for run in runs]
        verdict_stable += len(set(verdicts)) == 1
        evidence_stable += len({tuple(e) for e in eids}) == 1
        if len(set(verdicts)) > 1 or len({tuple(e) for e in eids}) > 1:
            unstable.append({
                "variant_instance_id": variant_id,
                "verdicts": verdicts,
                "evidence_sets": eids,
            })

    # Transformation-level stability against the source claim's final annotation
    # and against the submitted agent output.
    per_transformation: dict[str, dict] = {}
    for entry in manifest:
        transformation = entry["transformation"]
        bucket = per_transformation.setdefault(
            transformation, {"n": 0, "verdict_matches_final": 0, "same_verdict_as_original_agent": 0,
                             "same_evidence_as_original_agent": 0, "differences": []}
        )
        bucket["n"] += 1
        variant = runs[0][entry["variant_instance_id"]]
        source = gold[entry["source_instance_id"]]
        original_record = original[entry["source_instance_id"]]
        if variant["verdict"] == source["verdict"]:
            bucket["verdict_matches_final"] += 1
        else:
            bucket["differences"].append({
                "variant_instance_id": entry["variant_instance_id"],
                "final_verdict": source["verdict"],
                "variant_verdict": variant["verdict"],
                "variant_eids": sorted(_eids(variant)),
            })
        if variant["verdict"] == original_record["verdict"]:
            bucket["same_verdict_as_original_agent"] += 1
        if _eids(variant) == _eids(original_record):
            bucket["same_evidence_as_original_agent"] += 1

    report = {
        "n_source_claims": len({entry["source_instance_id"] for entry in manifest}),
        "n_variants": len(manifest),
        "repeats_per_variant": len(runs),
        "prediction_files": prediction_files,
        "metrics_vs_final": comparison,
        "repeat_stability": {
            "verdict_stable": verdict_stable,
            "verdict_stable_rate": verdict_stable / len(expected_variants),
            "evidence_stable": evidence_stable,
            "evidence_stable_rate": evidence_stable / len(expected_variants),
            "unstable_variants": unstable,
        },
        "per_transformation": per_transformation,
    }
    output = ROOT / args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"variants: {report['n_variants']} from {report['n_source_claims']} claims; repeats: {len(runs)}")
    print(f"verdict matches final: {comparison['verdict_correct']}/{comparison['n']}")
    print(f"repeat-stable verdicts: {verdict_stable}/{len(expected_variants)}; "
          f"repeat-stable evidence sets: {evidence_stable}/{len(expected_variants)}")
    for name, bucket in per_transformation.items():
        print(f"{name}: verdict matches {bucket['verdict_matches_final']}/{bucket['n']}; "
              f"same as original agent verdict {bucket['same_verdict_as_original_agent']}/{bucket['n']}; "
              f"same evidence {bucket['same_evidence_as_original_agent']}/{bucket['n']}")
    print(f"report written: {output.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
