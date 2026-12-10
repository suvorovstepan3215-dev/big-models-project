"""Deterministic evidence retrieval over every block in a paper.

The retrieval stage is deliberately independent of any human annotation: it
only sees the claim text and the structured full paper.  It combines

1. BM25 over all blocks (lexical ranking),
2. a structural pass over table captions, and
3. table-region reconstruction, because text extraction splits wide tables
   into many small blocks whose rows are useless without the caption,
   header and sibling rows.

Table-region expansion is deterministic and explainable: a table caption
block opens a region that runs until the next heading, caption or section
title; the region keeps table blocks and short row fragments (the extraction
splits a row across several blocks) and skips long prose blocks that are
interleaved by the two-column PDF layout.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Iterable

_TOKEN_RE = re.compile(r"\d+(?:[.,]\d+)?(?:%|[A-Za-z]+)?|[^\W_]+(?:[-'’][^\W_]+)*", re.UNICODE)
_TABLE_CAPTION_RE = re.compile(r"^Table\s+(\d+)\s*[:.]", re.IGNORECASE)
_ANY_CAPTION_RE = re.compile(r"^(?:Table|Figure)\s+(\d+)\s*[:.]", re.IGNORECASE)
_SECTION_TITLE_RE = re.compile(
    r"^(?:[A-Z]\.\d*\.?\s|[A-Z]\.\s|Appendix\b|\d+(?:\.\d+)*\.\s+\S)"
)

# Short blocks that are row/column fragments of a split table.
_TABLE_FRAGMENT_MAX_CHARS = 260


def tokenize(text: str) -> list[str]:
    return [token.casefold() for token in _TOKEN_RE.findall(text)]


@dataclass(frozen=True)
class RetrievalHit:
    block: dict[str, Any]
    score: float


class BM25Retriever:
    """Small, dependency-free BM25 implementation with deterministic tie-breaking."""

    def __init__(self, blocks: Iterable[dict[str, Any]], k1: float = 1.5, b: float = 0.75):
        self.blocks = list(blocks)
        self.k1 = k1
        self.b = b
        self.documents = [tokenize(f"{block.get('section', '')} {block.get('label', '')} {block['text']}") for block in self.blocks]
        self.lengths = [len(tokens) for tokens in self.documents]
        self.avg_length = sum(self.lengths) / max(1, len(self.lengths))
        self.term_frequencies = [Counter(tokens) for tokens in self.documents]
        document_frequency: Counter[str] = Counter()
        for tokens in self.documents:
            document_frequency.update(set(tokens))
        count = max(1, len(self.documents))
        self.idf = {
            term: math.log(1.0 + (count - df + 0.5) / (df + 0.5))
            for term, df in document_frequency.items()
        }

    def search(self, query: str, top_k: int = 12) -> list[RetrievalHit]:
        if top_k < 1:
            raise ValueError("top_k must be at least 1")
        query_terms = tokenize(query)
        if not query_terms:
            return []
        query_counts = Counter(query_terms)
        hits: list[RetrievalHit] = []
        for index, (block, frequencies) in enumerate(zip(self.blocks, self.term_frequencies)):
            length = self.lengths[index]
            score = 0.0
            for term, query_count in query_counts.items():
                frequency = frequencies.get(term, 0)
                if not frequency:
                    continue
                idf = self.idf.get(term, 0.0)
                denominator = frequency + self.k1 * (1.0 - self.b + self.b * length / max(1.0, self.avg_length))
                score += query_count * idf * frequency * (self.k1 + 1.0) / denominator
            if score > 0:
                hits.append(RetrievalHit(block=block, score=score))
        hits.sort(key=lambda hit: (-hit.score, hit.block["bid"]))
        return hits[:top_k]


def _looks_like_section_title(text: str) -> bool:
    stripped = text.strip()
    return bool(_SECTION_TITLE_RE.match(stripped)) and len(stripped) <= 120


@dataclass(frozen=True)
class TableRegion:
    label: str
    caption_bid: str
    block_indices: tuple[int, ...] = field(default_factory=tuple)


def find_table_regions(blocks: list[dict[str, Any]]) -> list[TableRegion]:
    """Reconstruct table regions from Table captions and their fragments.

    The extraction keeps PDF text spans as separate blocks; a wide table is
    therefore stored as a caption plus many short number fragments.  This
    function groups the caption with the following row fragments so that a
    retrieved caption can be expanded into the complete table.
    """
    regions: list[TableRegion] = []
    seen_labels: set[str] = set()
    total = len(blocks)
    for index, block in enumerate(blocks):
        text = block.get("text", "").strip()
        match = _TABLE_CAPTION_RE.match(text)
        if not match:
            continue
        label = f"Table {match.group(1)}"
        if label in seen_labels:
            continue
        seen_labels.add(label)
        indices = [index]
        cursor = index + 1
        while cursor < total:
            candidate = blocks[cursor]
            candidate_text = candidate.get("text", "").strip()
            if candidate.get("kind") == "heading":
                break
            if _ANY_CAPTION_RE.match(candidate_text):
                break
            if _looks_like_section_title(candidate_text):
                break
            if candidate.get("kind") == "table" or len(candidate_text) < _TABLE_FRAGMENT_MAX_CHARS:
                indices.append(cursor)
            cursor += 1
        regions.append(TableRegion(label=label, caption_bid=block["bid"], block_indices=tuple(indices)))
    return regions


@dataclass
class EvidenceCandidates:
    blocks: list[dict[str, Any]]
    audit: dict[str, Any]


def _select_with_limits(ordered_bids: list[str], blocks_by_bid: dict[str, dict[str, Any]],
                        max_blocks: int, max_chars: int) -> list[dict[str, Any]]:
    selected: list[dict[str, Any]] = []
    total_chars = 0
    for bid in ordered_bids:
        block = blocks_by_bid[bid]
        if len(selected) >= max_blocks:
            break
        if selected and total_chars + len(block["text"]) > max_chars:
            break
        selected.append(block)
        total_chars += len(block["text"])
    return selected


def retrieve_evidence(
    blocks: list[dict[str, Any]],
    claim: str,
    top_k: int = 12,
    caption_top_k: int = 2,
    max_blocks: int = 70,
    max_chars: int = 30000,
    expand_tables: bool = True,
) -> EvidenceCandidates:
    """Rank candidate evidence blocks for one claim.

    ``expand_tables=False`` yields the simple BM25 baseline used for the
    retrieval ablation: exactly the top-k lexical hits, no structural pass.
    """
    if top_k < 1:
        raise ValueError("top_k must be at least 1")
    blocks_by_bid = {block["bid"]: block for block in blocks}
    retriever = BM25Retriever(blocks)
    hits = retriever.search(claim, top_k=top_k)
    ordered = [hit.block["bid"] for hit in hits]
    seen = set(ordered)

    caption_hits: list[RetrievalHit] = []
    expanded_regions: list[TableRegion] = []
    caption_audit: list[dict[str, Any]] = []
    region_audit: list[dict[str, Any]] = []
    if expand_tables:
        captions = [block for block in blocks if _TABLE_CAPTION_RE.match(block.get("text", "").strip())]
        if captions:
            caption_hits = BM25Retriever(captions).search(claim, top_k=caption_top_k)
        regions = {region.label: region for region in find_table_regions(blocks)}
        caption_audit = [
            {"bid": hit.block["bid"], "label": hit.block.get("label"), "score": round(hit.score, 6)}
            for hit in caption_hits
        ]
        for hit in caption_hits:
            match = _TABLE_CAPTION_RE.match(hit.block.get("text", "").strip())
            if not match:
                continue
            label = f"Table {match.group(1)}"
            region = regions.get(label)
            if region is None:
                continue
            expanded_regions.append(region)
            region_audit.append({
                "label": label,
                "caption_bid": region.caption_bid,
                "block_count": len(region.block_indices),
            })
            if region.caption_bid not in seen:
                seen.add(region.caption_bid)
                ordered.append(region.caption_bid)
            for index in region.block_indices:
                bid = blocks[index]["bid"]
                if bid not in seen:
                    seen.add(bid)
                    ordered.append(bid)

    selected = _select_with_limits(ordered, blocks_by_bid, max_blocks=max_blocks, max_chars=max_chars)
    selected_bids = {block["bid"] for block in selected}
    audit = {
        "claim": claim,
        "top_k": top_k,
        "expanded_tables": expand_tables,
        "bm25_hits": [
            {"bid": hit.block["bid"], "score": round(hit.score, 6), "page": hit.block.get("page"),
             "section": hit.block.get("section"), "kind": hit.block.get("kind")}
            for hit in hits
        ],
        "table_caption_hits": caption_audit,
        "expanded_regions": region_audit,
        "candidate_count": len(selected),
        "candidate_chars": sum(len(block["text"]) for block in selected),
        "candidate_bids": [block["bid"] for block in selected],
        "caption_blocks_used": [
            hit.block["bid"] for hit in caption_hits if hit.block["bid"] in selected_bids
        ],
    }
    return EvidenceCandidates(blocks=selected, audit=audit)


def format_blocks_for_prompt(blocks: Iterable[dict[str, Any]]) -> str:
    lines: list[str] = []
    for block in blocks:
        location = ", ".join(
            str(value) for value in (block.get("section"), f"PDF p. {block.get('page')}" if block.get("page") else None)
            if value
        )
        header = f"[{block['bid']} | {block.get('kind', 'text')} | {location}]"
        if block.get("label"):
            header += f" [{block['label']}]"
        lines.append(f"{header}\n{block['text']}")
    return "\n\n".join(lines)
