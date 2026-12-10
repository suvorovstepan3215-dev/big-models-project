"""Multi-stage scientific-claim agent: retrieval -> verification -> self-check.

Each stage is separately executable in code and separately logged:

* retrieval is a deterministic Python step (BM25 + table-region expansion),
* verification is one model call that receives the claim and the candidates,
* self-check is a second, independent model call that re-checks references,
  numbers, conditions and claim strength and may correct the draft.

The agent never reads human annotations, corrected outputs or
``source_location``; only the claim text and the selected article blocks are
sent to the model.
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any

from src.llm_client import LLMClient, LLMClientError, complete_json_checked
from src.retrieval import format_blocks_for_prompt, retrieve_evidence
from src.validation import validate_instance, validate_prediction

ROOT = Path(__file__).resolve().parents[1]


def _prompt(name: str) -> str:
    return (ROOT / "prompts" / name).read_text(encoding="utf-8")


def prompt_hashes(*names: str) -> dict[str, str]:
    return {
        name: hashlib.sha256(_prompt(name).encode("utf-8")).hexdigest()
        for name in names
    }


def _usage_sum(usages: list[dict[str, Any]]) -> dict[str, int]:
    totals: dict[str, int] = {}
    for usage in usages:
        if not isinstance(usage, dict):
            continue
        for key, value in usage.items():
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                totals[key] = totals.get(key, 0) + int(value)
    return totals


def run_agent(
    record: dict[str, Any],
    paper: dict[str, Any],
    client: LLMClient,
    top_k: int = 12,
    expand_tables: bool = True,
    skip_self_check: bool = False,
    caption_top_k: int = 2,
    max_blocks: int = 70,
    max_chars: int = 30000,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Run the three separately logged stages and return prediction + trace."""
    claim = record["claim"]["text"]
    started = time.perf_counter()

    # Stage 1: retrieval (Python step, no model call).
    retrieval = retrieve_evidence(
        paper["blocks"],
        claim,
        top_k=top_k,
        caption_top_k=caption_top_k,
        max_blocks=max_blocks,
        max_chars=max_chars,
        expand_tables=expand_tables,
    )
    candidates = retrieval.blocks
    candidate_bids = {block["bid"] for block in candidates}
    if not candidates:
        raise LLMClientError(f"Retrieval returned no candidates for {record['instance_id']}")

    claim_payload = {
        "instance_id": record["instance_id"],
        "paper_id": paper["paper_id"],
        # `source_location` is human-only provenance metadata, not model context.
        "claim": claim,
        "retrieved_blocks": [
            {
                "bid": block["bid"],
                "section": block.get("section"),
                "page": block.get("page"),
                "kind": block.get("kind"),
                "label": block.get("label"),
                "text": block["text"],
            }
            for block in candidates
        ],
    }

    # Stage 2: verification.
    verify_started = time.perf_counter()
    verify_result, verify_repairs = complete_json_checked(
        client,
        system=_prompt("verification_system.md"),
        user=json.dumps(claim_payload, ensure_ascii=False),
        validate=validate_prediction(record["instance_id"]),
        max_retries=1,
    )
    verify_seconds = time.perf_counter() - verify_started
    draft = verify_result.data
    if draft.get("instance_id") != record["instance_id"]:
        raise LLMClientError(f"Verification changed instance_id for {record['instance_id']}")

    # Stage 3: independent self-check (optional, used by the ablation).
    self_check_result = None
    self_check_seconds = 0.0
    self_check_repairs: list[dict[str, Any]] = []
    if skip_self_check:
        prediction = draft
    else:
        draft_ids = draft.get("predicted_eids", [])
        if not isinstance(draft_ids, list) or not all(isinstance(bid, str) for bid in draft_ids):
            draft_ids = []
        cited_ids = set(draft_ids)
        self_check_payload = {
            **claim_payload,
            "draft_prediction": draft,
            "cited_blocks": [block for block in candidates if block["bid"] in cited_ids],
        }
        self_check_started = time.perf_counter()
        self_check_result, self_check_repairs = complete_json_checked(
            client,
            system=_prompt("self_check_system.md"),
            user=json.dumps(self_check_payload, ensure_ascii=False),
            validate=validate_prediction(record["instance_id"]),
            max_retries=1,
        )
        self_check_seconds = time.perf_counter() - self_check_started
        prediction = self_check_result.data
    if prediction.get("instance_id") != record["instance_id"]:
        raise LLMClientError(f"Self-check changed instance_id for {record['instance_id']}")

    schema_errors = validate_instance("prediction", prediction)
    if schema_errors:
        raise LLMClientError("Agent prediction failed schema validation: " + "; ".join(schema_errors))
    invalid_bids = sorted(set(prediction["predicted_eids"]) - candidate_bids)
    if invalid_bids:
        raise LLMClientError(f"Prediction cited blocks that were not retrieved: {invalid_bids}")

    prompt_names = ["verification_system.md"]
    if not skip_self_check:
        prompt_names.append("self_check_system.md")
    changed = (
        not skip_self_check
        and self_check_result is not None
        and self_check_result.data.get("verdict") != draft.get("verdict")
    )
    audit = {
        "instance_id": record["instance_id"],
        "method": "agent",
        "stages": ["retrieval_bm25_table_regions", "verification_llm"]
        + ([] if skip_self_check else ["self_check_llm"]),
        "retrieval": retrieval.audit,
        "retrieval_top_k": top_k,
        "retrieval_expanded_tables": expand_tables,
        "self_check_skipped": skip_self_check,
        "verdict_changed_by_self_check": bool(changed),
        "temperature": 0,
        "verification_draft": draft,
        "verification_raw": verify_result.raw_content,
        "self_check_raw": self_check_result.raw_content if self_check_result is not None else None,
        "final_prediction": prediction,
        "model": (self_check_result.model if self_check_result is not None else verify_result.model),
        "usage": _usage_sum([
            verify_result.usage,
            self_check_result.usage if self_check_result is not None else {},
        ]),
        "prompt_sha256": prompt_hashes(*prompt_names),
        "timing_seconds": {
            "verification": round(verify_seconds, 3),
            "self_check": round(self_check_seconds, 3),
            "total": round(time.perf_counter() - started, 3),
        },
    }
    return prediction, audit

