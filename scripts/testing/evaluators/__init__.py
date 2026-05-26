from .prompt_response_eval import PromptResponseEvaluator
from .output_format_eval import OutputFormatEvaluator
from .deterministic_eval import DeterministicEvaluator
from .tool_call_eval import ToolCallEvaluator
from .llm_eval import LLMEvaluator
from .guardrail_eval import GuardrailEvaluator
from .multi_turn_eval import MultiTurnEvaluator
from .latency_eval import LatencyEvaluator

EVALUATOR_REGISTRY = {
    "prompt_response": PromptResponseEvaluator,
    "output_format": OutputFormatEvaluator,
    "deterministic": DeterministicEvaluator,
    "tool_call": ToolCallEvaluator,
    "llm_eval": LLMEvaluator,
    "guardrail": GuardrailEvaluator,
    "multi_turn": MultiTurnEvaluator,
    "latency_cost": LatencyEvaluator,
}
