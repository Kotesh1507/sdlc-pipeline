#!/usr/bin/env python3
"""
Parse a raw Jira API response (saved by fetch-story skill) into structured story.json.

Usage:
    python scripts/parse_story.py C:/tmp/pipeline/AT-2/story_raw.json

Reads  : story_raw.json  — the verbatim JSON from mcp__claude_ai_Atlassian__getJiraIssue
Writes : story.json      — structured dict with key, title, prd, acceptance_criteria,
                           pipeline_config, test_suite
"""
from __future__ import annotations
import json
import re
import sys
from pathlib import Path

try:
    import yaml
    _YAML = True
except ImportError:
    _YAML = False


# ---------------------------------------------------------------------------
# ADF → plain text
# ---------------------------------------------------------------------------

def _adf_text(node) -> str:
    """Recursively convert Atlassian Document Format node to plain text."""
    if not node:
        return ""
    if isinstance(node, str):
        return node
    if isinstance(node, list):
        return "".join(_adf_text(c) for c in node)

    text = node.get("text", "")
    node_type = node.get("type", "")

    for child in node.get("content", []):
        text += _adf_text(child)

    if node_type == "hardBreak":
        return text + "\n"
    if node_type == "heading":
        level = node.get("attrs", {}).get("level", 1)
        return f"\n{'#' * level} {text.strip()}\n"
    if node_type in ("paragraph", "bulletList", "orderedList", "listItem", "blockquote"):
        return text + "\n"
    return text


def extract_description(desc_field) -> str:
    """Handle ADF dict, plain text string, or None."""
    if not desc_field:
        return ""
    if isinstance(desc_field, str):
        return desc_field
    return _adf_text(desc_field).strip()


# ---------------------------------------------------------------------------
# Section parsers  (mirrors jira_client.py logic)
# ---------------------------------------------------------------------------

def parse_pipeline_config(text: str) -> dict:
    """Extract the ## Pipeline Config key: value block."""
    config: dict = {}
    match = re.search(r"##\s*Pipeline Config\s*\n(.*?)(?=\n##|\Z)", text, re.DOTALL | re.IGNORECASE)
    if not match:
        return config
    for line in match.group(1).strip().splitlines():
        if ":" in line:
            key, _, val = line.partition(":")
            config[key.strip()] = val.strip()
    return config


def parse_acceptance_criteria(text: str) -> list[str]:
    """Extract ## Acceptance Criteria bullet lines."""
    match = re.search(r"##\s*Acceptance Criteria\s*\n(.*?)(?=\n##|\Z)", text, re.DOTALL | re.IGNORECASE)
    if not match:
        return []
    items = []
    for line in match.group(1).strip().splitlines():
        clean = re.sub(r"^[\s\-\*\d\.]+", "", line).strip()
        if clean:
            items.append(clean)
    return items


def parse_prd(text: str) -> str:
    """Return the PRD/description body (text before the first ## section, or a ## PRD section)."""
    prd_match = re.search(
        r"##\s*(?:PRD|Product Requirements?|Requirements?|Overview)\s*\n(.*?)(?=\n##|\Z)",
        text, re.DOTALL | re.IGNORECASE
    )
    if prd_match:
        return prd_match.group(1).strip()
    parts = re.split(r"\n##\s+", text)
    return parts[0].strip() if parts else text.strip()


def parse_test_suite(text: str) -> list:
    """Extract the ## Test Suite YAML block → list of test-case dicts."""
    # Look for fenced YAML block under ## Test Suite
    fenced = re.search(
        r"##\s*Test Suite\s*\n```(?:yaml)?\s*\n(.*?)```",
        text, re.DOTALL | re.IGNORECASE
    )
    block_text = fenced.group(1) if fenced else None

    if not block_text:
        unfenced = re.search(
            r"##\s*Test Suite\s*\n(.*?)(?=\n##|\Z)", text, re.DOTALL | re.IGNORECASE
        )
        block_text = unfenced.group(1).strip() if unfenced else None

    if not block_text:
        return []

    if not _YAML:
        print("Warning: PyYAML not installed. Test suite will be empty.", file=sys.stderr)
        return []

    try:
        parsed = yaml.safe_load(block_text)
    except Exception as e:
        print(f"Warning: YAML parse error in test suite: {e}", file=sys.stderr)
        return []

    if isinstance(parsed, dict) and "tests" in parsed:
        return parsed["tests"] or []
    if isinstance(parsed, list):
        return parsed
    return []


# ---------------------------------------------------------------------------
# Main parser
# ---------------------------------------------------------------------------

def parse_raw_story(raw: dict) -> dict:
    """Convert a raw Jira REST API response dict into the structured story dict."""
    # Unwrap MCP envelope: {"issues": {"nodes": [<issue>]}} or {"issues": {"nodes": [], ...}}
    if "issues" in raw and isinstance(raw["issues"], dict):
        nodes = raw["issues"].get("nodes", [])
        if nodes:
            raw = nodes[0]

    # Support both the standard Jira REST format {key, fields} and a flattened MCP format
    key = raw.get("key", raw.get("id", ""))
    fields = raw.get("fields", raw)  # fall back to root if no "fields" key

    title = fields.get("summary", fields.get("title", ""))
    desc_raw = fields.get("description", fields.get("body", ""))
    description = extract_description(desc_raw)

    pipeline_config = parse_pipeline_config(description)
    acceptance_criteria = parse_acceptance_criteria(description)
    prd = parse_prd(description)
    test_suite = parse_test_suite(description)

    # Also check for top-level test_suite / prd fields that some MCP wrappers provide
    if not prd and "prd" in raw:
        prd = str(raw["prd"])
    if not test_suite and "test_suite" in raw:
        ts = raw["test_suite"]
        test_suite = ts if isinstance(ts, list) else []
    if not acceptance_criteria and "acceptance_criteria" in raw:
        ac = raw["acceptance_criteria"]
        acceptance_criteria = ac if isinstance(ac, list) else []

    return {
        "key": key,
        "title": title,
        "prd": prd,
        "acceptance_criteria": acceptance_criteria,
        "pipeline_config": pipeline_config,
        "test_suite": test_suite,
    }


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: parse_story.py <story_raw.json>", file=sys.stderr)
        sys.exit(1)

    raw_path = Path(sys.argv[1])
    if not raw_path.exists():
        print(f"File not found: {raw_path}", file=sys.stderr)
        sys.exit(1)

    raw = json.loads(raw_path.read_text(encoding="utf-8"))
    story = parse_raw_story(raw)

    out_path = raw_path.parent / "story.json"
    out_path.write_text(json.dumps(story, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"Story saved → {out_path}")
    print(f"  Key         : {story['key']}")
    print(f"  Title       : {story['title']}")
    print(f"  Stack       : {story['pipeline_config'].get('stack', 'not specified')}")
    print(f"  ACs         : {len(story['acceptance_criteria'])} items")
    print(f"  Tests       : {len(story['test_suite'])} cases")
    print(f"  Repo        : {story['pipeline_config'].get('repo_url', 'not specified')}")
    print(f"  Data Source : {story['pipeline_config'].get('data_source', 'none')}")
