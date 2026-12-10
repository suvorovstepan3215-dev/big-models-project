#!/usr/bin/env python3
"""Prepare the two course-pool papers as stable, structured full-text blocks.

Each source PDF is pinned by its Git blob SHA and SHA-256. The project also
tracks the original PDFs under data/papers/source/, so regeneration works
offline; if a local copy is missing, the script can retrieve the pinned blob
through api.github.com. Extracted text is the model input. Figures without a
text layer still require human review against the source PDF.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
PAPERS: dict[str, dict[str, Any]] = {
    "CTBENCH_2025": {
        "pool_number": 3,
        "pool_priority": "P1",
        "pool_source_url": "https://docs.google.com/spreadsheets/d/1wZ6Q3-pDKXVAfmEyQ-QRANzLvHAuafJGuNlCPaq-bO4/edit?usp=sharing",
        "title": "CTBench: A Library and Benchmark for Certified Training",
        "authors": ["Yuhao Mao", "Stefan Balauca", "Martin Vechev"],
        "year": 2025,
        "venue": "Proceedings of the 42nd International Conference on Machine Learning, PMLR 267, 2025, pp. 42984-43010",
        "source_url": "https://proceedings.mlr.press/v267/mao25a.html",
        "pdf_url": "https://raw.githubusercontent.com/mlresearch/v267/main/assets/mao25a/mao25a.pdf",
        "license": "CC BY 4.0",
        "license_url": "https://proceedings.mlr.press/pmlr-license-agreement.html",
        "repo": "mlresearch/v267",
        "path": "assets/mao25a/mao25a.pdf",
        "blob_sha": "103492244f4e1253d75e4dadfa6b06f2e96b0544",
        "expected_pdf_sha256": "039fb5f4ef4943a32c17b5182acbe3d5065450b3539f80e8f25e95dcb6cdabca",
        "local_pdf": "data/papers/source/CTBENCH_2025.pdf",
    },
    "OODROBUSTBENCH_2024": {
        "pool_number": 4,
        "pool_priority": "P1",
        "pool_source_url": "https://docs.google.com/spreadsheets/d/1wZ6Q3-pDKXVAfmEyQ-QRANzLvHAuafJGuNlCPaq-bO4/edit?usp=sharing",
        "title": "OODRobustBench: a Benchmark and Large-Scale Analysis of Adversarial Robustness under Distribution Shift",
        "authors": ["Lin Li", "Yifei Wang", "Chawin Sitawarin", "Michael W. Spratling"],
        "year": 2024,
        "venue": "Proceedings of the 41st International Conference on Machine Learning, PMLR 235, 2024, pp. 28830-28869",
        "source_url": "https://proceedings.mlr.press/v235/li24bp.html",
        "pdf_url": "https://raw.githubusercontent.com/mlresearch/v235/main/assets/li24bp/li24bp.pdf",
        "license": "CC BY 4.0",
        "license_url": "https://proceedings.mlr.press/pmlr-license-agreement.html",
        "repo": "mlresearch/v235",
        "path": "assets/li24bp/li24bp.pdf",
        "blob_sha": "2dd528da5843b2a574fab8fe7c56c361ee08674e",
        "expected_pdf_sha256": "e4ccdd3977243cc331e37aafbf7283b7cae189bc028cbc9e8ac12eab03d8258b",
        "local_pdf": "data/papers/source/OODROBUSTBENCH_2024.pdf",
    },
}

_NUMBERED_HEADING_RE = re.compile(r"^(?:\d+(?:\.\d+)*\.?|[A-Z])\s+\S")
_CAPTION_RE = re.compile(r"^(Table|Figure)\s+([\d.]+)\b", re.IGNORECASE)


def _api_json(url: str) -> dict[str, Any]:
    request = urllib.request.Request(
        url,
        headers={"Accept": "application/vnd.github+json", "User-Agent": "sciaudit-student/1.0"},
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        body = exc.read(1000).decode("utf-8", "replace")
        raise RuntimeError(f"GitHub API request failed ({exc.code}): {body}") from exc


def _verify_pdf(pdf_bytes: bytes, meta: dict[str, Any], label: str) -> bytes:
    if not pdf_bytes.startswith(b"%PDF"):
        raise RuntimeError(f"{label} is not a PDF")
    actual = hashlib.sha256(pdf_bytes).hexdigest()
    expected = meta["expected_pdf_sha256"]
    if actual != expected:
        raise RuntimeError(f"PDF checksum mismatch for {label}: expected {expected}, got {actual}")
    return pdf_bytes


def fetch_pinned_pdf(meta: dict[str, Any]) -> bytes:
    """Download one exact PMLR PDF snapshot from its pinned Git blob."""
    url = f"https://api.github.com/repos/{meta['repo']}/git/blobs/{meta['blob_sha']}"
    blob = _api_json(url)
    if blob.get("sha") != meta["blob_sha"]:
        raise RuntimeError(f"Unexpected Git blob SHA for {meta['repo']}/{meta['path']}")
    if blob.get("encoding") != "base64" or not blob.get("content"):
        raise RuntimeError(f"GitHub did not return a base64 blob for {meta['path']}")
    return _verify_pdf(base64.b64decode(blob["content"]), meta, meta["path"])


def _clean_text(text: str) -> str:
    text = text.replace("\x00", "").replace("\u00ad", "")
    text = text.replace("\r", "\n")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines()]
    # Join words broken only by a PDF line-wrap hyphen; retain real hyphens.
    joined: list[str] = []
    for line in lines:
        if not line:
            if joined and joined[-1] != "":
                joined.append("")
            continue
        if joined and joined[-1] and joined[-1].endswith("-") and line[:1].islower():
            joined[-1] = joined[-1][:-1] + line
        else:
            joined.append(line)
    return "\n".join(joined).strip()


def _classify(text: str, page_number: int, block_index_on_page: int) -> tuple[str, str | None]:
    first = text.splitlines()[0].strip() if text else ""
    caption = _CAPTION_RE.match(first)
    if caption:
        return "caption", f"{caption.group(1).title()} {caption.group(2)}"
    if first in {"Abstract", "Contents", "References", "Acknowledgments", "Acknowledgements"}:
        return "heading", None
    if len(text) <= 220 and _NUMBERED_HEADING_RE.match(first):
        return "heading", None
    if page_number == 1 and block_index_on_page < 2:
        return "heading", None
    numeric_tokens = len(re.findall(r"(?<!\w)(?:\d+(?:\.\d+)?%?|\d+[TBM])", text))
    table_markers = re.search(
        r"\b(?:Dataset|Method|Benchmark|Training Method|Certified Accuracy|ID|OOD|FLOPs)\b",
        text,
        re.I,
    )
    if text.count("|") >= 2 or (numeric_tokens >= 10 and len(text) < 4500 and ("\n" in text or table_markers)):
        return "table", None
    return "text", None


def build_paper(pdf_bytes: bytes, paper_id: str, meta: dict[str, Any]) -> dict[str, Any]:
    try:
        import pymupdf
    except ImportError as exc:
        raise RuntimeError("Install dependencies with: python -m pip install -r requirements.txt") from exc

    document = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    blocks: list[dict[str, Any]] = []
    current_section = "Front matter"
    for page_number, page in enumerate(document, start=1):
        page_blocks = page.get_text("blocks", sort=True)
        for block_index_on_page, item in enumerate(page_blocks):
            if len(item) < 5 or (len(item) > 6 and item[6] != 0):
                continue
            text = _clean_text(str(item[4]))
            if not text or re.fullmatch(r"\d{1,3}", text):
                continue
            kind, label = _classify(text, page_number, block_index_on_page)
            if current_section == "Abstract" and kind == "table":
                kind = "text"
            if kind == "heading":
                current_section = text.replace("\n", " ")
            block: dict[str, Any] = {
                "bid": f"b{len(blocks) + 1:05d}",
                "kind": kind,
                "section": current_section,
                "page": page_number,
                "text": text,
            }
            if label:
                block["label"] = label
            blocks.append(block)
    document.close()
    return {
        "paper_id": paper_id,
        "title": meta["title"],
        "source": {
            "url": meta["source_url"],
            "authors": meta["authors"],
            "year": meta["year"],
            "venue": meta["venue"],
            "pool_number": meta["pool_number"],
            "pool_priority": meta["pool_priority"],
            "pool_source_url": meta["pool_source_url"],
            "license": meta["license"],
            "license_url": meta["license_url"],
        },
        "blocks": blocks,
    }


def prepare(paper_id: str, pdf_path: Path | None = None, out_path: Path | None = None) -> Path:
    if paper_id not in PAPERS:
        raise ValueError(f"Unknown paper_id {paper_id!r}; choose from {', '.join(PAPERS)}")
    meta = PAPERS[paper_id]
    if pdf_path is None:
        local_pdf = ROOT / meta["local_pdf"]
        if local_pdf.is_file():
            pdf_bytes = _verify_pdf(local_pdf.read_bytes(), meta, str(local_pdf.relative_to(ROOT)))
        else:
            pdf_bytes = fetch_pinned_pdf(meta)
    else:
        pdf_bytes = _verify_pdf(pdf_path.read_bytes(), meta, str(pdf_path))
    paper = build_paper(pdf_bytes, paper_id, meta)
    out_path = out_path or ROOT / "data" / "papers" / f"{paper_id}.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(paper, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return out_path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--paper-id",
        choices=sorted(PAPERS),
        action="append",
        help="Repeat to select both; defaults to both papers",
    )
    parser.add_argument("--pdf", type=Path, help="Use an exact, checksum-verified source PDF for one --paper-id")
    parser.add_argument("--out-dir", type=Path, default=ROOT / "data" / "papers")
    args = parser.parse_args()
    selected = args.paper_id or sorted(PAPERS)
    if args.pdf and len(selected) != 1:
        parser.error("--pdf can be used only with exactly one --paper-id")
    try:
        for paper_id in selected:
            path = prepare(
                paper_id,
                pdf_path=args.pdf,
                out_path=args.out_dir / f"{paper_id}.json",
            )
            data = json.loads(path.read_text(encoding="utf-8"))
            try:
                display_path = path.relative_to(ROOT)
            except ValueError:
                display_path = path
            print(f"#{PAPERS[paper_id]['pool_number']} {paper_id}: {len(data['blocks'])} blocks -> {display_path}")
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
