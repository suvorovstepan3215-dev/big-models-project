import json
from collections import Counter
from pathlib import Path

from src.paper_loader import block_index, load_paper
from src.validation import read_jsonl, validate_instance

ROOT = Path(__file__).resolve().parents[1]
EXPECTED_PAPERS = {
    "CTBENCH_2025": {"pool_number": 3, "pages": 27},
    "OODROBUSTBENCH_2024": {"pool_number": 4, "pages": 40},
}


def test_both_pool_papers_match_schema_and_have_unique_bids():
    for paper_id, expected in EXPECTED_PAPERS.items():
        paper = load_paper(f"data/papers/{paper_id}.json", paper_id)
        assert validate_instance("paper", paper) == []
        bids = list(block_index(paper))
        assert bids
        assert len(bids) == len(set(bids))
        pages = {block["page"] for block in paper["blocks"]}
        assert pages == set(range(1, expected["pages"] + 1))
        assert paper["source"]["pool_number"] == expected["pool_number"]


def test_prepared_inputs_are_valid_and_each_selected_paper_has_six_claims():
    records = read_jsonl("data/submission/inputs.jsonl")
    assert len(records) == 12
    assert len({record["instance_id"] for record in records}) == len(records)
    counts = Counter(record["paper_id"] for record in records)
    assert counts == {"CTBENCH_2025": 6, "OODROBUSTBENCH_2024": 6}
    for record in records:
        assert validate_instance("input", record) == []
        assert record["claim"].get("source_location")
        article_path = ROOT / record["article_path"]
        paper = json.loads(article_path.read_text(encoding="utf-8"))
        assert paper["paper_id"] == record["paper_id"]


def test_sources_record_pool_numbers_and_checked_licenses():
    sources = read_jsonl("data/submission/paper_sources.jsonl")
    by_id = {source["paper_id"]: source for source in sources}
    assert {paper_id: source["pool_number"] for paper_id, source in by_id.items()} == {
        "CTBENCH_2025": 3,
        "OODROBUSTBENCH_2024": 4,
    }
    assert all(source["license"] == "CC BY 4.0" for source in sources)
    assert all(source["source_pdf_sha256"] for source in sources)
    assert all(source["pool_source_url"].startswith("https://docs.google.com/") for source in sources)


def test_legacy_track_a_record_is_not_valid_as_new_project_input():
    legacy_path = ROOT / "LIBERO_Plus_track_a_inputs (1).jsonl"
    record = json.loads(legacy_path.read_text(encoding="utf-8").splitlines()[0])
    errors = validate_instance("input", record)
    assert errors
    assert any("additional properties" in error or "evidence_pack" in error for error in errors)
