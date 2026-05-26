Run the full automated coding pipeline for Jira story $ARGUMENTS.

Story key: $ARGUMENTS
Workspace: C:/tmp/pipeline/$ARGUMENTS
Scripts directory: ./scripts  (relative to the SDLC-Skills repo root)

MCP connections used:
- Jira  → mcp__claude_ai_Atlassian__* tools (already connected)
- GitHub → mcp__github__* tools (requires GITHUB_PERSONAL_ACCESS_TOKEN env var)

---

## EXECUTION RULES — READ FIRST

**This pipeline must run all 7 steps in one unbroken execution. Do NOT stop, pause, or
ask the user for input between steps under any circumstances.**

- After each step completes, immediately begin the next step without waiting for user
  confirmation, approval, or "go ahead".
- Do NOT invoke sub-skills (e.g. `/plan`, `/build`, `/test`) via the Skill tool.
  Instead, read each command file directly with the Read tool and execute its
  instructions inline in the current run.
- Do NOT present intermediate summaries as a stopping point — print a one-line
  progress note and continue.
- The ONLY valid reasons to stop mid-pipeline are:
  1. Pre-flight check fails (GITHUB_PERSONAL_ACCESS_TOKEN missing)
  2. `parse_story.py` exits non-zero
  3. Data source fetch fails (Step 1.5)
  4. Retry count reaches 5 (Step 5 retry loop)

---

## Pre-flight check

```bash
if [ -z "$GITHUB_PERSONAL_ACCESS_TOKEN" ]; then
  echo "ERROR: GITHUB_PERSONAL_ACCESS_TOKEN is not set."
  echo "Add it to your shell profile: export GITHUB_PERSONAL_ACCESS_TOKEN=ghp_..."
  exit 1
fi
echo "GitHub PAT: present"
```

If the check fails, stop immediately and tell the user to set the env var.

---

## Step 1 — Fetch Story

Create the workspace directory:
```bash
mkdir -p C:/tmp/pipeline/$ARGUMENTS
```

Call the mcp__claude_ai_Atlassian__getJiraIssue tool with issueIdOrKey = "$ARGUMENTS".

Take the complete JSON response returned by the tool and write it verbatim to
`C:/tmp/pipeline/$ARGUMENTS/story_raw.json` using the Write tool.

Then run:
```bash
python scripts/parse_story.py C:/tmp/pipeline/$ARGUMENTS/story_raw.json
```

This produces `C:/tmp/pipeline/$ARGUMENTS/story.json`.

If parse_story.py fails, stop and report the exact error to the user.

Read `C:/tmp/pipeline/$ARGUMENTS/story.json` and note these fields for use in later steps:
- `pipeline_config.repo_url`
- `pipeline_config.branch`
- `pipeline_config.run_cmd`
- `pipeline_config.test_base_url`
- `pipeline_config.stack`
- `pipeline_config.data_source` (may be absent or empty)

---

## Step 1.5 — Fetch Cloud Data Source (if present)

Check `pipeline_config.data_source` in story.json. If it is empty or absent, skip this step entirely.

If present, determine the URI scheme and fetch the file:

**s3:// URIs** — use the AWS CLI:
```bash
aws s3 cp "<data_source_uri>" C:/tmp/pipeline/$ARGUMENTS/data_source.json
```

If the fetched file is not JSON (e.g. the URI ends in `.yaml`, `.sql`, `.csv`, `.txt`), rename it with the correct extension:
```bash
# example for YAML
aws s3 cp "<data_source_uri>" C:/tmp/pipeline/$ARGUMENTS/data_source.yaml
```
Always save the file under `C:/tmp/pipeline/$ARGUMENTS/data_source.<ext>`.

On success, print: `Data source fetched: <uri>`

On failure (CLI not installed, credentials missing, bucket not found), stop the pipeline and report:
```
ERROR: Could not fetch data_source "<uri>"
AWS error: <error message>
Fix: ensure AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, and AWS_DEFAULT_REGION are set,
     and the IAM user has s3:GetObject on the bucket.
```

---

## Step 2 — Set Up Workspace and Clone Repository

Run:
```bash
bash scripts/setup_venv.sh $ARGUMENTS
```

