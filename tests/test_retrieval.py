import json

import pytest

from src.llm_client import LLMClientError, complete_json_checked
from src.retrieval import (
    BM25Retriever,
    find_table_regions,
    format_blocks_for_prompt,
    retrieve_evidence,
    tokenize,
)
from src.validation import validate_instance, validate_prediction


def test_tokenizer_keeps_benchmark_counts_and_percentages():
    tokens = tokenize("OODRobustBench evaluates 60.7K samples and reports 35.34% accuracy.")
    assert "oodrobustbench" in tokens
    assert "60.7k" in tokens
    assert "35.34%" in tokens


def test_bm25_returns_relevant_blocks_and_stable_order():
    blocks = [
        {"bid": "b00002", "section": "Results", "text": "The model uses 21B active parameters."},
        {"bid": "b00001", "section": "Abstract", "text": "The context window is 128K tokens."},
        {"bid": "b00003", "section": "Methods", "text": "Training used a multi-source corpus."},
    ]
    retriever = BM25Retriever(blocks)
    hits = retriever.search("active parameters 21B", top_k=2)
    assert hits
    assert hits[0].block["bid"] == "b00002"
    assert hits[0].score > 0
    assert len({hit.block["bid"] for hit in hits}) == len(hits)


def test_bm25_empty_query_returns_no_candidates():
    retriever = BM25Retriever([{"bid": "b1", "text": "some text"}])
    assert retriever.search("", top_k=4) == []


def _table_paper():
    return [
        {"bid": "b00001", "kind": "text", "page": 1, "section": "Results",
         "text": "The experiment reports the certified accuracy of each method."},
        {"bid": "b00002", "kind": "caption", "page": 1, "section": "Results", "label": "Table 1",
         "text": "Table 1: Certified accuracy of IBP and TAPS on MNIST epsilon 0.3."},
        {"bid": "b00003", "kind": "text", "page": 1, "section": "Results",
         "text": "Method\nCertified [%]\nIBP\n93.80\nTAPS\n93.95"},
        {"bid": "b00004", "kind": "heading", "page": 1, "section": "Discussion",
         "text": "5. Discussion"},
        {"bid": "b00005", "kind": "text", "page": 1, "section": "Discussion",
         "text": "We conclude that the results are stable across seeds."},
    ]


def test_find_table_regions_groups_caption_and_row_fragments():
    regions = find_table_regions(_table_paper())
    assert len(regions) == 1
    region = regions[0]
    assert region.label == "Table 1"
    assert region.caption_bid == "b00002"
    assert [block_index for block_index in region.block_indices] == [1, 2]


def test_table_expansion_adds_caption_and_rows_for_table_claim():
    blocks = _table_paper()
    claim = "Table 1 reports TAPS certified accuracy of 93.95 on MNIST epsilon 0.3."
    candidates = retrieve_evidence(blocks, claim, top_k=1, caption_top_k=1, expand_tables=True)
    bids = [block["bid"] for block in candidates.blocks]
    assert "b00002" in bids
    assert "b00003" in bids
    assert candidates.audit["expanded_regions"][0]["label"] == "Table 1"
    assert candidates.audit["candidate_count"] == len(candidates.blocks)


def test_simple_retrieval_has_no_table_expansion():
    blocks = _table_paper()
    claim = "Table 1 reports TAPS certified accuracy of 93.95 on MNIST epsilon 0.3."
    candidates = retrieve_evidence(blocks, claim, top_k=3, expand_tables=False)
    assert candidates.audit["expanded_regions"] == []
    assert candidates.audit["table_caption_hits"] == []


def test_format_blocks_for_prompt_exposes_bid_and_location():
    text = format_blocks_for_prompt([{"bid": "b00007", "kind": "table", "section": "Results",
                                      "page": 5, "label": "Table 2", "text": "452 | 0"}])
    assert "b00007" in text
    assert "Table 2" in text
    assert "452 | 0" in text


class _StaticClient:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def complete_json(self, system, user):
        from src.llm_client import LLMResult
        self.calls.append({"system": system, "user": user})
        data = self.responses.pop(0)
        return LLMResult(data=data, raw_content=json.dumps(data), model="static", usage={})


def _valid_prediction(instance_id="x"):
    return {
        "instance_id": instance_id,
        "verdict": "warranted",
        "confidence": 0.9,
        "predicted_eids": ["b00001"],
        "issue_tags": [],
        "rationale_short": "The block reports the value.",
    }


def test_complete_json_checked_retries_a_format_error_once():
    broken = dict(_valid_prediction(), verdict="supported")
    client = _StaticClient([broken, _valid_prediction()])
    result, attempts = complete_json_checked(
        client, "system", "user", validate=validate_prediction("x"), max_retries=1
    )
    assert result.data["verdict"] == "warranted"
    assert len(attempts) == 1
    assert len(client.calls) == 2
    assert "FORMAT REPAIR" in client.calls[1]["user"]


def test_complete_json_checked_raises_after_retry_budget():
    broken = dict(_valid_prediction(), verdict="supported")
    client = _StaticClient([broken, broken])
    with pytest.raises(LLMClientError):
        complete_json_checked(client, "system", "user", validate=validate_prediction("x"), max_retries=1)


def test_prediction_validator_rejects_wrong_instance_id():
    errors = validate_prediction("expected")(_valid_prediction("other"))
    assert any("instance_id" in error for error in errors)
    assert validate_instance("prediction", _valid_prediction()) == []
