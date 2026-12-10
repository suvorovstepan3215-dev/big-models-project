"""Loading and integrity checks for structured full-paper JSON files."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]


class PaperLoadError(ValueError):
    pass


def resolve_project_path(path: str | Path) -> Path:
    candidate = Path(path)
    if not candidate.is_absolute():
        candidate = PROJECT_ROOT / candidate
    resolved = candidate.resolve()
    root = PROJECT_ROOT.resolve()
    if resolved != root and root not in resolved.parents:
        raise PaperLoadError(f"Path escapes the project root: {path}")
    return resolved


def load_paper(path: str | Path, expected_paper_id: str | None = None) -> dict[str, Any]:
    resolved = resolve_project_path(path)
    try:
        paper = json.loads(resolved.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise PaperLoadError(f"Article file not found: {resolved.relative_to(PROJECT_ROOT)}") from exc
    except json.JSONDecodeError as exc:
        raise PaperLoadError(f"Invalid paper JSON at {resolved}:{exc.lineno}:{exc.colno}: {exc.msg}") from exc
    if not isinstance(paper, dict):
        raise PaperLoadError(f"Paper JSON must be an object: {resolved}")
    if expected_paper_id and paper.get("paper_id") != expected_paper_id:
        raise PaperLoadError(
            f"paper_id mismatch in {resolved}: expected {expected_paper_id!r}, got {paper.get('paper_id')!r}"
        )
    blocks = paper.get("blocks")
    if not isinstance(blocks, list) or not blocks:
        raise PaperLoadError(f"Paper must contain a non-empty blocks array: {resolved}")
    bids: list[str] = []
    for index, block in enumerate(blocks, start=1):
        if not isinstance(block, dict):
            raise PaperLoadError(f"Block {index} is not an object in {resolved}")
        bid = block.get("bid")
        text = block.get("text")
        if not isinstance(bid, str) or not bid:
            raise PaperLoadError(f"Block {index} has no non-empty bid in {resolved}")
        if not isinstance(text, str) or not text.strip():
            raise PaperLoadError(f"Block {bid} has no non-empty text in {resolved}")
        bids.append(bid)
    if len(bids) != len(set(bids)):
        raise PaperLoadError(f"Duplicate bid values in {resolved}")
    return paper


def block_index(paper: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {block["bid"]: block for block in paper["blocks"]}
