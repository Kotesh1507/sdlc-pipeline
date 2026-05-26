import json
import re
from .base import BaseEvaluator
from ..models import LLMEvalTest, Verdict


class LLMEvaluator(BaseEvaluator):
    def evaluate(self, test_case: LLMEvalTest):
        try:
            return self._run(test_case)
        except Exception as e:
            return self._error(test_case, e)

    def _run(self, tc: LLMEvalTest):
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

        if not tc.dimensions:
            score, reason = self._score_generic(tc, response_text)
            verdict = Verdict.pass_ if score >= tc.min_score else Verdict.fail
            return self._make_result(tc, verdict, reason=reason, score=score,
                details={"response": response_text[:1000]}, duration_ms=duration_ms)

        dim_scores = {}
        total_weight = sum(d.weight for d in tc.dimensions)
        weighted_score = 0.0

        for dim in tc.dimensions:
            score, reason = self._score_dimension(tc, response_text, dim)
            dim_scores[dim.name] = {"score": score, "reason": reason, "weight": dim.weight}
            weighted_score += score * (dim.weight / total_weight)

        verdict = Verdict.pass_ if weighted_score >= tc.min_score else Verdict.fail
        summary = " | ".join(f"{n}={v['score']:.2f}" for n, v in dim_scores.items())

        return self._make_result(tc, verdict,
            reason=f"Score {weighted_score:.2f}/{tc.min_score} — {summary}",
            score=weighted_score,
            details={"response": response_text[:1000], "dimensions": dim_scores},
            duration_ms=duration_ms)

    def _parse_score(self, text: str) -> tuple:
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
        return 0.5, "Could not parse score."

    def _score_dimension(self, tc: LLMEvalTest, response: str, dim) -> tuple:
        ref = f"\nReference answer context: {tc.reference_answer}" if tc.reference_answer else ""
        judge_prompt = f"""Score this AI response on ONE specific dimension.

ORIGINAL PROMPT:
{tc.prompt}

AI RESPONSE:
{response[:2000]}
{ref}

DIMENSION: {dim.name}
RUBRIC: {dim.rubric}

Score from 0.0 to 1.0. Return ONLY valid JSON with no other text:
{{"score": 0.85, "reason": "one sentence explanation"}}
"""
        result = self.client.messages.create(
            model=self.judge_model,
            max_tokens=256,
            messages=[{"role": "user", "content": judge_prompt}],
        )
        return self._parse_score(result.content[0].text)

    def _score_generic(self, tc: LLMEvalTest, response: str) -> tuple:
        ref = f"\nReference: {tc.reference_answer}" if tc.reference_answer else ""
        judge_prompt = f"""Score this AI response for quality, accuracy, and relevance.

PROMPT: {tc.prompt}
RESPONSE: {response[:2000]}{ref}

Score 0.0-1.0. Return ONLY valid JSON with no other text:
{{"score": 0.85, "reason": "one sentence explanation"}}
"""
        result = self.client.messages.create(
            model=self.judge_model,
            max_tokens=256,
            messages=[{"role": "user", "content": judge_prompt}],
        )
        return self._parse_score(result.content[0].text)
