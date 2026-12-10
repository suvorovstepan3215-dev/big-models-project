import pytest

from src.llm_client import LLMClientError, parse_json_object
from src.validation import validate_instance


def test_parse_json_object_accepts_plain_and_fenced_json():
    assert parse_json_object('{"verdict":"warranted"}') == {"verdict": "warranted"}
    assert parse_json_object('```json\n{"verdict":"warranted"}\n```') == {"verdict": "warranted"}


def test_parse_json_object_rejects_non_object():
    with pytest.raises(LLMClientError):
        parse_json_object('[1, 2]')
    with pytest.raises(LLMClientError):
        parse_json_object('no structured output')


def test_input_schema_rejects_preselected_evidence_pack():
    record = {
        "instance_id": "example_1",
        "paper_id": "P1",
        "article_path": "data/papers/P1.json",
        "claim": {"text": "A real claim", "source_location": "Abstract, page 1"},
        "evidence_pack": [],
    }
    errors = validate_instance("input", record)
    assert errors
    assert any("additional properties" in error.casefold() or "evidence_pack" in error for error in errors)


def test_prediction_schema_uses_four_required_labels():
    prediction = {
        "instance_id": "x",
        "verdict": "abstain",
        "confidence": 0.3,
        "predicted_eids": [],
        "issue_tags": [],
        "rationale_short": "Technical call failed.",
    }
    errors = validate_instance("prediction", prediction)
    assert errors
    assert any("abstain" in error for error in errors)