Clone or update the repository at `C:/tmp/pipeline/$ARGUMENTS/repo`:

If the directory already exists and is a git repo for the same remote URL, update it instead of re-cloning:
```bash
cd C:/tmp/pipeline/$ARGUMENTS/repo
git fetch origin
git checkout <branch> 2>/dev/null || git checkout -b <branch>
git reset --hard origin/<branch> 2>/dev/null || true
```

If the directory does not exist (or is not a git repo), clone fresh:
```bash
git clone <repo_url> C:/tmp/pipeline/$ARGUMENTS/repo
cd C:/tmp/pipeline/$ARGUMENTS/repo && git checkout <branch> 2>/dev/null || git checkout -b <branch>
```

If the repo is private, inject the GitHub token in the clone URL:
```bash
git clone https://<GH_TOKEN>@github.com/<org>/<repo>.git C:/tmp/pipeline/$ARGUMENTS/repo
```

If cloning fails completely, create an empty repo scaffold instead:
```bash
mkdir -p C:/tmp/pipeline/$ARGUMENTS/repo/tests
cd C:/tmp/pipeline/$ARGUMENTS/repo && git init && git checkout -b feature/$ARGUMENTS-auto
```

---

## Step 3 — Generate Implementation Plan

Read the file `.claude/commands/plan.md` using the Read tool and execute its instructions
inline for story key $ARGUMENTS. Do NOT invoke the `/plan` skill.

When the plan is written to `plan.json`, print one line: `Step 3 complete — plan written.`
Then immediately continue to Step 4 without pausing.

---

## Step 4 — Build Implementation

Read the file `.claude/commands/build.md` using the Read tool and execute its instructions
inline for story key $ARGUMENTS. Do NOT invoke the `/build` skill.

When all files are written and compile-checked, print one line: `Step 4 complete — files written.`
Then immediately continue to Step 5 without pausing.

---

## Step 5 — Test with Automatic Retry Loop

Activate the venv:
```bash
source C:/tmp/pipeline/$ARGUMENTS/venv/bin/activate 2>/dev/null || true
```

Read the file `.claude/commands/test.md` using the Read tool and execute its instructions
inline for story key $ARGUMENTS. Do NOT invoke the `/test` skill.

**If test.md reports failure:**

1. Read `C:/tmp/pipeline/$ARGUMENTS/retry_count` to get the current count (0 if file does not exist).
2. If `retry_count >= 5`:
   - Read `C:/tmp/pipeline/$ARGUMENTS/test_results.json` for the failure details.
   - Call mcp__claude_ai_Atlassian__addCommentToJiraIssue on $ARGUMENTS with body:
     "Automated pipeline stopped after 5 retry attempts.
     Last failure — Gate: <last_gate>, File: <failing_file>
     Error: <error>"
   - Stop the pipeline and report the failure to the user.
3. If `retry_count < 5`:
   - Read `.claude/commands/fix.md` using the Read tool and execute its instructions inline for story key $ARGUMENTS. Do NOT invoke the `/fix` skill.
   - Re-run `.claude/commands/test.md` instructions inline.
   - Repeat this fix/test cycle until all gates pass or retry_count reaches 5.

---

## Step 6 — Push Pull Request

Once all gates pass, read `.claude/commands/push-pr.md` using the Read tool and execute its
instructions inline for story key $ARGUMENTS. Do NOT invoke the `/push-pr` skill.

Save the returned PR URL. Print one line: `Step 6 complete — PR created.`
Then immediately continue to Step 7 without pausing.

---

## Step 7 — Update Jira

Fetch available transitions using mcp__claude_ai_Atlassian__getTransitionsForJiraIssue for $ARGUMENTS.

Find the transition whose name contains "In Review", "In Progress", or "Review" (case-insensitive).
Apply it using mcp__claude_ai_Atlassian__transitionJiraIssue.

Post a final comment on $ARGUMENTS using mcp__claude_ai_Atlassian__addCommentToJiraIssue:
```
Pipeline complete ✓
PR: <pr_url>
Gates passed: all 6
Story: $ARGUMENTS
```

Report the PR URL to the user.
