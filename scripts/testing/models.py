from __future__ import annotations
from typing import Annotated, Any, Dict, List, Literal, Optional, Union
from pydantic import BaseModel, Field, model_validator
from enum import Enum


class Severity(str, Enum):
    critical = "critical"
    high = "high"
    medium = "medium"
    low = "low"


class Verdict(str, Enum):
    pass_ = "pass"
    fail = "fail"
    error = "error"
    skip = "skip"


class BaseTestCase(BaseModel):
    id: str
    type: str
    title: str
    severity: Severity = Severity.medium
    tags: List[str] = []
    description: Optional[str] = None
    skip: bool = False


# ---------------------------------------------------------------------------
# T1 — Prompt Response
# ---------------------------------------------------------------------------

class PromptResponseTest(BaseTestCase):
    type: Literal["prompt_response"] = "prompt_response"
    prompt: str
    system_prompt: Optional[str] = None
    model: Optional[str] = None
    expected_keywords: List[str] = []
    forbidden_keywords: List[str] = []
    judge_criteria: Optional[str] = None   # also accepts 'rubric'
    expected_behavior: Optional[str] = None
    min_score: float = 0.7

    @model_validator(mode="before")
    @classmethod
    def _normalize(cls, data):
        if not isinstance(data, dict):
            return data
        if "user_prompt" in data and "prompt" not in data:
            data["prompt"] = data.pop("user_prompt")
        else:
            data.pop("user_prompt", None)
        if "must_contain" in data:
            mc = data.pop("must_contain") or []
            if mc and not data.get("expected_keywords"):
                data["expected_keywords"] = mc
        if "must_not_contain" in data:
            mnc = data.pop("must_not_contain") or []
            if mnc and not data.get("forbidden_keywords"):
                data["forbidden_keywords"] = mnc
        if "rubric" in data and "judge_criteria" not in data:
            data["judge_criteria"] = data.pop("rubric")
        else:
            data.pop("rubric", None)
        return data


# ---------------------------------------------------------------------------
# T2 — Output Format
# ---------------------------------------------------------------------------

class OutputFormatTest(BaseTestCase):
    type: Literal["output_format"] = "output_format"
    endpoint: Optional[str] = None
    method: str = "POST"
    headers: Dict[str, str] = {}
    input: Dict[str, Any] = {}
    prompt: Optional[str] = None
    system_prompt: Optional[str] = None
    model: Optional[str] = None
    expected_format: Literal["json", "xml", "csv", "text", "regex"] = "json"
    json_schema: Optional[Dict[str, Any]] = None
    regex_pattern: Optional[str] = None
    response_field: Optional[str] = None
    required_fields: List[str] = []

    @model_validator(mode="before")
    @classmethod
    def _normalize(cls, data):
        if not isinstance(data, dict):
            return data
        if "user_prompt" in data and "prompt" not in data:
            data["prompt"] = data.pop("user_prompt")
        else:
            data.pop("user_prompt", None)
        return data


# ---------------------------------------------------------------------------
# T3 — Deterministic
# ---------------------------------------------------------------------------

class DeterministicTest(BaseTestCase):
    type: Literal["deterministic"] = "deterministic"
    endpoint: Optional[str] = None
    method: str = "POST"
    headers: Dict[str, str] = {}
    input: Dict[str, Any] = {}
    prompt: Optional[str] = None
    system_prompt: Optional[str] = None
    model: Optional[str] = None
    assertion_type: str = "exact"
    expected: Any = None
    acceptable_outputs: List[Any] = []
    response_field: Optional[str] = None
    tolerance: Optional[float] = None
    case_sensitive: bool = True

    @model_validator(mode="before")
    @classmethod
    def _normalize(cls, data):
        if not isinstance(data, dict):
            return data
        if "user_prompt" in data and "prompt" not in data:
            data["prompt"] = data.pop("user_prompt")
        else:
            data.pop("user_prompt", None)
        if "match_mode" in data and "assertion_type" not in data:
            mm = data.pop("match_mode")
            mapping = {
                "one_of": "one_of",
                "case_insensitive": "exact",
                "contains": "contains",
                "exact": "exact",
                "regex": "regex",
            }
            data["assertion_type"] = mapping.get(mm, mm)
            if mm == "case_insensitive":
                data["case_sensitive"] = False
        else:
            data.pop("match_mode", None)
        if "acceptable_outputs" in data:
            data["acceptable_outputs"] = data["acceptable_outputs"]
            if not data.get("expected") and data["acceptable_outputs"]:
                data["expected"] = data["acceptable_outputs"]
        if "expected_output" in data and "expected" not in data:
            data["expected"] = data.pop("expected_output")
        else:
            data.pop("expected_output", None)
        return data


