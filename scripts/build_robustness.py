#!/usr/bin/env python3
"""Build the robustness inputs and manifest from human-checked paraphrases.

Two semantics-preserving transformations are generated for every selected
claim:

* ``claim_paraphrase`` - substitutes the claim wording with a human-checked
  paraphrase; the article is unchanged;
* ``article_format`` - creates a separate copy of the full paper in which only
  neutral formatting changes: prose is re-flowed at a different line width and
  table fragments are joined with explicit column separators.  No word, number,
  condition or ``bid`` changes; the script asserts identical token sequences
  block by block.

The manifest records who independently confirmed the semantic equivalence.
Predictions are produced later by ``run.py`` on ``data/robustness/inputs.jsonl``.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.retrieval import tokenize  # noqa: E402
from src.validation import read_jsonl  # noqa: E402

LINE_WIDTH = 88
SELECTED_PAPERS = {"CTBENCH_2025": "data/robustness/papers/CTBENCH_2025_format.json",
                   "OODROBUSTBENCH_2024": "data/robustness/papers/OODROBUSTBENCH_2024_format.json"}


def reformat_text(text: str, kind: str) -> str:
    words = text.split()
    if kind == "table":
        # Same token order, explicit row/column separators instead of newlines.
        return " | ".join(words)
    if kind == "text":
        lines: list[str] = []
        current: list[str] = []
        length = 0
        for word in words:
            if current and length + len(word) + 1 > LINE_WIDTH:
                lines.append(" ".join(current))
                current, length = [], 0
            current.append(word)
            length += len(word) + (1 if length else 0)
        if current:
            lines.append(" ".join(current))
        return "\n".join(lines)
    return " ".join(words)


def build_format_variant(paper: dict, destination: Path) -> dict:
    blocks = []
    for block in paper["blocks"]:
        reformatted = reformat_text(block["text"], block.get("kind", "text"))
        if tokenize(reformatted) != tokenize(block["text"]):
            raise ValueError(f"formatting changed tokens in {paper['paper_id']}/{block['bid']}")
        variant = dict(block)
        variant["text"] = reformatted
        blocks.append(variant)
    variant_paper = {key: paper[key] for key in ("paper_id", "title", "source", "blocks") if key in paper}
    variant_paper["blocks"] = blocks
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(variant_paper, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return variant_paper


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", default="data/submission/inputs.jsonl")
    parser.add_argument("--paraphrases", default="data/robustness/claim_paraphrases.jsonl")
    parser.add_argument("--out-dir", default="data/robustness")
    args = parser.parse_args()

    inputs = read_jsonl(args.inputs)
    paraphrases = read_jsonl(args.paraphrases)
    paraphrase_by_source = {record["source_instance_id"]: record for record in paraphrases}
    missing = {record["instance_id"] for record in inputs} - set(paraphrase_by_source)
    if missing:
        raise ValueError(f"missing paraphrases for: {sorted(missing)}")

    out_dir = (ROOT / args.out_dir).resolve()
    paper_variants: dict[str, str] = {}
    for paper_id, relative in SELECTED_PAPERS.items():
        source = next(record for record in inputs if record["paper_id"] == paper_id)
        paper = json.loads((ROOT / source["article_path"]).read_text(encoding="utf-8"))
        build_format_variant(paper, (ROOT / relative).resolve())
        paper_variants[paper_id] = relative
        print(f"format variant written: {relative}")

    variant_inputs: list[dict] = []
    manifest: list[dict] = []
    for record in inputs:
        source_id = record["instance_id"]
        paper_id = record["paper_id"]
        paraphrase = paraphrase_by_source[source_id]
        variant_inputs.append({
            "instance_id": f"{source_id}_paraphrase",
            "paper_id": paper_id,
            "article_path": record["article_path"],
            "claim": {
                "text": paraphrase["paraphrase"],
                "claim_type": record["claim"].get("claim_type", "other"),
            },
        })
        manifest.append({
            "source_instance_id": source_id,
            "variant_instance_id": f"{source_id}_paraphrase",
            "transformation": "claim_paraphrase",
            "semantic_equivalence_checked": True,
            "checked_by": paraphrase["checked_by"],
            "note": paraphrase["note"],
        })
        variant_inputs.append({
            "instance_id": f"{source_id}_format",
            "paper_id": paper_id,
            "article_path": paper_variants[paper_id],
            "claim": {
                "text": record["claim"]["text"],
                "claim_type": record["claim"].get("claim_type", "other"),
            },
        })
        manifest.append({
            "source_instance_id": source_id,
            "variant_instance_id": f"{source_id}_format",
            "transformation": "article_format",
            "semantic_equivalence_checked": True,
            "checked_by": paraphrase["checked_by"],
            "note": "Neutral formatting only: re-flowed line breaks and explicit table separators; "
                    "token sequences, numbers, conditions and bid values are unchanged (verified by scripts/build_robustness.py).",
        })

    out_dir.mkdir(parents=True, exist_ok=True)
    for name, records in (("inputs.jsonl", variant_inputs), ("manifest.jsonl", manifest)):
        path = out_dir / name
        with path.open("w", encoding="utf-8") as handle:
            for record in records:
                handle.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
        print(f"wrote {path.relative_to(ROOT)} ({len(records)} records)")
    print(f"source claims: {len(inputs)}; variants: {len(variant_inputs)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
