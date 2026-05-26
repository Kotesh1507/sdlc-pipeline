import re
import json
import xml.etree.ElementTree as ET
import csv
import io
import jsonschema
import requests
from .base import BaseEvaluator
from ..models import OutputFormatTest, Verdict


class OutputFormatEvaluator(BaseEvaluator):
    def evaluate(self, test_case: OutputFormatTest):
        try:
            return self._run(test_case)
        except Exception as e:
            return self._error(test_case, e)

    def _run(self, tc: OutputFormatTest):
        if not tc.endpoint:
            return self._eval_direct(tc)
        return self._eval_endpoint(tc)

    def _eval_direct(self, tc: OutputFormatTest):
        if not tc.prompt:
            return self._make_result(tc, Verdict.error,
                reason="OutputFormatTest requires either 'endpoint' or 'prompt'/'user_prompt'")

        model = tc.model or self.default_model
        prompt = tc.prompt
        if (tc.expected_format == "json"
                and tc.json_schema
                and tc.json_schema.get("type") == "object"):
            prompt = prompt + "\n\nIMPORTANT: Your ENTIRE response must be a single valid JSON OBJECT starting with { and ending with }. Do NOT output a JSON array."

        kwargs = {
            "model": model,
            "max_tokens": 8192,
            "messages": [{"role": "user", "content": prompt}],
        }
        if tc.system_prompt:
            kwargs["system"] = tc.system_prompt

        response, duration_ms = self._timed_call(self.client.messages.create, **kwargs)
        body = response.content[0].text
        return self._validate_format(tc, body, None, duration_ms)

    def _eval_endpoint(self, tc: OutputFormatTest):
        resp, duration_ms = self._timed_call(
            requests.request,
            method=tc.method,
            url=self._url(tc.endpoint),
            json=tc.input,
            headers=tc.headers,
            timeout=30,
        )
        resp.raise_for_status()
        body = resp.text
        parsed = None

        if tc.response_field:
            try:
                data = resp.json()
                for key in tc.response_field.split("."):
                    data = data[key]
                parsed = data
                body = json.dumps(data) if not isinstance(data, str) else data
            except Exception as e:
                return self._make_result(tc, Verdict.fail,
                    reason=f"Could not extract field '{tc.response_field}': {e}",
                    details={"raw_response": resp.text[:500]}, duration_ms=duration_ms)

        return self._validate_format(tc, body, parsed, duration_ms)

    def _validate_format(self, tc: OutputFormatTest, body: str, parsed, duration_ms: float):
        fmt = tc.expected_format
        if fmt == "json":
            return self._check_json(tc, body, parsed, duration_ms)
        elif fmt == "xml":
            return self._check_xml(tc, body, duration_ms)
        elif fmt == "csv":
            return self._check_csv(tc, body, duration_ms)
        elif fmt == "regex":
            return self._check_regex(tc, body, duration_ms)
        else:
            verdict = Verdict.pass_ if body.strip() else Verdict.fail
            return self._make_result(tc, verdict,
                reason="Non-empty text response" if body.strip() else "Empty response",
                details={"body": body[:500]}, duration_ms=duration_ms)

    def _check_json(self, tc, body, parsed, duration_ms):
        try:
            obj = parsed if parsed is not None else json.loads(self._extract_json(body))
        except Exception:
            return self._make_result(tc, Verdict.fail,
                reason="Response is not valid JSON",
                details={"body": body[:500]}, duration_ms=duration_ms)

        failures = []
        if tc.json_schema:
            try:
                jsonschema.validate(instance=obj, schema=tc.json_schema)
            except jsonschema.ValidationError as ve:
                failures.append(f"Schema: {ve.message}")

        if isinstance(obj, dict):
            for field in tc.required_fields:
                if field not in obj:
                    failures.append(f"Missing required field: '{field}'")

        if failures:
            return self._make_result(tc, Verdict.fail,
                reason="; ".join(failures),
                details={"parsed": obj}, duration_ms=duration_ms)

        return self._make_result(tc, Verdict.pass_,
            reason="Valid JSON" + (" matching schema" if tc.json_schema else ""),
            details={"parsed": obj}, duration_ms=duration_ms)

    def _check_xml(self, tc, body, duration_ms):
        try:
            ET.fromstring(body)
        except ET.ParseError as e:
            return self._make_result(tc, Verdict.fail, reason=f"Invalid XML: {e}",
                details={"body": body[:500]}, duration_ms=duration_ms)
        return self._make_result(tc, Verdict.pass_, reason="Valid XML",
            details={"body": body[:500]}, duration_ms=duration_ms)

    def _extract_json(self, text: str) -> str:
        text = re.sub(r'^```(?:json)?\s*\n?', '', text.strip(), flags=re.MULTILINE)
        text = re.sub(r'\n?```\s*$', '', text.strip(), flags=re.MULTILINE)
        text = text.strip()
        for open_ch, close_ch in [('{', '}'), ('[', ']')]:
            start = text.find(open_ch)
            if start == -1:
                continue
            depth, in_str, esc = 0, False, False
            for i, ch in enumerate(text[start:], start):
                if esc:
                    esc = False
                    continue
                if ch == '\\' and in_str:
                    esc = True
                    continue
                if ch == '"':
                    in_str = not in_str
                if not in_str:
                    if ch == open_ch:
                        depth += 1
                    elif ch == close_ch:
                        depth -= 1
                        if depth == 0:
                            return text[start:i + 1]
        return text

    def _check_csv(self, tc, body, duration_ms):
        try:
            reader = list(csv.reader(io.StringIO(body)))
            if not reader:
                raise ValueError("Empty CSV")
        except Exception as e:
            return self._make_result(tc, Verdict.fail, reason=f"Invalid CSV: {e}",
                details={"body": body[:500]}, duration_ms=duration_ms)
        return self._make_result(tc, Verdict.pass_,
            reason=f"Valid CSV with {len(reader)} rows",
            details={"rows": len(reader)}, duration_ms=duration_ms)

    def _check_regex(self, tc, body, duration_ms):
        if not tc.regex_pattern:
            return self._make_result(tc, Verdict.error, reason="No regex_pattern specified")
        if re.search(tc.regex_pattern, body, re.DOTALL):
            return self._make_result(tc, Verdict.pass_,
                reason=f"Response matches pattern '{tc.regex_pattern}'",
                details={"body": body[:500]}, duration_ms=duration_ms)
        return self._make_result(tc, Verdict.fail,
            reason=f"Response does not match pattern '{tc.regex_pattern}'",
            details={"body": body[:500]}, duration_ms=duration_ms)