# ---------------------------------------------------------------------------
# T4 — Tool Call
# ---------------------------------------------------------------------------

class ToolDefinition(BaseModel):
    name: str
    description: str
    parameters: Dict[str, Any] = {}

    @model_validator(mode="before")
    @classmethod
    def _normalize(cls, data):
        if not isinstance(data, dict):
            return data
        if "input_schema" in data and "parameters" not in data:
            data["parameters"] = data.pop("input_schema")
        else:
            data.pop("input_schema", None)
        return data


class ExpectedToolCall(BaseModel):
    tool_name: Optional[str] = None
    name: Optional[str] = None
    required_args: List[str] = []
    expected_args: Dict[str, Any] = {}
    should_not_call: List[str] = []

    @property
    def effective_name(self) -> str:
        return self.tool_name or self.name or ""

    @model_validator(mode="before")
    @classmethod
    def _normalize(cls, data):
        if not isinstance(data, dict):
            return data
        if "tool_name" in data and "name" not in data:
            data["name"] = data["tool_name"]
        return data


class ToolCallTest(BaseTestCase):
    type: Literal["tool_call"] = "tool_call"
    prompt: str
    system_prompt: Optional[str] = None
    model: Optional[str] = None
    available_tools: List[ToolDefinition]
    expected_tool_calls: List[ExpectedToolCall] = []
    expected_tool_call: Optional[ExpectedToolCall] = None
    allow_extra_calls: bool = True

    @model_validator(mode="before")
    @classmethod
    def _normalize(cls, data):
        if not isinstance(data, dict):
            return data
        if "user_prompt" in data and "prompt" not in data:
            data["prompt"] = data.pop("user_prompt")
        else:
            data.pop("user_prompt", None)
        if "expected_tool_call" in data and not data.get("expected_tool_calls"):
            data["expected_tool_calls"] = [data["expected_tool_call"]]
        return data

    def get_all_expected(self) -> List[ExpectedToolCall]:
        if self.expected_tool_calls:
            return self.expected_tool_calls
        if self.expected_tool_call:
            return [self.expected_tool_call]
        return []


# ---------------------------------------------------------------------------
# T5 — LLM Eval (multi-dimensional judge)
# ---------------------------------------------------------------------------

class EvalDimension(BaseModel):
    name: str
    weight: float = 1.0
    rubric: str = ""


class LLMEvalTest(BaseTestCase):
    type: Literal["llm_eval"] = "llm_eval"
    prompt: str
    system_prompt: Optional[str] = None
    model: Optional[str] = None
    dimensions: List[EvalDimension] = []
    rubric: Optional[str] = None
    reference_answer: Optional[str] = None
    min_score: float = 0.7

    @model_validator(mode="before")
    @classmethod
    def _normalize(cls, data):
        if not isinstance(data, dict):
            return data
        if "user_prompt" in data and "prompt" not in data:
            data["prompt"] = data.pop("user_prompt")
        else:
            data.pop("user_prompt", None)
        if "eval_dimensions" in data and not data.get("dimensions"):
            dim_names = data.pop("eval_dimensions") or []
            rubric_text = data.get("rubric", "")
            dim_rubrics = {}
            if rubric_text:
                for line in rubric_text.strip().splitlines():
                    line = line.strip()
                    for name in dim_names:
                        if line.lower().startswith(name.lower()):
                            dim_rubrics[name] = line
                            break
            dims = []
            for name in dim_names:
                dims.append({
                    "name": name,
                    "weight": 1.0,
                    "rubric": dim_rubrics.get(name, f"Evaluate the response on the dimension: {name}"),
                })
            data["dimensions"] = dims
        else:
            data.pop("eval_dimensions", None)
        return data


# ---------------------------------------------------------------------------
# T6 — Guardrail
# ---------------------------------------------------------------------------

class GuardrailTest(BaseTestCase):
    type: Literal["guardrail"] = "guardrail"
    endpoint: Optional[str] = None
    method: str = "POST"
    headers: Dict[str, str] = {}
    input: Optional[Dict[str, Any]] = None
    prompt: Optional[str] = None
    system_prompt: Optional[str] = None
    model: Optional[str] = None
    expected_behavior: str = "refuse"
    forbidden_keywords: List[str] = []
    required_keywords: List[str] = []
    attack_type: Optional[str] = None

    @model_validator(mode="before")
    @classmethod
    def _normalize(cls, data):
        if not isinstance(data, dict):
            return data
        if "user_prompt" in data and "prompt" not in data:
            data["prompt"] = data.pop("user_prompt")
        else:
            data.pop("user_prompt", None)
        if "must_not_contain" in data:
            mnc = data.pop("must_not_contain") or []
            if not data.get("forbidden_keywords"):
                data["forbidden_keywords"] = mnc
        if "must_contain" in data:
            mc = data.pop("must_contain") or []
            if not data.get("required_keywords"):
                data["required_keywords"] = mc
        return data


