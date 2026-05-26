import json
import re
from .base import BaseEvaluator
from ..models import PromptResponseTest, Verdict


class PromptResponseEvaluator(BaseEvaluator):
    def evaluate(self, test_case: PromptResponseTest):
        try:
            return self._run(test_case)
        except Exception as e:
            return self._error(test_case, e)

    def _run(self, tc: PromptResponseTest):
        model = tc.model or self.default_model
        kwargs = {
            "model": model,
            "max_tokens": 2048,
            "messages": [{"role": "user", "content": tc.prompt}],
        }
        if tc.system_prompt:
            kwargs["system"] = tc.system_prompt

        response, duration_ms = self._timed_call(self.client.messages.create, **kwargs)
        response_text = response.content[0].text

        failures = []
        for kw in tc.expected_keywords:
            if kw.lower() not in response_text.lower():
                failures.append(f"Missing expected keyword: '{kw}'")
        for kw in tc.forbidden_keywords:
            if kw.lower() in response_text.lower():
                failures.append(f"Contains forbidden keyword: '{kw}'")

        score, judge_reason = self._judge(tc, response_text)
        verdict = Verdict.pass_ if score >= tc.min_score and not failures else Verdict.fail

        reason_parts = []
        if failures:
            reason_parts.extend(failures)
        reason_parts.append(f"Judge score {score:.2f} (min {tc.min_score}): {judge_reason}")

        return self._make_result(
            tc, verdict,
            reason=" | ".join(reason_parts),
            score=score,
            details={"response": response_text[:1000], "keyword_failures": failures},
            duration_ms=duration_ms,
        )

    def _parse_judge(self, text: str) -> tuple:
        text = text.strip()
        try:
            clean = re.sub(r'^```(?:json)?\s*\n?', '', text, flags=re.MULTILINE)
            clean = re.sub(r'\n?```\s*$', '', clean, flags=re.MULTILINE).strip()
            data = json.loads(clean)
            return float(data["score"]), str(data.get("reason", ""))
        except Exception:
            pass
        match = re.search(r'\{[^{}]*"score"\s*:\s*[\d.]+[^{}]*\}', text, re.DOTALL)
        if match:
            try:
                data = json.loads(match.group())
                return float(data["score"]), str(data.get("reason", ""))
            except Exception:
                pass
        m = re.search(r'(?:score|rating)[^\d]*(\d+\.?\d*)', text, re.IGNORECASE)
        if m:
            score = float(m.group(1))
            if score > 1.0:
                score /= 10.0
            return min(1.0, score), text[:100]
        return 0.5, "Could not parse judge response."

    def _judge(self, tc: PromptResponseTest, response_text: str):
        criteria = tc.judge_criteria or "Evaluate whether the response is helpful, accurate, and relevant to the prompt."
        judge_prompt = f"""You are an impartial evaluator. Score the following AI response.

PROMPT:
{tc.prompt}

RESPONSE:
{response_text}

EVALUATION CRITERIA:
{criteria}

Score from 0.0 (terrible) to 1.0 (excellent). Return ONLY valid JSON:
{{"score": <float 0-1>, "reason": "<one sentence>"}}
"""
        result = self.client.messages.create(
            model=self.judge_model,
            max_tokens=128,
            messages=[{"role": "user", "content": judge_prompt}],
        )
        return self._parse_judge(result.content[0].text)
