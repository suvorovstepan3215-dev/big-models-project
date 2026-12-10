"""Single-call LLM baseline used for the controlled comparison."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from src.llm_client import LLMClient, LLMClientError, complete_json_checked
from src.retrieval import BM25Retriever, format_blocks_for_prompt
from src.validation import validate_prediction

ROOT = Path(__file__).resolve().parents[1]


def _read_prompt(filename: str) -> str:
    return (ROOT / "prompts" / filename).read_text(encoding="utf-8")


def run_baseline(
    record: dict[str, Any],
    paper: dict[str, Any],
    client: LLMClient,
    context_top_k: int = 0,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return one prediction and audit metadata.

    context_top_k=0 sends every block. A positive value applies BM25 over the
    whole paper; it is an explicit, reproducible context strategy, not truncation.
    """
    all_blocks = paper["blocks"]
    if context_top_k > 0:
        query = record["claim"]["text"]
        hits = BM25Retriever(all_blocks).search(query, top_k=context_top_k)
        selected = [hit.block for hit in hits]
        strategy = "bm25_top_k"
    else:
        selected = all_blocks
        strategy = "full_paper"
    if not selected:
        raise LLMClientError(f"No paper blocks were selected for {record['instance_id']}")

    user_payload = {
        "instance_id": record["instance_id"],
        "paper_id": paper["paper_id"],
        # `source_location` is human-only provenance metadata, not model context.
        "claim": record["claim"]["text"],
        "article_blocks": format_blocks_for_prompt(selected),
    }
    result, repair_attempts = complete_json_checked(
        client,
        system=_read_prompt("baseline_system.md"),
        user=json.dumps(user_payload, ensure_ascii=False),
        validate=validate_prediction(record["instance_id"]),
        max_retries=1,
    )
    prediction = result.data
    valid_bids = {block["bid"] for block in selected}
    invalid_bids = sorted(set(prediction["predicted_eids"]) - valid_bids)
    if invalid_bids:
        raise LLMClientError(f"Baseline cited blocks not supplied to the model: {invalid_bids}")
    audit = {
        "instance_id": record["instance_id"],
        "method": "baseline",
        "context_strategy": strategy,
        "context_top_k": context_top_k,
        "context_block_count": len(selected),
        "context_bids": [block["bid"] for block in selected],
        "temperature": 0,
        "prompt_sha256": hashlib.sha256(_read_prompt("baseline_system.md").encode("utf-8")).hexdigest(),
        "model": result.model,
        "usage": result.usage,
        "raw_response": result.raw_content,
        "format_repair_attempts": repair_attempts,
    }
    return prediction, audit