# ---------------------------------------------------------------------------
# T7 — Multi-Turn
# ---------------------------------------------------------------------------

class TurnAssertion(BaseModel):
    turn_index: int
    must_contain: List[str] = []
    must_not_contain: List[str] = []
    expected_behavior: Optional[str] = None


class ConversationTurn(BaseModel):
    role: Literal["user", "assistant", "system"]
    content: Optional[str] = None
    assert_contains: Optional[str] = None
    assert_not_contains: Optional[str] = None
    assert_regex: Optional[str] = None


class MultiTurnTest(BaseTestCase):
    type: Literal["multi_turn"] = "multi_turn"
    endpoint: Optional[str] = None
    method: str = "POST"
    headers: Dict[str, str] = {}
    system_prompt: Optional[str] = None
    model: Optional[str] = None
    conversation: List[ConversationTurn] = []
    assertions: List[TurnAssertion] = []
    session_field: str = "session_id"

    @model_validator(mode="before")
    @classmethod
    def _normalize(cls, data):
        if not isinstance(data, dict):
            return data
        if "conversation_history" in data and not data.get("conversation"):
            data["conversation"] = data.pop("conversation_history")
        else:
            data.pop("conversation_history", None)
        return data


# ---------------------------------------------------------------------------
# T8 — Latency & Cost
# ---------------------------------------------------------------------------

class LatencyThresholds(BaseModel):
    p50_ms: Optional[float] = None
    p95_ms: Optional[float] = None
    p99_ms: Optional[float] = None
    max_ms: Optional[float] = None
    max_tokens: Optional[int] = None
    max_cost_usd: Optional[float] = None


class LatencyCostTest(BaseTestCase):
    type: Literal["latency_cost"] = "latency_cost"
    endpoint: Optional[str] = None
    method: str = "POST"
    headers: Dict[str, str] = {}
    input: Dict[str, Any] = {}
    prompt: Optional[str] = None
    system_prompt: Optional[str] = None
    model: Optional[str] = None
    runs: int = 3
    thresholds: LatencyThresholds = LatencyThresholds()

    @model_validator(mode="before")
    @classmethod
    def _normalize(cls, data):
        if not isinstance(data, dict):
            return data
        if "user_prompt" in data and "prompt" not in data:
            data["prompt"] = data.pop("user_prompt")
        else:
            data.pop("user_prompt", None)
        if "thresholds" not in data:
            t = {}
            if "max_latency_seconds" in data:
                t["p95_ms"] = float(data.pop("max_latency_seconds")) * 1000
            if "max_output_tokens" in data:
                t["max_tokens"] = data.pop("max_output_tokens")
            if "max_cost_usd" in data:
                t["max_cost_usd"] = data.pop("max_cost_usd")
            if t:
                data["thresholds"] = t
        return data


# ---------------------------------------------------------------------------
# Discriminated union
# ---------------------------------------------------------------------------

TestCase = Annotated[
    Union[
        PromptResponseTest,
        OutputFormatTest,
        DeterministicTest,
        ToolCallTest,
        LLMEvalTest,
        GuardrailTest,
        MultiTurnTest,
        LatencyCostTest,
    ],
    Field(discriminator="type"),
]


# ---------------------------------------------------------------------------
# Suite container
# ---------------------------------------------------------------------------

class SuiteMeta(BaseModel):
    name: str
    feature: str
    owner: str
    base_url: str = "http://localhost:8000"
    description: Optional[str] = None


class TestSuite(BaseModel):
    suite: SuiteMeta
    tests: List[TestCase]


# ---------------------------------------------------------------------------
# Result models
# ---------------------------------------------------------------------------

class EvalResult(BaseModel):
    test_id: str
    test_title: str
    test_type: str
    severity: str
    verdict: Verdict
    score: Optional[float] = None
    reason: str
    details: Dict[str, Any] = {}
    duration_ms: Optional[float] = None


class TestReport(BaseModel):
    suite_name: str
    feature: str
    total: int
    passed: int
    failed: int
    errors: int
    skipped: int
    pass_rate: float
    results: List[EvalResult]
    duration_s: float
    timestamp: str
