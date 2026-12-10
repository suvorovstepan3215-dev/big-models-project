#!/usr/bin/env python3
"""Ablation analysis: retrieval design and the self-check stage.

Arms compared against the final annotations:

* ``agent_expanded`` - the submitted agent (table-aware retrieval + self-check);
* ``agent_simple_retrieval`` - BM25 top-k only, no table-region expansion;
* ``agent_no_self_check`` - the verification draft from the submitted agent run,
  i.e. exactly what the pipeline would output if the self-check stage were off
  (no extra model call is made to derive this arm).

Also reports retrieval-level statistics and the self-check changes.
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
from src.validation import read_jsonl, validate_instance  # noqa: E402


def _latest(pattern: str) -> Path:
    paths = sorted(glob.glob(str(ROOT / pattern)), key=lambda name: Path(name).stat().st_mtime)
    if not paths:
        raise SystemExit(f"no files match {pattern}")
    return Path(paths[-1])


def _by_id(records: list[dict]) -> dict[str, dict]:
    return {record["instance_id"]: record for record in records}


def _prediction_from_draft(draft: dict) -> dict:
    return {
        "instance_id": draft.get("instance_id"),
        "verdict": draft.get("verdict"),
        "confidence": draft.get("confidence"),
        "predicted_eids": draft.get("predicted_eids", []),
        "issue_tags": draft.get("issue_tags", []),
        "rationale_short": draft.get("rationale_short", ""),
    }


def _simple_predictions(path_hint: str) -> dict[str, dict]:
    """Load the simple-retrieval ablation predictions.

    The run writes its output to ``outputs/`` (git-ignored), but the committed audit
    log contains the final prediction of every claim.  Fall back to the newest
    complete audit log so the analysis reproduces from a clean checkout.
    """
    hint = ROOT / path_hint
    if hint.exists():
        return _by_id(read_jsonl(path_hint))
    candidates = sorted(
        glob.glob(str(ROOT / "logs" / "agent_*ablation_simple*.jsonl")),
        key=lambda name: Path(name).stat().st_mtime,
    )
    for candidate in reversed(candidates):
        records = read_jsonl(candidate)
        if len(records) < 2:
            continue
        predictions = {}
        for audit in records:
            prediction = audit.get("final_prediction")
            if isinstance(prediction, dict) and prediction.get("instance_id"):
                predictions[prediction["instance_id"]] = prediction
        if predictions:
            print(f"note: {path_hint} not found; using committed audit log {Path(candidate).name}")
            return predictions
    raise SystemExit(
        f"no simple-retrieval predictions found: {path_hint} is missing and "
        "logs/agent_ablation_simple*.jsonl has no complete run"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gold", default="data/submission/final_annotations.jsonl")
    parser.add_argument("--main-log", default="logs/agent_*_agent_*.jsonl")
    parser.add_argument("--simple-output", default="outputs/agent_ablation_simple_postblind.jsonl")
    parser.add_argument("--output", default="reports/ablation.json")
    args = parser.parse_args()

    gold = _by_id(read_jsonl(args.gold))
    main_log = _by_id(read_jsonl(_latest(args.main_log)))
    simple = _simple_predictions(args.simple_output)

    submitted = _by_id(read_jsonl("data/submission/agent_raw.jsonl"))
    no_self_check: dict[str, dict] = {}
    invalid_drafts: list[dict] = []
    changed_verdict: list[dict] = []
    changed_evidence: list[dict] = []
    for instance_id, audit in main_log.items():
        draft = audit["verification_draft"]
        prediction = _prediction_from_draft(draft)
        errors = validate_instance("prediction", prediction)
        if errors:
            invalid_drafts.append({"instance_id": instance_id, "errors": errors})
            continue
        no_self_check[instance_id] = prediction
        final = audit["final_prediction"]
        if draft.get("verdict") != final.get("verdict"):
            changed_verdict.append({
                "instance_id": instance_id,
                "draft_verdict": draft.get("verdict"),
                "final_verdict": final.get("verdict"),
            })
        if set(draft.get("predicted_eids", [])) != set(final.get("predicted_eids", [])):
            changed_evidence.append({
                "instance_id": instance_id,
                "draft_eids": draft.get("predicted_eids", []),
                "final_eids": final.get("predicted_eids", []),
            })

    report = {
        "arms": {
            "agent_expanded": metrics(gold, submitted),
            "agent_simple_retrieval": metrics(gold, simple),
            "agent_no_self_check_valid_drafts": metrics(gold, no_self_check) if len(no_self_check) == len(gold) else None,
        },
        "self_check": {
            "records": len(main_log),
            "invalid_verification_drafts": invalid_drafts,
            "verdict_changes": changed_verdict,
            "evidence_changes": changed_evidence,
        },
        "retrieval": {
            "expanded": [
                {
                    "instance_id": instance_id,
                    "candidate_count": audit["retrieval"]["candidate_count"],
                    "candidate_chars": audit["retrieval"]["candidate_chars"],
                    "expanded_regions": [region["label"] for region in audit["retrieval"]["expanded_regions"]],
                    "table_caption_hits": [hit["bid"] for hit in audit["retrieval"]["table_caption_hits"]],
                }
                for instance_id, audit in sorted(main_log.items())
            ],
            "simple": [
                {
                    "instance_id": instance_id,
                    "candidate_count": audit["retrieval"]["candidate_count"],
                }
                for instance_id, audit in sorted(_by_id(read_jsonl(_latest("logs/agent_ablation_simple*.jsonl"))).items())
            ],
        },
        "format_repairs": {
            "main_run": sum(len(audit.get("format_repair_attempts") or []) for audit in main_log.values()),
            "main_run_ids": [i for i, audit in main_log.items() if audit.get("format_repair_attempts")],
        },
    }
    output = ROOT / args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    for arm in ("agent_expanded", "agent_simple_retrieval", "agent_no_self_check_valid_drafts"):
        value = report["arms"][arm]
        if value is None:
            print(f"[{arm}] n/a (invalid drafts)")
            continue
        print(f"[{arm}] verdict {value['verdict_correct']}/{value['n']} "
              f"evidence P={value['evidence_micro']['precision']:.3f} "
              f"R={value['evidence_micro']['recall']:.3f}")
    print(f"self-check verdict changes: {len(changed_verdict)}; evidence changes: {len(changed_evidence)}")
    print(f"report written: {output.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
