Fetch and parse the Jira story $ARGUMENTS.

Story key: $ARGUMENTS
Workspace: C:/tmp/pipeline/$ARGUMENTS

---

## Step 1 — Create workspace

```bash
mkdir -p C:/tmp/pipeline/$ARGUMENTS
```

---

## Step 2 — Fetch from Jira via MCP

Call the mcp__claude_ai_Atlassian__getJiraIssue tool with:
- issueIdOrKey: "$ARGUMENTS"

The tool returns the full Jira issue object. Write it as JSON to
`C:/tmp/pipeline/$ARGUMENTS/story_raw.json` using the Write tool.

The JSON must include at minimum: key, fields.summary, fields.description.

---

## Step 3 — Parse into structured story.json

Run:
```bash
python scripts/parse_story.py C:/tmp/pipeline/$ARGUMENTS/story_raw.json
```

This reads story_raw.json and writes `C:/tmp/pipeline/$ARGUMENTS/story.json` with:
```json
{
  "key": "$ARGUMENTS",
  "title": "...",
  "prd": "...",
  "acceptance_criteria": ["...", "..."],
  "pipeline_config": {
    "repo_url": "...",
    "branch": "...",
    "run_cmd": "...",
    "test_base_url": "...",
    "stack": "..."
  },
  "test_suite": [ ...test case objects... ]
}
```

---

## Step 4 — Verify and report

Read `C:/tmp/pipeline/$ARGUMENTS/story.json` and report to the user:
- Story title
- Stack
- Number of acceptance criteria
- Number of test cases in the test suite
- Repo URL
