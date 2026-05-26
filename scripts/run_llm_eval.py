#!/usr/bin/env python3
"""
Gate 6: Run the full LLM evaluation suite against a generated implementation.

Reads  : story.json from the pipeline workspace (parent of repo_dir)
Starts : the generated server using pipeline_config.run_cmd
Runs   : all test cases from story.json through the 8-evaluator testing framework
Writes : C:/tmp/pipeline/<KEY>/llm_eval_results.json
Exits  : 0 on pass, 6 on failure

Usage:
    python scripts/run_llm_eval.py <repo_dir>
"""
from __future__ import annotations
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

# Make the testing/ package importable from scripts/
sys.path.insert(0, str(Path(__file__).parent))

try:
    import yaml as _yaml
    _HAS_YAML = True
except ImportError:
    _HAS_YAML = False

from testing.runner import TestRunner


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def find_story_json(repo_dir: Path) -> Path:
    """Look for story.json at the pipeline workspace level (parent of repo/)."""
    candidates = [
        repo_dir.parent / "story.json",
        repo_dir / "story.json",
    ]
    for p in candidates:
        if p.exists():
            return p
    raise FileNotFoundError(
        f"story.json not found. Checked: {[str(c) for c in candidates]}"
    )


def wait_for_server(base_url: str, timeout: int = 30) -> bool:
    """Poll the server until it responds or timeout expires."""
    parsed = urlparse(base_url)
    host = parsed.hostname or "localhost"
    port = parsed.port or 8000
    health_url = base_url.rstrip("/") + "/health"

    deadline = time.time() + timeout
    while time.time() < deadline:
        # Try HTTP health endpoint
        try:
            urllib.request.urlopen(health_url, timeout=2)
            return True
        except Exception:
            pass
        # Fall back to TCP port check
        try:
            with socket.create_connection((host, port), timeout=1):
                return True
        except (ConnectionRefusedError, OSError):
            pass
        time.sleep(1)
    return False


def start_server(run_cmd: str, cwd: Path, base_url: str) -> subprocess.Popen:
    """Launch the generated server and wait for it to be ready."""
    print(f"Starting server: {run_cmd}")
    proc = subprocess.Popen(
        run_cmd.split(),
        cwd=str(cwd),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    if not wait_for_server(base_url):
        proc.terminate()
        raise RuntimeError(f"Server did not become ready within 30s (cmd: {run_cmd})")
    print(f"Server ready at {base_url}")
    return proc


def needs_live_server(test_cases: list) -> bool:
    """Return True if any test case references an HTTP endpoint."""
    return any(
        isinstance(tc, dict) and tc.get("endpoint")
        for tc in test_cases
    )


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: run_llm_eval.py <repo_dir>", file=sys.stderr)
        sys.exit(1)

    repo_dir = Path(sys.argv[1]).resolve()
    if not repo_dir.exists():
        print(f"Repo directory not found: {repo_dir}", file=sys.stderr)
        sys.exit(1)

    # Load story
    story_path = find_story_json(repo_dir)
    story = json.loads(story_path.read_text(encoding="utf-8"))
    print(f"Story: {story.get('key')} — {story.get('title')}")

    test_cases = story.get("test_suite", [])
    if not test_cases:
        print("No test cases in story.json — Gate 6 skipped (pass by default).")
        sys.exit(0)

    pipeline_config = story.get("pipeline_config", {})
    run_cmd = pipeline_config.get("run_cmd", "")
    base_url = pipeline_config.get("test_base_url", "http://localhost:8000")

    # Build config dict (API key from environment)
    api_key = os.environ.get("ANTHROPIC_API_KEY", "")
    if not api_key:
        print(
            "Warning: ANTHROPIC_API_KEY environment variable not set. "
            "LLM-judge tests will fail.",
            file=sys.stderr,
        )
    config = {
        "anthropic": {
            "api_key": api_key,
            "model": os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-4-6"),
            "judge_model": os.environ.get("ANTHROPIC_JUDGE_MODEL", "claude-sonnet-4-6"),
        }
    }

    # Start server if any test case hits an endpoint
    server_proc = None
    if run_cmd and needs_live_server(test_cases):
        try:
            server_proc = start_server(run_cmd, repo_dir, base_url)
        except RuntimeError as exc:
            print(f"Server startup failed: {exc}", file=sys.stderr)
            sys.exit(6)

    try:
        # Build a minimal TestSuite YAML and run
        suite_data = {
            "suite": {
                "name": story.get("title", story.get("key", "Pipeline Suite")),
                "feature": story.get("key", "UNKNOWN"),
                "owner": "pipeline",
                "base_url": base_url,
            },
            "tests": test_cases,
        }

        if not _HAS_YAML:
            print("Error: PyYAML is required. Install with: pip install pyyaml", file=sys.stderr)
            sys.exit(1)

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", delete=False, encoding="utf-8"
        ) as tmp:
            _yaml.dump(suite_data, tmp, default_flow_style=False, allow_unicode=True)
            tmp_path = tmp.name

        try:
            runner = TestRunner(config_or_path=config, base_url=base_url)
            report = runner.run_from_yaml(tmp_path)
        finally:
            os.unlink(tmp_path)

        # Print per-test summary
        print(f"\nLLM Eval: {report.passed}/{report.total} passed "
              f"({report.pass_rate:.0%}) in {report.duration_s:.1f}s")
        for r in report.results:
            mark = "✓" if r.verdict.value == "pass" else "✗"
            print(f"  {mark} [{r.test_id}] {r.test_title[:60]}: {r.reason[:80]}")

        # Persist results for fix.md to read
        results_path = story_path.parent / "llm_eval_results.json"
        results_path.write_text(
            json.dumps(
                {
                    "passed": report.failed == 0 and report.errors == 0,
                    "total": report.total,
                    "pass_count": report.passed,
                    "fail_count": report.failed,
                    "error_count": report.errors,
                    "pass_rate": report.pass_rate,
                    "results": [
                        {
                            "test_id": r.test_id,
                            "test_title": r.test_title,
                            "test_type": r.test_type,
                            "verdict": r.verdict.value,
                            "score": r.score,
                            "reason": r.reason,
                        }
                        for r in report.results
                    ],
                },
                indent=2,
            ),
            encoding="utf-8",
        )

        if report.failed > 0 or report.errors > 0:
            print(f"\nGATE 6 FAILED: {report.failed} failure(s), {report.errors} error(s)")
            sys.exit(6)

        print("\nGATE 6 PASSED")
        sys.exit(0)

    finally:
        if server_proc is not None:
            server_proc.terminate()
            try:
                server_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                server_proc.kill()


if __name__ == "__main__":
    main()
