Fix the failing file identified by the last test run for story $ARGUMENTS.

Story key: $ARGUMENTS
Workspace: C:/tmp/pipeline/$ARGUMENTS
Repo: C:/tmp/pipeline/$ARGUMENTS/repo

---

## Step 1 — Load failure context

Read `C:/tmp/pipeline/$ARGUMENTS/test_results.json`.

Note:
- `last_gate`: which gate number failed (1-6)
- `failing_file`: path relative to repo root
- `error`: exact error message

Also read the failing file from `C:/tmp/pipeline/$ARGUMENTS/repo/<failing_file>`.

Also read `C:/tmp/pipeline/$ARGUMENTS/story.json` for the acceptance criteria and PRD, to
keep the fix aligned with requirements.

---

## Step 2 — Diagnose the error

Analyse the error message in context of the file content. Determine the root cause:

- **Gate 1 (compile)**: syntax error, bad import, or indentation
- **Gate 2 (deps)**: missing package in requirements.txt
- **Gate 3-5 (pytest)**: logic bug, wrong return value, missing endpoint, schema mismatch
- **Gate 6 (LLM eval)**: read `C:/tmp/pipeline/$ARGUMENTS/llm_eval_results.json` for per-test
  failure details. The failing test's `reason` field explains what the endpoint returned vs. what
  was expected.

---

## Step 3 — Rewrite only what is broken

Rewrite the failing file to fix the specific error.

- Fix ONLY the failing file unless the error is caused by a bug in a dependency file
  (e.g., wrong model in models.py causes the main app to fail) — in that case fix the
  dependency file too.
- Do not touch files that are not involved in the failure.
- Preserve all existing functionality while fixing the bug.
- Write the fixed version back to the same path using the Write tool.

---

## Step 4 — Increment retry counter

Read `C:/tmp/pipeline/$ARGUMENTS/retry_count` (integer, default 0 if missing).
Write the incremented value back:
```bash
echo $(($(cat C:/tmp/pipeline/$ARGUMENTS/retry_count 2>/dev/null || echo 0) + 1)) \
  > C:/tmp/pipeline/$ARGUMENTS/retry_count
```

---

## Step 5 — Report

Print:
- Which file was fixed
- What the root cause was
- What change was made (one sentence)
- Current retry count
