#!/usr/bin/env python3
"""Validate article JSON, JSONL schemas, and block-ID references."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.paper_loader import load_paper, resolve_project_path  # noqa: E402
from src.validation import (  # noqa: E402
    DataValidationError,
    read_jsonl,
    validate_instance,
    validate_record_references,
    validate_unique_ids,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kind", choices=("paper", "input", "prediction", "annotation", "review"), required=True)
    parser.add_argument("--path", required=True)
    parser.add_argument("--inputs", help="Required for prediction/annotation cross-reference validation")
    args = parser.parse_args()
    errors: list[str] = []
    try:
        if args.kind == "paper":
            path = resolve_project_path(args.path)
            paper = json.loads(path.read_text(encoding="utf-8"))
            errors.extend(validate_instance("paper", paper))
            try:
                load_paper(path, paper.get("paper_id") if isinstance(paper, dict) else None)
            except ValueError as exc:
                errors.append(str(exc))
            count = len(paper.get("blocks", [])) if isinstance(paper, dict) else 0
            if errors:
                raise DataValidationError("\n- " + "\n- ".join(errors))
            print(f"OK: paper {paper['paper_id']} ({count} blocks)")
            return 0

        records = read_jsonl(args.path)
        errors.extend(validate_unique_ids(records, args.path))
        inputs_by_id = None
        if args.kind in ("prediction", "annotation"):
            if not args.inputs:
                parser.error(f"--inputs is required for --kind {args.kind}")
            input_records = read_jsonl(args.inputs)
            inputs_by_id = {record.get("instance_id"): record for record in input_records}
        for line_number, record in enumerate(records, start=1):
            errors.extend(
                f"{args.path}:{line_number}: {message}"
                for message in validate_instance(args.kind, record)
            )
            if args.kind in ("input", "prediction", "annotation"):
                errors.extend(
                    f"{args.path}:{line_number}: {message}"
                    for message in validate_record_references(args.kind, record, inputs_by_id)
                )
        if errors:
            raise DataValidationError("\n- " + "\n- ".join(errors))
        print(f"OK: {len(records)} {args.kind} records")
        return 0
    except (OSError, json.JSONDecodeError, DataValidationError, ValueError) as exc:
        print(f"Validation failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
