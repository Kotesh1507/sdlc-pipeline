from abc import ABC, abstractmethod
from ..models import BaseTestCase, EvalResult, Verdict
import time


def _with_retry(fn, *args, max_retries=3, **kwargs):
    """Retry on transient Anthropic API errors (overloaded, timeout)."""
    for attempt in range(max_retries):
        try:
            return fn(*args, **kwargs)
        except Exception as e:
            msg = str(e).lower()
            if attempt < max_retries - 1 and ("overload" in msg or "529" in msg or "timeout" in msg):
                time.sleep(5 * (attempt + 1))
                continue
            raise


class BaseEvaluator(ABC):
    def __init__(self, anthropic_client, base_url: str, config: dict):
        self.client = anthropic_client
        self.base_url = base_url
        self.config = config
        self.default_model = config.get("anthropic", {}).get("model", "claude-sonnet-4-6")
        self.judge_model = config.get("anthropic", {}).get("judge_model", "claude-sonnet-4-6")

    @abstractmethod
    def evaluate(self, test_case: BaseTestCase) -> EvalResult:
        pass

    def _make_result(self, test_case, verdict, reason, score=None, details=None, duration_ms=None):
        return EvalResult(
            test_id=test_case.id,
            test_title=test_case.title,
            test_type=test_case.type,
            severity=test_case.severity.value,
            verdict=verdict,
            score=score,
            reason=reason,
            details=details or {},
            duration_ms=duration_ms,
        )

    def _error(self, test_case, exc):
        return self._make_result(
            test_case, Verdict.error,
            reason=f"Evaluator raised an exception: {type(exc).__name__}: {exc}",
        )

    def _url(self, endpoint: str) -> str:
        base = self.base_url.rstrip("/")
        endpoint = endpoint if endpoint.startswith("/") else f"/{endpoint}"
        return f"{base}{endpoint}"

    def _timed_call(self, fn, *args, **kwargs):
        t0 = time.perf_counter()
        result = _with_retry(fn, *args, **kwargs)
        ms = (time.perf_counter() - t0) * 1000
        return result, ms
