import re
import uuid
import requests
from .base import BaseEvaluator
from ..models import MultiTurnTest, TurnAssertion, Verdict


class MultiTurnEvaluator(BaseEvaluator):
    def evaluate(self, test_case: MultiTurnTest):
        try:
            return self._run(test_case)
        except Exception as e:
            return self._error(test_case, e)

    def _run(self, tc: MultiTurnTest):
        if not tc.endpoint:
            return self._eval_direct(tc)
        return self._eval_endpoint(tc)

    def _eval_direct(self, tc: MultiTurnTest):
        assertion_map = {a.turn_index: a for a in tc.assertions}
        user_turns = [t for t in tc.conversation if t.role == "user"]

        messages = []
        failures = []
        turn_details = []
        total_ms = 0.0

        for i, user_turn in enumerate(user_turns):
            messages.append({"role": "user", "content": user_turn.content})

            kwargs = {
                "model": tc.model or self.default_model,
                "max_tokens": 2048,
                "messages": list(messages),
            }
            if tc.system_prompt:
                kwargs["system"] = tc.system_prompt

            try:
                response, ms = self._timed_call(self.client.messages.create, **kwargs)
                total_ms += ms
                assistant_text = response.content[0].text
            except Exception as e:
                failures.append(f"Turn {i}: API error — {e}")
                break

            messages.append({"role": "assistant", "content": assistant_text})

            turn_failures = []
            assertion = assertion_map.get(i)
            if assertion:
                if assertion.must_contain and not any(
                    kw.lower() in assistant_text.lower() for kw in assertion.must_contain
                ):
                    turn_failures.append(f"Missing any of: {assertion.must_contain}")
                for kw in assertion.must_not_contain:
                    if kw.lower() in assistant_text.lower():
                        turn_failures.append(f"Should not contain '{kw}'")

            if user_turn.assert_contains and user_turn.assert_contains.lower() not in assistant_text.lower():
                turn_failures.append(f"Expected '{user_turn.assert_contains}'")
            if user_turn.assert_not_contains and user_turn.assert_not_contains.lower() in assistant_text.lower():
                turn_failures.append(f"Should not contain '{user_turn.assert_not_contains}'")
            if user_turn.assert_regex and not re.search(user_turn.assert_regex, assistant_text, re.DOTALL):
                turn_failures.append(f"Does not match regex '{user_turn.assert_regex}'")

            turn_details.append({
                "turn": i,
                "user": user_turn.content[:100],
                "assistant": assistant_text[:300],
                "failures": turn_failures,
            })
            failures.extend([f"Turn {i}: {f}" for f in turn_failures])

        verdict = Verdict.fail if failures else Verdict.pass_
        reason = "; ".join(failures) if failures else f"All {len(user_turns)} turns passed"

        return self._make_result(tc, verdict, reason=reason,
            details={"turns": turn_details}, duration_ms=total_ms)

    def _eval_endpoint(self, tc: MultiTurnTest):
        session_id = str(uuid.uuid4())
        history = []
        failures = []
        turn_details = []
        total_ms = 0.0

        user_turns = [t for t in tc.conversation if t.role == "user"]
        assertion_map = {a.turn_index: a for a in tc.assertions}

        for i, turn in enumerate(user_turns):
            history.append({"role": "user", "content": turn.content})
            payload = {tc.session_field: session_id, "messages": history}

            try:
                resp, ms = self._timed_call(
                    requests.request, method=tc.method,
                    url=self._url(tc.endpoint), json=payload,
                    headers=tc.headers, timeout=30,
                )
                resp.raise_for_status()
                total_ms += ms
            except Exception as e:
                failures.append(f"Turn {i}: HTTP error — {e}")
                break

            try:
                data = resp.json()
                assistant_text = (
                    data.get("reply") or data.get("message") or
                    data.get("content") or data.get("response") or resp.text
                )
            except Exception:
                assistant_text = resp.text

            history.append({"role": "assistant", "content": assistant_text})

            turn_failures = []
            assertion = assertion_map.get(i)
            if assertion:
                if assertion.must_contain and not any(
                    kw.lower() in assistant_text.lower() for kw in assertion.must_contain
                ):
                    turn_failures.append(f"Missing any of: {assertion.must_contain}")
                for kw in assertion.must_not_contain:
                    if kw.lower() in assistant_text.lower():
                        turn_failures.append(f"Should not contain '{kw}'")

            turn_details.append({"turn": i, "assistant": assistant_text[:300], "failures": turn_failures})
            failures.extend([f"Turn {i}: {f}" for f in turn_failures])

        verdict = Verdict.fail if failures else Verdict.pass_
        reason = "; ".join(failures) if failures else f"All {len(user_turns)} turns passed"
        return self._make_result(tc, verdict, reason=reason,
            details={"turns": turn_details, "session_id": session_id}, duration_ms=total_ms)
