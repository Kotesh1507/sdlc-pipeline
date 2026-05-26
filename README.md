# SDLC Skills — AI-Powered Coding Pipeline

Runs the full story-to-PR pipeline with one command: `/pipeline <JIRA-KEY>`

---

## Setup (one-time per developer)

### 1. Clone this repo

```bash
git clone https://github.com/Kotesh1507/sdlc ~/sdlc
```

### 2. Configure MCP secrets

Copy the example config and fill in your tokens:

```bash
cp .mcp.json.example .mcp.json
```

Then edit `.mcp.json` and replace the placeholders:

| Placeholder | What to put |
|-------------|-------------|
| `ghp_YOUR_TOKEN_HERE` | Your GitHub Personal Access Token (`repo` + `workflow` scopes) |
| `us-east-1` | Your AWS region (if using AWS MCP) |

> `.mcp.json` is git-ignored — it will never be committed.

### 3. Set your GitHub token as an environment variable

**Windows (PowerShell):**
```powershell
[System.Environment]::SetEnvironmentVariable("GITHUB_PERSONAL_ACCESS_TOKEN", "ghp_your_token", "User")
```

**Mac/Linux:**
```bash
echo 'export GITHUB_PERSONAL_ACCESS_TOKEN=ghp_your_token' >> ~/.zshrc
source ~/.zshrc
```

### 4. Install Python dependencies

```bash
pip install -r scripts/requirements.txt
```

### 5. Open Claude Code in this folder

```bash
claude .
```

---

## Usage

```
/pipeline AT-2
```

That's it. The pipeline will:
1. Fetch the Jira story
2. Generate an implementation plan
3. Write all code files
4. Run 6 test gates (compile → LLM eval)
5. Push a GitHub PR
6. Update the Jira story to In Progress

---

## Generating a GitHub Personal Access Token

1. Go to GitHub → Settings → Developer settings → Personal access tokens → Generate new token
2. Select scopes: **`repo`** (all) + **`workflow`**
3. Copy the token and set it as shown in Step 3 above

---

## Folder Structure

```
.claude/commands/     ← Pipeline skills (fetch-story, plan, build, test, fix, push-pr)
scripts/              ← Helper scripts (parse_story.py, run_gates.sh, run_llm_eval.py)
.mcp.json.example     ← Template for MCP config (copy to .mcp.json and fill in tokens)
.mcp.json             ← Your local secrets (git-ignored, never committed)
```
