#!/usr/bin/env bash
# Run the six-gate quality pyramid against a generated repo.
#
# Usage:   bash scripts/run_gates.sh <repo_dir>
# Returns: 0 if all gates pass; gate number (1-6) on first failure.
#
# Gate 1 — Python compile check
# Gate 2 — Dependency install
# Gate 3 — Unit tests        (skipped if tests/test_unit.py absent)
# Gate 4 — Integration tests (skipped if tests/test_integration.py absent)
# Gate 5 — Contract tests    (skipped if tests/test_contract.py absent)
# Gate 6 — LLM evaluation suite (8 evaluator types)

set -euo pipefail

REPO="${1:?Usage: run_gates.sh <repo_dir>}"
REPO="$(cd "$REPO" && pwd)"   # absolute path

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "======================================================"
echo "  PIPELINE TEST GATES"
echo "  Repo: $REPO"
echo "======================================================"

# ------------------------------------------------------------------
# Gate 1 — Compile
# ------------------------------------------------------------------
echo ""
echo "--- Gate 1: Compile ---"

PY_FILES=$(find "$REPO" -name "*.py" \
    ! -path "*/.git/*" \
    ! -path "*/__pycache__/*" \
    ! -path "*/node_modules/*" \
    ! -path "*/.venv/*" \
    ! -path "*/venv/*")

if [ -z "$PY_FILES" ]; then
    echo "No Python files found. Skipping compile check."
else
    COMPILE_ERRORS=0
    while IFS= read -r pyfile; do
        if ! python -m py_compile "$pyfile" 2>&1; then
            COMPILE_ERRORS=$((COMPILE_ERRORS + 1))
        fi
    done <<< "$PY_FILES"

    if [ "$COMPILE_ERRORS" -gt 0 ]; then
        echo "GATE 1 FAILED: $COMPILE_ERRORS compile error(s)"
        exit 1
    fi
fi
echo "Gate 1 passed."

# ------------------------------------------------------------------
# Gate 2 — Dependencies
# ------------------------------------------------------------------
echo ""
echo "--- Gate 2: Dependencies ---"

if [ -f "$REPO/requirements.txt" ]; then
    pip install -r "$REPO/requirements.txt" -q 2>&1 || {
        echo "GATE 2 FAILED: dependency install error"
        exit 2
    }
    echo "Gate 2 passed."
else
    echo "No requirements.txt — skipping."
fi

# ------------------------------------------------------------------
# Gate 3 — Unit Tests
# ------------------------------------------------------------------
echo ""
echo "--- Gate 3: Unit Tests ---"

if [ -f "$REPO/tests/test_unit.py" ]; then
    pytest "$REPO/tests/test_unit.py" -q 2>&1 || {
        echo "GATE 3 FAILED"
        exit 3
    }
    echo "Gate 3 passed."
else
    echo "No tests/test_unit.py — skipping."
fi

# ------------------------------------------------------------------
# Gate 4 — Integration Tests
# ------------------------------------------------------------------
echo ""
echo "--- Gate 4: Integration Tests ---"

if [ -f "$REPO/tests/test_integration.py" ]; then
    pytest "$REPO/tests/test_integration.py" -q 2>&1 || {
        echo "GATE 4 FAILED"
        exit 4
    }
    echo "Gate 4 passed."
else
    echo "No tests/test_integration.py — skipping."
fi

# ------------------------------------------------------------------
# Gate 5 — Contract Tests
# ------------------------------------------------------------------
echo ""
echo "--- Gate 5: Contract Tests ---"

if [ -f "$REPO/tests/test_contract.py" ]; then
    pytest "$REPO/tests/test_contract.py" -q 2>&1 || {
        echo "GATE 5 FAILED"
        exit 5
    }
    echo "Gate 5 passed."
else
    echo "No tests/test_contract.py — skipping."
fi

# ------------------------------------------------------------------
# Gate 6 — LLM Evaluation Suite
# ------------------------------------------------------------------
echo ""
echo "--- Gate 6: LLM Evaluation Suite ---"

python "$SCRIPT_DIR/run_llm_eval.py" "$REPO" 2>&1 || {
    echo "GATE 6 FAILED"
    exit 6
}
echo "Gate 6 passed."

echo ""
echo "======================================================"
echo "  ALL GATES PASSED"
echo "======================================================"
exit 0
