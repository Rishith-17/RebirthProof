"""Optional Amazon Bedrock assistance (AWS Strands when installed, else boto3 Converse).

Deterministic analysis always runs first; AI output is advisory, schema-validated, cached by
(source hash, model, prompt version) and never executed or merged into generated code.
"""
from __future__ import annotations

import hashlib
import json
import time
from typing import Callable

from pydantic import BaseModel, Field, ValidationError

from . import config, db


class RuleExplanation(BaseModel):
    rule_id: str = Field(pattern=r"^BR-\d{3}$")
    summary: str = Field(max_length=400)
    business_term: str = Field(max_length=80)
    risk_note: str = Field(max_length=300)


class RuleExplanations(BaseModel):
    explanations: list[RuleExplanation]


class AIUnavailable(RuntimeError):
    pass


def enabled() -> bool:
    return bool(config.BEDROCK_MODEL_ID)


def cache_key(source_sha: str, model: str, prompt_version: str, payload: str) -> str:
    return hashlib.sha256(f"{source_sha}|{model}|{prompt_version}|{payload}".encode()).hexdigest()


def _prompt(rules: list[dict]) -> str:
    slim = [{k: r[k] for k in ("rule_id", "category", "condition", "actions", "formula")} for r in rules]
    return ("You explain extracted COBOL business rules for reviewers. For each rule return a one-sentence "
            "business summary, a short business term, and a migration risk note. Do not invent rules.\n"
            + json.dumps(slim))


def _invoke_bedrock(prompt: str) -> dict:
    try:  # Prefer AWS Strands structured output when available
        from strands import Agent  # type: ignore
        from strands.models import BedrockModel  # type: ignore
        agent = Agent(model=BedrockModel(model_id=config.BEDROCK_MODEL_ID, region_name=config.BEDROCK_REGION))
        return agent.structured_output(RuleExplanations, prompt).model_dump()
    except ImportError:
        pass
    import boto3  # type: ignore
    client = boto3.client("bedrock-runtime", region_name=config.BEDROCK_REGION)
    tool = {"toolSpec": {"name": "record_rule_explanations", "description": "Record explanations",
                         "inputSchema": {"json": RuleExplanations.model_json_schema()}}}
    resp = client.converse(
        modelId=config.BEDROCK_MODEL_ID,
        messages=[{"role": "user", "content": [{"text": prompt}]}],
        toolConfig={"tools": [tool], "toolChoice": {"tool": {"name": "record_rule_explanations"}}},
        inferenceConfig={"maxTokens": 4000, "temperature": 0},
    )
    for block in resp["output"]["message"]["content"]:
        if "toolUse" in block:
            return block["toolUse"]["input"]
    raise ValueError("model returned no structured tool output")


class RepairSuggestion(BaseModel):
    line: int = Field(ge=1)
    replacement: str = Field(max_length=400)
    rationale: str = Field(max_length=600)


REPAIR_PROMPT_VERSION = "repair-suggest-v1"


