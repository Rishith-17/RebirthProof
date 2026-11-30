"""Optional Bedrock layer: disabled by default, structured validation, bounded retries, caching."""
import pytest

from app import ai, config
from app.cobol.parser import parse_program
from app.rules import extract_rules
from conftest import COBOL_SRC

RULES = extract_rules(parse_program(COBOL_SRC), COBOL_SRC, "WHLBILL.cbl")[:2]
GOOD = {"explanations": [{"rule_id": r["rule_id"], "summary": "s", "business_term": "t", "risk_note": "r"}
                         for r in RULES]}


def test_disabled_without_model(monkeypatch):
    monkeypatch.setattr(config, "BEDROCK_MODEL_ID", "")
    assert not ai.enabled()
    with pytest.raises(ai.AIUnavailable):
        ai.explain_rules("sha", RULES)


def test_retries_then_caches():
    calls = []

    def flaky(prompt):
        calls.append(prompt)
        return {"explanations": [{"rule_id": "nope"}]} if len(calls) < 3 else GOOD

    first = ai.explain_rules("sha1", RULES, invoke=flaky)
    assert first["attempts"] == 3 and not first["cached"] and first["status"] == "ai-suggested-unverified"
    second = ai.explain_rules("sha1", RULES, invoke=flaky)
    assert second["cached"] and len(calls) == 3


def test_gives_up_after_bounded_retries():
    calls = []
    with pytest.raises(ai.AIUnavailable):
        ai.explain_rules("sha2", RULES, invoke=lambda p: calls.append(p) or {"bad": 1})
    assert len(calls) == config.AI_MAX_RETRIES


def test_rejects_hallucinated_rule_ids():
    bad = {"explanations": [{"rule_id": "BR-999", "summary": "s", "business_term": "t", "risk_note": "r"}]}
    with pytest.raises(ai.AIUnavailable):
        ai.explain_rules("sha3", RULES, invoke=lambda p: bad)
