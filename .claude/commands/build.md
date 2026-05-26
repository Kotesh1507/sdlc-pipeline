Write all code files for Jira story $ARGUMENTS according to the implementation plan.

Story key: $ARGUMENTS
Workspace: C:/tmp/pipeline/$ARGUMENTS
Repo: C:/tmp/pipeline/$ARGUMENTS/repo

---

## Step 1 — Load context

Read all of these files:
- `C:/tmp/pipeline/$ARGUMENTS/story.json` — for PRD, acceptance_criteria, stack
- `C:/tmp/pipeline/$ARGUMENTS/plan.json` — for the ordered file list
- `C:/tmp/pipeline/$ARGUMENTS/data_source.*` — if present, read the full contents. Every model,
  serializer, seed fixture, and DB schema written must use the exact field names and types
  from this file. Do not invent or rename fields.

---

## Step 2 — Write files in dependency order

Process each entry in `plan.json → files` in the listed order (earlier entries first).

**For each file, do exactly this:**

1. Collect context:
   - The full PRD text from story.json
   - All acceptance criteria from story.json
   - The file's `purpose` field from plan.json
   - The stack from plan.json
   - For each path listed in `depends_on`: read that file from the repo and include it as context

2. Write the file to `C:/tmp/pipeline/$ARGUMENTS/repo/<path>` (create any missing parent directories).

3. The file must be:
   - Production quality — complete, runnable, no placeholder stubs
   - Correct for the declared stack (FastAPI, Flask, Express, etc.)
   - Meeting every acceptance criterion relevant to it
   - Self-contained with correct imports

**Do not batch multiple files into one pass.** Write each file separately, incorporating the context from files already written.

---

## Step 3 — requirements.txt

After all source files are written, if no `requirements.txt` exists yet, generate one that pins the direct dependencies used, then write it to `C:/tmp/pipeline/$ARGUMENTS/repo/requirements.txt`.

---

## Step 4 — Sanity check

Run a quick compile check:
```bash
find C:/tmp/pipeline/$ARGUMENTS/repo -name "*.py" ! -path "*/__pycache__/*" \
  | xargs python -m py_compile 2>&1 | head -20
```

If any syntax errors appear, fix the affected files immediately before reporting completion.

---

## Step 5 — Report

Print a summary:
- Files written (path + size in lines)
- Any files skipped and why
