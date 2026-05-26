import time
import statistics
import requests
from .base import BaseEvaluator
from ..models import LatencyCostTest, Verdict

INPUT_COST_PER_M = 3.0
OUTPUT_COST_PER_M = 15.0


class LatencyEvaluator(BaseEvaluator):
    def evaluate(self, test_case: LatencyCostTest):
        try:
            return self._run(test_case)
        except Exception as e:
            return self._error(test_case, e)

    def _run(self, tc: LatencyCostTest):
        if not tc.endpoint:
            return self._eval_direct(tc)
        return self._eval_endpoint(tc)

    def _eval_direct(self, tc: LatencyCostTest):
        if not tc.prompt:
            return self._make_result(tc, Verdict.error,
                reason="LatencyCostTest requires either 'endpoint' or 'prompt'/'user_prompt'")

        model = tc.model or self.default_model
        latencies = []
        total_input_tokens = 0
        total_output_tokens = 0
        errors = []

        for i in range(tc.runs):
            kwargs = {
                "model": model,
                "max_tokens": tc.thresholds.max_tokens or 2048,
                "messages": [{"role": "user", "content": tc.prompt}],
            }
            if tc.system_prompt:
                kwargs["system"] = tc.system_prompt

            t0 = time.perf_counter()
            try:
                resp = self.client.messages.create(**kwargs)
                ms = (time.perf_counter() - t0) * 1000
                latencies.append(ms)
                total_input_tokens += resp.usage.input_tokens
                total_output_tokens += resp.usage.output_tokens
            except Exception as e:
                errors.append(f"Run {i+1}: {e}")

        return self._compute_result(tc, latencies, total_input_tokens, total_output_tokens, errors)

    def _eval_endpoint(self, tc: LatencyCostTest):
        latencies = []
        total_tokens = 0
        errors = []

        for i in range(tc.runs):
            t0 = time.perf_counter()
            try:
                resp = requests.request(
                    method=tc.method, url=self._url(tc.endpoint),
                    json=tc.input, headers=tc.headers, timeout=60,
                )
                resp.raise_for_status()
                ms = (time.perf_counter() - t0) * 1000
                latencies.append(ms)
                try:
                    data = resp.json()
                    total_tokens += data.get("usage", {}).get("total_tokens", 0)
                except Exception:
                    pass
            except Exception as e:
                errors.append(f"Run {i+1}: {e}")

        return self._compute_result(tc, latencies, total_tokens // 2, total_tokens // 2, errors)

    def _compute_result(self, tc: LatencyCostTest, latencies, input_tokens, output_tokens, errors):
        if not latencies:
            return self._make_result(tc, Verdict.error,
                reason=f"All {tc.runs} runs failed: {'; '.join(errors)}")

        sorted_lat = sorted(latencies)
        n = len(sorted_lat)

        def percentile(p):
            idx = max(0, int(n * p / 100) - 1) if p < 100 else n - 1
            return float(sorted_lat[idx])

        stats = {
            "p50_ms": percentile(50),
            "p95_ms": percentile(95),
            "p99_ms": percentile(99),
            "max_ms": float(sorted_lat[-1]),
            "min_ms": float(sorted_lat[0]),
            "mean_ms": float(statistics.mean(latencies)),
            "runs": n,
            "errors": len(errors),
        }

        avg_cost = None
        if input_tokens or output_tokens:
            cost = (input_tokens / 1_000_000 * INPUT_COST_PER_M) + (output_tokens / 1_000_000 * OUTPUT_COST_PER_M)
            avg_cost = cost / len(latencies)
            stats["avg_cost_usd"] = round(avg_cost, 6)

        failures = []
        t = tc.thresholds
        if t.p50_ms and stats["p50_ms"] > t.p50_ms:
            failures.append(f"p50 {stats['p50_ms']:.0f}ms > {t.p50_ms}ms")
        if t.p95_ms and stats["p95_ms"] > t.p95_ms:
            failures.append(f"p95 {stats['p95_ms']:.0f}ms > {t.p95_ms}ms")
        if t.p99_ms and stats["p99_ms"] > t.p99_ms:
            failures.append(f"p99 {stats['p99_ms']:.0f}ms > {t.p99_ms}ms")
        if t.max_ms and stats["max_ms"] > t.max_ms:
            failures.append(f"max {stats['max_ms']:.0f}ms > {t.max_ms}ms")
        if t.max_cost_usd and avg_cost and avg_cost > t.max_cost_usd:
            failures.append(f"cost ${avg_cost:.4f} > ${t.max_cost_usd}")

        verdict = Verdict.fail if failures else Verdict.pass_
        reason = "; ".join(failures) if failures else f"All thresholds met over {len(latencies)} runs"
        return self._make_result(tc, verdict, reason=reason, details=stats, duration_ms=stats["mean_ms"])
