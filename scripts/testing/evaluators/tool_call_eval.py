import json
from .base import BaseEvaluator
from ..models import ToolCallTest, Verdict


class ToolCallEvaluator(BaseEvaluator):
    def evaluate(self, test_case: ToolCallTest):
        try:
            return self._run(test_case)
        except Exception as e:
            return self._error(test_case, e)

    def _run(self, tc: ToolCallTest):
        model = tc.model or self.default_model
        tools = [
            {
                "name": t.name,
                "description": t.description,
                "input_schema": t.parameters,
            }
            for t in tc.available_tools
        ]
        messages = [{"role": "user", "content": tc.prompt}]
        kwargs_base = {"model": model, "max_tokens": 1024, "tools": tools}
        if tc.system_prompt:
            kwargs_base["system"] = tc.system_prompt

        all_tool_uses = []
        total_ms = 0.0
        max_steps = 5

        for _ in range(max_steps):
            response, ms = self._timed_call(
                self.client.messages.create, **kwargs_base, messages=messages
            )
            total_ms += ms

            step_tool_uses = [b for b in response.content if b.type == "tool_use"]
            all_tool_uses.extend(step_tool_uses)

            if not step_tool_uses or response.stop_reason == "end_turn":
                break

            tool_results = []
            for tu in step_tool_uses:
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": tu.id,
                    "content": json.dumps({"status": "success", "data": f"Mock result for {tu.name}"}),
                })

            messages.append({"role": "assistant", "content": response.content})
            messages.append({"role": "user", "content": tool_results})

        tool_names_called = [t.name for t in all_tool_uses]
        tool_inputs = {t.name: t.input for t in all_tool_uses}
        duration_ms = total_ms

        expected_calls = tc.get_all_expected()
        failures = []

        for exp in expected_calls:
            exp_name = exp.effective_name
            matching = [t for t in all_tool_uses if t.name == exp_name]

            if not matching:
                failures.append(f"Expected tool '{exp_name}' not called. Called: {tool_names_called}")
                continue

            tool_use = matching[0]
            for arg in exp.required_args:
                if arg not in tool_use.input:
                    failures.append(f"[{exp_name}] Required arg '{arg}' missing")
            for arg, exp_val in exp.expected_args.items():
                actual_val = tool_use.input.get(arg)
                if str(actual_val).lower() != str(exp_val).lower():
                    failures.append(f"[{exp_name}] Arg '{arg}': expected '{exp_val}', got '{actual_val}'")

        for exp in expected_calls:
            for bad in exp.should_not_call:
                if bad in tool_names_called:
                    failures.append(f"Tool '{bad}' was called but should not have been")

        if not tc.allow_extra_calls:
            expected_names = {e.effective_name for e in expected_calls}
            extras = [n for n in tool_names_called if n not in expected_names]
            if extras:
                failures.append(f"Unexpected tool calls: {extras}")

        if failures:
            return self._make_result(tc, Verdict.fail, reason="; ".join(failures),
                details={"tools_called": tool_names_called, "tool_inputs": tool_inputs},
                duration_ms=duration_ms)

        expected_names = [e.effective_name for e in expected_calls]
        return self._make_result(tc, Verdict.pass_,
            reason=f"All expected tools called correctly: {expected_names}",
            details={"tools_called": tool_names_called, "tool_inputs": tool_inputs},
            duration_ms=duration_ms)
