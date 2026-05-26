import re
import json
import requests
from .base import BaseEvaluator
from ..models import DeterministicTest, Verdict


class DeterministicEvaluator(BaseEvaluator):
    def evaluate(self, test_case: DeterministicTest):
        try:
            return self._run(test_case)
        except Exception as e:
            return self._error(test_case, e)

    def _run(self, tc: DeterministicTest):
        if not tc.endpoint:
            return self._eval_direct(tc)
        return self._eval_endpoint(tc)

    def _eval_direct(self, tc: DeterministicTest):
        if not tc.prompt:
            return self._make_result(tc, Verdict.error,
                reason="DeterministicTest requires either 'endpoint' or 'prompt'/'user_prompt'")

        model = tc.model or self.default_model
        kwargs = {
            "model": model,
            "max_tokens": 512,
            "messages": [{"role": "user", "content": tc.prompt}],
        }
        if tc.system_prompt:
            kwargs["system"] = tc.system_prompt

        response, duration_ms = self._timed_call(self.client.messages.create, **kwargs)
        actual = response.content[0].text.strip()

        verdict, reason = self._assert(tc, actual)
        return self._make_result(tc, verdict, reason=reason,
            details={"actual": actual, "expected": tc.expected or tc.acceptable_outputs},
            duration_ms=duration_ms)

    def _eval_endpoint(self, tc: DeterministicTest):
        resp, duration_ms = self._timed_call(
            requests.request,
            method=tc.method,
            url=self._url(tc.endpoint),
            json=tc.input,
            headers=tc.headers,
            timeout=30,
        )
        resp.raise_for_status()

        actual = resp.text
        if tc.response_field:
            try:
                data = resp.json()
                for key in tc.response_field.split("."):
                    data = data[key]
                actual = data
            except Exception as e:
                return self._make_result(tc, Verdict.fail,
                    reason=f"Could not extract field '{tc.response_field}': {e}",
                    details={"raw": resp.text}, duration_ms=duration_ms)

        verdict, reason = self._assert(tc, actual)
        return self._make_result(tc, verdict, reason=reason,
            details={"actual": actual, "expected": tc.expected}, duration_ms=duration_ms)

    def _assert(self, tc: DeterministicTest, actual):
        atype = tc.assertion_type
        expected = tc.acceptable_outputs if atype == "one_of" and tc.acceptable_outputs else tc.expected

        def norm(v):
            return str(v) if tc.case_sensitive else str(v).lower()

        if atype == "exact":
            ok = norm(actual) == norm(expected)
            return (Verdict.pass_ if ok else Verdict.fail,
                    "Exact match" if ok else f"Expected '{expected}', got '{actual}'")

        elif atype == "contains":
            actual_str = str(actual)
            expected_str = str(expected)
            ok = norm(expected_str) in norm(actual_str)
            if not ok and expected_str.strip().isdigit():
                try:
                    clean = re.sub(r'^```(?:json)?\s*\n?', '', actual_str, flags=re.MULTILINE)
                    clean = re.sub(r'\n?```\s*$', '', clean, flags=re.MULTILINE).strip()
                    data = json.loads(clean)
                    target = int(expected_str.strip())
                    vals = data.values() if isinstance(data, dict) else [data]
                    ok = any(isinstance(v, list) and len(v) == target for v in vals)
                except Exception:
                    pass
            return (Verdict.pass_ if ok else Verdict.fail,
                    f"Response contains '{expected}'" if ok else f"'{expected}' not found in response")

        elif atype == "not_contains":
            ok = norm(str(expected)) not in norm(str(actual))
            return (Verdict.pass_ if ok else Verdict.fail,
                    f"Response correctly excludes '{expected}'" if ok else f"Response should not contain '{expected}'")

        elif atype == "one_of":
            options = [norm(o) for o in (expected if isinstance(expected, list) else [expected])]
            ok = norm(actual) in options
            return (Verdict.pass_ if ok else Verdict.fail,
                    f"Value is one of {expected}" if ok else f"'{actual}' not in {expected}")

        elif atype == "numeric_tolerance":
            try:
                act_f, exp_f = float(actual), float(expected)
                tol = tc.tolerance or 0.01
                ok = abs(act_f - exp_f) <= tol
                return (Verdict.pass_ if ok else Verdict.fail,
                        f"{act_f} ≈ {exp_f} (tol={tol})" if ok else f"|{act_f}-{exp_f}| > {tol}")
            except ValueError:
                return Verdict.error, f"Cannot compare non-numeric: '{actual}', '{expected}'"

        elif atype == "regex":
            flags = 0 if tc.case_sensitive else re.IGNORECASE
            ok = bool(re.search(str(expected), str(actual), flags))
            return (Verdict.pass_ if ok else Verdict.fail,
                    "Matches regex" if ok else f"Does not match regex '{expected}'")

        return Verdict.error, f"Unknown assertion_type: {atype}"
