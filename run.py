#!/usr/bin/env python3
"""Run the one-pass LLM baseline or the multi-stage evidence agent.

The command writes one prediction JSONL and one audit JSONL per run, plus a
run manifest with model, backend, prompt hashes, usage and timing.  The agent
has separately inspectable retrieval -> verification -> self-check stages; the
`--retrieval simple --skip-self-check` combination is the ablation arm.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.agent import prompt_hashes, run_agent
from src.baseline import run_baseline
from src.llm_client import LLMClient, LLMClientError, client_from_env
from src.paper_loader import PROJECT_ROOT, load_paper, resolve_project_path
from src.validation import read_jsonl, validate_instance, validate_record_references, validate_unique_ids

PROMPT_FILES = ("baseline_system.md", "verification_system.md", "self_check_system.md")


def _write_jsonl_line(handle: Any, value: dict[str, Any]) -> None:
    handle.write(json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n")
    handle.flush()


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _usage_sum(usages: list[dict[str, Any]]) -> dict[str, int]:
    totals: dict[str, int] = {}
    for usage in usages:
        if not isinstance(usage, dict):
            continue
        for key, value in usage.items():
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                totals[key] = totals.get(key, 0) + int(value)
    return totals


def _task(args: argparse.Namespace, record: dict[str, Any], paper: dict[str, Any],
          client: LLMClient) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    started = time.perf_counter()
    if args.method == "baseline":
        prediction, audit = run_baseline(record, paper, client, args.baseline_top_k)
    else:
        prediction, audit = run_agent(
            record, paper, client,
            top_k=args.top_k,
            expand_tables=args.retrieval == "expanded",
            skip_self_check=args.skip_self_check,
            caption_top_k=args.caption_top_k,
            max_blocks=args.max_blocks,
            max_chars=args.max_chars,
        )
    usage = dict(audit.get("usage") or {})
    return prediction, audit, {"instance_id": record["instance_id"],
                               "usage": usage,
                               "seconds": round(time.perf_counter() - started, 3)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--method", choices=("baseline", "agent"), required=True)
    parser.add_argument("--input", required=True, help="JSONL input path relative to the project root")
    parser.add_argument("--output", required=True, help="Prediction JSONL output path relative to the project root")
    parser.add_argument("--top-k", type=int, default=12, help="BM25 blocks used by the agent")
    parser.add_argument(
        "--baseline-top-k", type=int, default=0,
        help="Optional BM25 context for baseline; 0 sends the full article (default)",
    )
    parser.add_argument(
        "--retrieval", choices=("expanded", "simple"), default="expanded",
        help="Agent retrieval: full table-aware retrieval or BM25 top-k only (ablation)",
    )
    parser.add_argument(
        "--skip-self-check", action="store_true",
        help="Ablation: return the verification draft without the self-check stage",
    )
    parser.add_argument("--caption-top-k", type=int, default=2,
                        help="Table captions used for structural expansion")
    parser.add_argument("--max-blocks", type=int, default=70, help="Maximum candidate blocks per claim")
    parser.add_argument("--max-chars", type=int, default=30000, help="Maximum candidate characters per claim")
    parser.add_argument("--max-workers", type=int, default=1, help="Parallel claims (model calls are independent)")
    parser.add_argument("--backend", choices=("auto", "openai", "deepseek"), default="auto",
                        help="Model backend; auto reads LLM_BACKEND from the environment")
    parser.add_argument("--tag", default="", help="Optional run tag included in log and manifest names")
    parser.add_argument("--log-dir", default="logs", help="Audit log directory relative to the project root")
    parser.add_argument("--dry-run", action="store_true", help="Validate inputs and referenced papers without calling an LLM")
    args = parser.parse_args()
    if args.top_k < 1 or args.baseline_top_k < 0:
        parser.error("--top-k must be >= 1 and --baseline-top-k must be >= 0")
    if args.max_workers < 1:
        parser.error("--max-workers must be >= 1")

    try:
        records = read_jsonl(args.input)
        if not records:
            raise ValueError(f"Input contains no records: {args.input}")
        errors = validate_unique_ids(records, args.input)
        for index, record in enumerate(records, start=1):
            errors.extend(f"{args.input}:{index}: {message}" for message in validate_instance("input", record))
            errors.extend(f"{args.input}:{index}: {message}" for message in validate_record_references("input", record))
        if errors:
            raise ValueError("Input validation failed:\n- " + "\n- ".join(errors))

        paper_cache: dict[str, dict[str, Any]] = {}
        for record in records:
            path = str(resolve_project_path(record["article_path"]))
            if path not in paper_cache:
                paper_cache[path] = load_paper(path, record["paper_id"])
        if args.dry_run:
            print(f"Validated {len(records)} inputs and {len(paper_cache)} full-paper files; no model call made.")
            return 0

        if args.backend == "openai":
            os.environ["LLM_BACKEND"] = "openai"
        elif args.backend == "deepseek":
            os.environ["LLM_BACKEND"] = "deepseek"
        client = client_from_env()
        output_path = resolve_project_path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        tag = f"_{args.tag}" if args.tag else ""
        log_dir = resolve_project_path(args.log_dir)
        log_dir.mkdir(parents=True, exist_ok=True)
        log_path = log_dir / f"{args.method}{tag}_{timestamp}.jsonl"
        manifest_path = log_dir / f"{args.method}{tag}_{timestamp}.manifest.json"
        partial_path = output_path.with_name(output_path.name + ".partial")
        if partial_path.exists():
            partial_path.unlink()

        started_at = datetime.now(timezone.utc).isoformat()
        run_started = time.perf_counter()
        per_record: list[dict[str, Any]] = []
        with partial_path.open("w", encoding="utf-8") as out, log_path.open("w", encoding="utf-8") as log:
            def submit_all(executor: concurrent.futures.ThreadPoolExecutor | None) -> None:
                if executor is None:
                    for index, record in enumerate(records, start=1):
                        paper = paper_cache[str(resolve_project_path(record["article_path"]))]
                        print(f"[{index}/{len(records)}] {record['instance_id']} start", flush=True)
                        prediction, audit, timing = _task(args, record, paper, client)
                        _write_jsonl_line(out, prediction)
                        _write_jsonl_line(log, audit)
                        per_record.append(timing)
                        print(f"[{index}/{len(records)}] {record['instance_id']} done", flush=True)
                else:
                    futures = {}
                    for record in records:
                        paper = paper_cache[str(resolve_project_path(record["article_path"]))]
                        futures[record["instance_id"]] = executor.submit(_task, args, record, paper, client)
                    for index, record in enumerate(records, start=1):
                        prediction, audit, timing = futures[record["instance_id"]].result()
                        _write_jsonl_line(out, prediction)
                        _write_jsonl_line(log, audit)
                        per_record.append(timing)
                        print(f"[{index}/{len(records)}] {record['instance_id']} done")

            if args.max_workers == 1:
                submit_all(None)
            else:
                with concurrent.futures.ThreadPoolExecutor(max_workers=args.max_workers) as executor:
                    submit_all(executor)
        partial_path.replace(output_path)
        elapsed = time.perf_counter() - run_started

        manifest = {
            "method": args.method,
            "tag": args.tag,
            "started_at": started_at,
            "finished_at": datetime.now(timezone.utc).isoformat(),
            "elapsed_seconds": round(elapsed, 3),
            "backend": os.environ.get("LLM_BACKEND", "openai"),
            "model": getattr(client, "model", None),
            "endpoint": getattr(client, "endpoint", None),
            "arguments": {
                "input": args.input,
                "output": args.output,
                "top_k": args.top_k,
                "baseline_top_k": args.baseline_top_k,
                "retrieval": args.retrieval,
                "skip_self_check": args.skip_self_check,
                "caption_top_k": args.caption_top_k,
                "max_blocks": args.max_blocks,
                "max_chars": args.max_chars,
                "max_workers": args.max_workers,
                "temperature": 0,
            },
            "input_sha256": _sha256(resolve_project_path(args.input)),
            "output_sha256": _sha256(output_path),
            "audit_log": str(log_path.relative_to(PROJECT_ROOT)),
            "prompt_sha256": prompt_hashes(*PROMPT_FILES),
            "n_records": len(records),
            "usage_totals": _usage_sum([item["usage"] for item in per_record]),
            "per_record": per_record,
        }
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"Predictions: {output_path.relative_to(PROJECT_ROOT)}")
        print(f"Audit log: {log_path.relative_to(PROJECT_ROOT)}")
        print(f"Run manifest: {manifest_path.relative_to(PROJECT_ROOT)}")
        return 0
    except (ValueError, OSError, LLMClientError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