def suggest_repair(code_sha: str, code: str, rule: dict, counterexample: dict,
                   invoke: Callable[[str], dict] | None = None) -> dict:
    """Optional fallback only. Output is schema-validated, cached, and still has to pass every test."""
    if not enabled() and invoke is None:
        raise AIUnavailable("Bedrock disabled (set RP_BEDROCK_MODEL_ID)")
    model = config.BEDROCK_MODEL_ID or "test-double"
    numbered = "\n".join(f"{i + 1}: {l}" for i, l in enumerate(code.splitlines()))
    prompt = ("A migrated program disagrees with its legacy COBOL. Return ONE line number and a full replacement "
              "line that fixes the rule; change nothing else.\nRule: " + json.dumps({k: rule.get(k) for k in
              ("rule_id", "condition", "actions")}) + "\nCounterexample: " + json.dumps(counterexample.get("diffs"))
              + "\nCode:\n" + numbered)
    key = cache_key(code_sha, model, REPAIR_PROMPT_VERSION, hashlib.sha256(prompt.encode()).hexdigest())
    hit = db.q1("SELECT response FROM ai_cache WHERE key = ?", (key,))
    if hit:
        return json.loads(hit["response"])
    invoke = invoke or _invoke_bedrock_schema(RepairSuggestion, "record_repair")
    n_lines = len(code.splitlines())
    last = None
    for attempt in range(config.AI_MAX_RETRIES):
        try:
            s = RepairSuggestion.model_validate(invoke(prompt))
            if s.line > n_lines or "\n" in s.replacement:
                raise ValueError("suggestion out of range")
            data = s.model_dump()
            with db.tx() as c:
                c.execute("INSERT OR REPLACE INTO ai_cache VALUES (?,?,?,?,?,?)",
                          (key, code_sha, model, REPAIR_PROMPT_VERSION, db.dumps(data), db.now()))
            return data
        except (ValidationError, ValueError, KeyError) as e:
            last = e
    raise AIUnavailable(f"repair suggestion invalid after {config.AI_MAX_RETRIES} attempts: {last}")


def _invoke_bedrock_schema(model_cls, tool_name):
    def invoke(prompt: str) -> dict:
        import boto3  # type: ignore
        client = boto3.client("bedrock-runtime", region_name=config.BEDROCK_REGION)
        tool = {"toolSpec": {"name": tool_name, "description": "structured output",
                             "inputSchema": {"json": model_cls.model_json_schema()}}}
        resp = client.converse(modelId=config.BEDROCK_MODEL_ID, messages=[{"role": "user", "content": [{"text": prompt}]}],
                               toolConfig={"tools": [tool], "toolChoice": {"tool": {"name": tool_name}}},
                               inferenceConfig={"maxTokens": 800, "temperature": 0})
        for block in resp["output"]["message"]["content"]:
            if "toolUse" in block:
                return block["toolUse"]["input"]
        raise ValueError("no structured output")
    return invoke


def explain_rules(source_sha: str, rules: list[dict], invoke: Callable[[str], dict] | None = None) -> dict:
    if not enabled() and invoke is None:
        raise AIUnavailable("Bedrock disabled (set RP_BEDROCK_MODEL_ID); deterministic mode active")
    model = config.BEDROCK_MODEL_ID or "test-double"
    prompt = _prompt(rules)
    key = cache_key(source_sha, model, config.AI_PROMPT_VERSION, hashlib.sha256(prompt.encode()).hexdigest())
    hit = db.q1("SELECT response FROM ai_cache WHERE key = ?", (key,))
    if hit:
        return {"cached": True, "model": model, "prompt_version": config.AI_PROMPT_VERSION, **json.loads(hit["response"])}
    invoke = invoke or _invoke_bedrock
    known = {r["rule_id"] for r in rules}
    last_err = None
    for attempt in range(config.AI_MAX_RETRIES):
        try:
            parsed = RuleExplanations.model_validate(invoke(prompt))
            if any(e.rule_id not in known for e in parsed.explanations):
                raise ValueError("model referenced unknown rule ids")
            data = {"explanations": [e.model_dump() for e in parsed.explanations], "status": "ai-suggested-unverified"}
            with db.tx() as c:
                c.execute("INSERT OR REPLACE INTO ai_cache VALUES (?,?,?,?,?,?)",
                          (key, source_sha, model, config.AI_PROMPT_VERSION, db.dumps(data), db.now()))
            return {"cached": False, "model": model, "prompt_version": config.AI_PROMPT_VERSION,
                    "attempts": attempt + 1, **data}
        except (ValidationError, ValueError, KeyError) as e:
            last_err = e
            time.sleep(min(0.2 * 2 ** attempt, 2) if invoke is _invoke_bedrock else 0)
    raise AIUnavailable(f"AI output invalid after {config.AI_MAX_RETRIES} attempts: {last_err}")
