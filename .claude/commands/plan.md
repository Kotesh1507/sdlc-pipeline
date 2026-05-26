Generate an implementation plan for Jira story $ARGUMENTS.

Story key: $ARGUMENTS
Workspace: C:/tmp/pipeline/$ARGUMENTS

---

## Step 1 — Read story

Read `C:/tmp/pipeline/$ARGUMENTS/story.json`. Extract:
- `prd`: the product requirements
- `acceptance_criteria`: list of must-pass criteria
- `pipeline_config.stack`: technology stack (e.g. "python/fastapi", "python/flask", "node/express")

Also check for a data source file: look for any file matching `C:/tmp/pipeline/$ARGUMENTS/data_source.*`.
If found, read it in full. Use it to determine exact field names, data types, and structure
for all models — generated code must match the real schema, not invent placeholder fields.

---

## Step 2 — Analyse requirements

Based on the PRD, acceptance criteria, and stack, determine:

1. **What endpoints / functions are required** (from acceptance criteria)
2. **What data models are needed** (request/response schemas, database models if any)
3. **What test files to write** — pytest unit, integration, and contract tests to exercise the implementation
4. **What configuration/setup is needed** (main entry point, requirements.txt, Dockerfile if needed)

---

## Step 3 — Produce plan.json

Write the implementation plan to `C:/tmp/pipeline/$ARGUMENTS/plan.json` using this exact structure:

```json
{
  "approach": "one-paragraph summary of the architecture and design choices",
  "stack": "python/fastapi",
  "files": [
    {
      "path": "models.py",
      "purpose": "Pydantic request/response models",
      "depends_on": []
    },
    {
      "path": "main.py",
      "purpose": "FastAPI app with all endpoints from acceptance criteria",
      "depends_on": ["models.py"]
    },
    {
      "path": "requirements.txt",
      "purpose": "Pin all direct dependencies",
      "depends_on": []
    },
    {
      "path": "tests/test_unit.py",
      "purpose": "Unit tests for business logic functions",
      "depends_on": ["models.py", "main.py"]
    },
    {
      "path": "tests/test_integration.py",
      "purpose": "Integration tests via TestClient hitting real endpoints",
      "depends_on": ["main.py"]
    }
  ]
}
```

Rules:
- List EVERY file Claude will write, in dependency order (no file depends on a file listed after it)
- Do NOT include any test files (no test_unit.py, test_integration.py, test_contract.py) — testing is handled by the Jira test suite in Gate 6
- Always include requirements.txt
- Keep the file list minimal — only what's needed to satisfy the acceptance criteria

---

## Step 4 — Report

Print the plan summary to the user:
- Approach (one line)
- File list with purposes
