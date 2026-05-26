from __future__ import annotations
import time
import yaml
import concurrent.futures
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional, Union

import anthropic

from .models import TestSuite, TestCase, TestReport, EvalResult, Verdict
from .evaluators import EVALUATOR_REGISTRY


def _load_config(config_path: str = "config.yaml") -> dict:
    with open(config_path) as f:
        return yaml.safe_load(f)


def load_suite(path: str) -> TestSuite:
    with open(path) as f:
        raw = yaml.safe_load(f)
    return TestSuite.model_validate(raw)


class TestRunner:
    def __init__(
        self,
        config_or_path: Union[dict, str] = "config.yaml",
        base_url: Optional[str] = None,
    ):
        # Accept either a pre-built config dict or a path to config.yaml
        if isinstance(config_or_path, dict):
            self.config = config_or_path
        else:
            self.config = _load_config(config_or_path)

        self.base_url = base_url
        self.client = anthropic.Anthropic(
            api_key=self.config["anthropic"]["api_key"]
        )

    def run_suite(
        self,
        suite: TestSuite,
        filter_types: Optional[List[str]] = None,
        filter_tags: Optional[List[str]] = None,
        filter_severity: Optional[List[str]] = None,
        parallel: bool = False,
        workers: int = 4,
    ) -> TestReport:
        base_url = self.base_url or suite.suite.base_url
        tests = self._filter(suite.tests, filter_types, filter_tags, filter_severity)

        t0 = time.perf_counter()
        if parallel and len(tests) > 1:
            results = self._run_parallel(tests, base_url, workers)
        else:
            results = self._run_sequential(tests, base_url)
        duration = time.perf_counter() - t0

        passed = sum(1 for r in results if r.verdict == Verdict.pass_)
        failed = sum(1 for r in results if r.verdict == Verdict.fail)
        errors = sum(1 for r in results if r.verdict == Verdict.error)
        skipped = sum(1 for r in results if r.verdict == Verdict.skip)

        return TestReport(
            suite_name=suite.suite.name,
            feature=suite.suite.feature,
            total=len(results),
            passed=passed,
            failed=failed,
            errors=errors,
            skipped=skipped,
            pass_rate=round(passed / len(results), 3) if results else 0.0,
            results=results,
            duration_s=round(duration, 2),
            timestamp=datetime.now(timezone.utc).isoformat(),
        )

    def run_from_yaml(self, path: str, **kwargs) -> TestReport:
        suite = load_suite(path)
        return self.run_suite(suite, **kwargs)

    # ------------------------------------------------------------------

    def _filter(self, tests, types, tags, severities):
        out = []
        for tc in tests:
            if tc.skip:
                continue
            if types and tc.type not in types:
                continue
            if tags and not any(t in tc.tags for t in tags):
                continue
            if severities and tc.severity.value not in severities:
                continue
            out.append(tc)
        return out

    def _run_sequential(self, tests, base_url) -> List[EvalResult]:
        results = []
        for tc in tests:
            results.append(self._evaluate_one(tc, base_url))
        return results

    def _run_parallel(self, tests, base_url, workers) -> List[EvalResult]:
        results = [None] * len(tests)
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {
                pool.submit(self._evaluate_one, tc, base_url): i
                for i, tc in enumerate(tests)
            }
            for future in concurrent.futures.as_completed(futures):
                idx = futures[future]
                try:
                    results[idx] = future.result()
                except Exception as e:
                    results[idx] = EvalResult(
                        test_id=tests[idx].id,
                        test_title=tests[idx].title,
                        test_type=tests[idx].type,
                        severity=tests[idx].severity.value,
                        verdict=Verdict.error,
                        reason=str(e),
                    )
        return results

    def _evaluate_one(self, tc: TestCase, base_url: str) -> EvalResult:
        evaluator_cls = EVALUATOR_REGISTRY.get(tc.type)
        if not evaluator_cls:
            return EvalResult(
                test_id=tc.id, test_title=tc.title, test_type=tc.type,
                severity=tc.severity.value, verdict=Verdict.error,
                reason=f"No evaluator registered for type '{tc.type}'",
            )
        evaluator = evaluator_cls(self.client, base_url, self.config)
        return evaluator.evaluate(tc)
