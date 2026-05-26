Run the test gate pyramid against the generated implementation for story $ARGUMENTS.

Story key: $ARGUMENTS
Workspace: C:/tmp/pipeline/$ARGUMENTS
Repo: C:/tmp/pipeline/$ARGUMENTS/repo

---

## Step 1 — Run all gates

Execute:
```bash
bash scripts/run_gates.sh C:/tmp/pipeline/$ARGUMENTS/repo 2>&1
```

Capture the full output and the exit code.

Exit code meanings:
- 0  = ALL GATES PASSED
- 1  = Gate 1 failed (compile error)
- 2  = Gate 2 failed (dependency install)
- 3  = Gate 3 failed (unit tests)
- 4  = Gate 4 failed (integration tests)
- 5  = Gate 5 failed (contract tests)
- 6  = Gate 6 failed (LLM eval)

---

## Step 2 — Identify the failing file

If the exit code is non-zero, analyse the error output to determine which source file most likely caused the failure.

Rules for identifying the failing file:
- Gate 1 (compile): the filename appears directly in the Python traceback
- Gate 2 (deps): look for a missing package and trace to requirements.txt
- Gates 3-5 (pytest): the test file and the source file under test are both relevant — report the source file
- Gate 6 (LLM eval): check `C:/tmp/pipeline/$ARGUMENTS/llm_eval_results.json` for the first failed test case; the failing_file is the main application file

---

## Step 3 — Save results

Write `C:/tmp/pipeline/$ARGUMENTS/test_results.json`:

```json
{
  "passed": true,
  "last_gate": 6,
  "failing_file": null,
  "error": null
}
```

On failure:
```json
{
  "passed": false,
  "last_gate": 3,
  "failing_file": "tests/test_unit.py",
  "error": "exact error lines from the output (first 500 chars)"
}
```

---

## Step 4 — Report to user

If all gates passed: "All 6 gates passed for $ARGUMENTS."

If a gate failed, print:
- Which gate failed (number and name)
- The exact error lines
- The identified failing file
- "Attempting fix..." (the pipeline.md retry loop will handle the fix)
