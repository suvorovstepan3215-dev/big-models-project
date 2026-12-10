import json

from src.agent import run_agent
from src.baseline import run_baseline
from src.llm_client import LLMResult


_PRIVATE_LOCATION = "DO_NOT_SEND_SOURCE_LOCATION_7f19"
_CLAIM = "The certified model reaches 93.95 percent accuracy."
_PREDICTION = {
    "instance_id": "privacy_check_1",
    "verdict": "warranted",
    "confidence": 0.9,
    "predicted_eids": ["b00001"],
    "issue_tags": [],
    "rationale_short": "The supplied block states the same result.",
}


class CapturingClient:
    def __init__(self):
        self.calls = []

    def complete_json(self, system, user):
        self.calls.append({"system": system, "user": user})
        return LLMResult(
            data=dict(_PREDICTION),
            raw_content=json.dumps(_PREDICTION),
            model="test-mock",
            usage={},
        )


def _record():
    return {
        "instance_id": "privacy_check_1",
        "paper_id": "TEST_PAPER",
        "article_path": "data/papers/unused.json",
        "claim": {
            "text": _CLAIM,
            "claim_type": "numerical_result",
            "source_location": _PRIVATE_LOCATION,
        },
    }


def _paper():
    return {
        "paper_id": "TEST_PAPER",
        "blocks": [
            {
                "bid": "b00001",
                "kind": "text",
                "section": "Results",
                "page": 1,
                "text": "The certified model reaches 93.95 percent accuracy.",
            },
            {
                "bid": "b00002",
                "kind": "text",
                "section": "Method",
                "page": 2,
                "text": "A separate training detail unrelated to the query.",
            },
        ],
    }


def test_baseline_request_excludes_human_source_location():
    client = CapturingClient()
    run_baseline(_record(), _paper(), client)
    call = client.calls[0]
    payload = json.loads(call["user"])
    assert payload["claim"] == _CLAIM
    assert "source_location" not in call["user"]
    assert _PRIVATE_LOCATION not in call["user"]
    assert _PRIVATE_LOCATION not in call["system"]
    assert "b00002" in payload["article_blocks"]


def test_agent_verification_and_self_check_exclude_human_source_location():
    client = CapturingClient()
    run_agent(_record(), _paper(), client, top_k=2)
    assert len(client.calls) == 2
    for call in client.calls:
        payload = json.loads(call["user"])
        assert payload["claim"] == _CLAIM
        assert "source_location" not in call["user"]
        assert _PRIVATE_LOCATION not in call["user"]
        assert _PRIVATE_LOCATION not in call["system"]
