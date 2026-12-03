# Multi-Session Handoff Templates

Concise, ready-to-send bootstrap commands and message templates for
`multi-session-research-ops`. Replace bracketed placeholders (`<project_name>`,
`<reviewer_session_id>`, `<gpu_session_id>`, `<commit_sha>`, `<smoke_seed>`,
`<eval_seed>`) before sending. Never embed raw secrets, tokens, or unverified claims.

---

## (0) New Project 3-Session Bootstrap (`@skill:conversations`)

Run from the **current main window** (`$ANTIGRAVITY_CONVERSATION_ID`, running on
**Hydrogen High** / `gemini-4-hydrogen-high`). If the window belongs to a
project (`$ANTIGRAVITY_PROJECT_ID` is non-empty), include
`"projectId": "$ANTIGRAVITY_PROJECT_ID"` in `ListConversations` /
`CreateConversation`; otherwise omit `"projectId"` (never pass `""`). If the
sandbox blocks `http://$ANTIGRAVITY_LS_ADDRESS`, rerun only the `curl` call
outside the sandbox.

### Step 1–2: Check Existing Peers & Optional Main-Window Tagging

```bash
set -euo pipefail

# 1. Check existing conversations in this project to avoid duplicating peers
PAYLOAD=$(python3 -c '
import json, os
payload = {"pageSize": 20, "includeArchived": False}
pid = os.environ.get("ANTIGRAVITY_PROJECT_ID", "")
if pid:
    payload["projectId"] = pid
print(json.dumps(payload, ensure_ascii=False))
')
curl -sS -X POST \
  "http://$ANTIGRAVITY_LS_ADDRESS/product.v1.ConversationService/ListConversations" \
  -H "Content-Type: application/json" \
  -H "Connect-Protocol-Version: 1" \
  -H "x-antigravity-csrf-token: $ANTIGRAVITY_CSRF_TOKEN" \
  -d "$PAYLOAD"

# 2. Optional: label current main window as Coordinator Hub
PAYLOAD=$(PROJECT_NAME='<project_name>' python3 -c '
import json, os
payload = {
    "conversationId": os.environ["ANTIGRAVITY_CONVERSATION_ID"],
    "annotations": {
        "title": os.environ["PROJECT_NAME"] + " | Coordinator Hub",
        "tags": ["research-coordinator"],
    },
}
print(json.dumps(payload, ensure_ascii=False))
')
curl -sS -X POST \
  "http://$ANTIGRAVITY_LS_ADDRESS/product.v1.ConversationService/UpdateConversation" \
  -H "Content-Type: application/json" \
  -H "Connect-Protocol-Version: 1" \
  -H "x-antigravity-csrf-token: $ANTIGRAVITY_CSRF_TOKEN" \
  -d "$PAYLOAD"
```

### Step 3a: Spawn `评审会话 (Blind Reviewer)`

```bash
set -euo pipefail

PAYLOAD=$(PROJECT_NAME='<project_name>' python3 -c '
import json, os
name = os.environ["PROJECT_NAME"]
coord_id = os.environ["ANTIGRAVITY_CONVERSATION_ID"]
payload = {
    "title": name + " | 评审会话 (Blind Reviewer)",
    "model": "gemini-4-neon-high",
    "tags": ["research-reviewer"],
    "prompt": [{
        "text": (
            f"You are the Independent Blind Reviewer (评审会话) for {name}. "
            f"Coordinator conversation ID: {coord_id}. "
            "Enforce @skill:experiment-redline-audit and LLM-research rules: "
            "delegate clean-slate audits via invoke_subagent on plans, pushed commit SHAs, "
            "file:line diffs, and small-N smokes; maintain reviews/ ledgers; issue written "
            f"GO_SMOKE / GO_FULL or STOP & FIX gates via send_message to {coord_id}. "
            "In waiting mode while Coordinator executes GPU gates, archive non-blocking doc "
            "closeout reports locally and withhold sending until blocking gates clear. "
            "Never edit implementation code directly. Acknowledge readiness to Coordinator now."
        )
    }],
}
pid = os.environ.get("ANTIGRAVITY_PROJECT_ID", "")
if pid:
    payload["projectId"] = pid
print(json.dumps(payload, ensure_ascii=False))
')
curl -sS -X POST \
  "http://$ANTIGRAVITY_LS_ADDRESS/product.v1.ConversationService/CreateConversation" \
  -H "Content-Type: application/json" \
  -H "Connect-Protocol-Version: 1" \
  -H "x-antigravity-csrf-token: $ANTIGRAVITY_CSRF_TOKEN" \
  -d "$PAYLOAD"
# Save returned .conversation.id as <reviewer_session_id>
```

### Step 3b: Spawn `实验会话 (GPU Experiment Runner)`

```bash
set -euo pipefail

PAYLOAD=$(PROJECT_NAME='<project_name>' python3 -c '
import json, os
name = os.environ["PROJECT_NAME"]
coord_id = os.environ["ANTIGRAVITY_CONVERSATION_ID"]
payload = {
    "title": name + " | 实验会话 (GPU Experiment Runner)",
    "model": "gemini-4-hydrogen-high",
    "tags": ["research-gpu-runner"],
    "prompt": [{
        "text": (
            f"You are the Remote GPU Experiment Runner (实验会话) for {name}. "
            f"Coordinator conversation ID: {coord_id}. "
            "Keep your main context focused on GPU keep-alive crons, message routing, "
            "and verified summaries, delegating concrete remote sync, 0-GPU pre-sync, "
            "smoke/full runs, and result pulls/checks via invoke_subagent. Follow "
            "@skill:colab-gpu-experiment-ops for GPU provisioning/keep-alive, pinned "
            "commit SHA sync (git pull --ff-only or git archive parity sync), smoke-first "
            "+ atomic .jsonl (--resume) execution, and strict HOLD obedience. Never launch "
            "GPU training/eval without Coordinator written Go after Blind Reviewer sign-off, "
            "and never resume over STOP & FIX tainted artifacts. Acknowledge readiness "
            f"(currently HOLD) to Coordinator via send_message to {coord_id}."
        )
    }],
}
pid = os.environ.get("ANTIGRAVITY_PROJECT_ID", "")
if pid:
    payload["projectId"] = pid
print(json.dumps(payload, ensure_ascii=False))
')
curl -sS -X POST \
  "http://$ANTIGRAVITY_LS_ADDRESS/product.v1.ConversationService/CreateConversation" \
  -H "Content-Type: application/json" \
  -H "Connect-Protocol-Version: 1" \
  -H "x-antigravity-csrf-token: $ANTIGRAVITY_CSRF_TOKEN" \
  -d "$PAYLOAD"
# Save returned .conversation.id as <gpu_session_id>
```

---

## (a) Coding Subagent Dispatch Brief (`invoke_subagent`)

```text
Role: <concise_role_e.g._Redline_Patch_Implementer>
Workspace: <repo_path>

Scope & Boundaries:
- Target files: <file_paths_or_modules>
- Do NOT modify: <frozen_files_or_unrelated_tests>
- Root cause / spec: <1-3_lines_linking_to_doc_or_review_item>

Adversarial RED->GREEN Acceptance Criteria:
1. Add/update deterministic counterexample test `<test_file>::<test_name>` that
   FAILS before the fix (proving the exact bug/leak/truncation mode is caught)
   and PASSES after the fix.
2. <Additional functional or manifest-invariance criterion>

Required 0-GPU Verification Commands (run AFTER final edit):
- `<venv>/bin/pytest -v`
- `<venv>/bin/python <script> --dry-run-scan-only --seed <smoke_seed>`
- `<venv>/bin/python <script> --cpu-mock-smoke`

Return:
- Exact changed `file:line` summary, full pass/fail counts from post-edit runs,
  and whether working tree is clean/committed (`<commit_sha>`).
```

---

## (b) Reviewer `commit SHA` Submission (`send_message` -> `<reviewer_session_id>`)

```text
[GATE AUDIT REQUEST] Stage <1|3> — Commit `<commit_sha>` on `<branch>`

Target Protocol / Review Item: `<docs/...>` / `<reviews/...>`
Pinned Commit SHA: `<commit_sha>` (pushed to `origin/<branch>`)

Changed `file:line` Map:
- `<path/to/code.py>:<Lstart>-<Lend>` — <what changed and why>
- `<path/to/test_redlines.py>:<Lstart>-<Lend>` — <RED->GREEN adversarial test>
- `<reviews/YYYY-MM-DD_*_response.md>:<Lstart>-<Lend>` — <remediation ledger>

Post-Edit 0-GPU Verified Checks:
- `pytest`: `<passed>/<total> passed` (exact command: `<cmd>`)
- `--dry-run-scan-only --seed <smoke_seed>`: `PASS` (`0` leaks / `0` syntax errors)
- `eval_manifest.set_sha256`: `<sha256_or_prefix>`
- `content_manifest.set_sha256`: `<sha256_or_prefix>`

Requested Decision:
- Please audit `<commit_sha>` directly against code & outputs and reply with
  written sign-off (`GO_SMOKE` / `GO_FULL`) or `STOP & FIX`.
```

---

## (c) GPU Executor Four-State Dispatch (`send_message` -> `<gpu_session_id>`)

### State 1: `HOLD` (Freeze GPU Spend)

```text
[STATE: HOLD] Do NOT launch or resume any GPU training/eval jobs.
Reason: <awaiting_reviewer_signoff_or_STOP_AND_FIX>
Actions allowed while on HOLD:
- Keep healthy runtime/keepalive alive (no paid benchmark compute).
- If tainted outputs exist from `<old_commit_sha>`, quarantine them to
  `<outputs_dir>/archive_<reason>/` — never overwrite or `--resume` over them.
```

### State 2: `0-GPU Pre-Sync` (Idle Prep While on `HOLD`)

```text
[STATE: 0-GPU PRE-SYNC | GPU COMPUTE STILL ON HOLD]
Pinned Target: `<commit_sha>` (reviewer audit in progress; do NOT run GPU evals yet)
Delegate via `invoke_subagent` (run only 0-GPU prep steps):
1. Archive any prior tainted outputs to `<outputs_dir>/archive_<reason>/`.
2. Sync remote code cleanly to `<commit_sha>`:
   - If remote workspace has `.git`: `git fetch origin && git checkout <branch> && git pull --ff-only` -> confirm `HEAD == <commit_sha>`.
   - If remote Colab workspace has no `.git` (e.g. `/content/<repo>`): upload/extract `git archive <commit_sha>` and verify 100% file parity (0 mismatches) against local `<commit_sha>`.
3. Run `<python_or_venv> -m pytest -q` and `--dry-run-scan-only --seed <smoke_seed>` -> verify `eval_manifest.set_sha256` & `content_manifest.set_sha256` match `<sha256>`.
4. Confirm VRAM / cached model weights ready and report readiness while staying on HOLD.
```

### State 3: `Smoke-Gate Launch` (Post-Reviewer `commit SHA` Sign-off)

```text
[STATE: SMOKE-GATE LAUNCH] Reviewer `<reviewer_session_id>` signed off `<commit_sha>`.
Confirm `HEAD == <commit_sha>`, then run ONLY the small-N smoke:
- Command: `<cmd> --smoke-n <N_smoke> --seed <smoke_seed> --output-dir <smoke_out_dir>`
Return for Smoke Audit before scaling:
- Exact output JSON/JSONL paths
- `dev` convergence & loss/acc metrics
- Truncation count (`0` expected if strict), class balance, and manifest SHA256 hashes
```

### State 4: `Full-Scale Launch` (Post-Reviewer Smoke Sign-off)

```text
[STATE: FULL-SCALE LAUNCH] Reviewer `<reviewer_session_id>` signed off Smoke on `<commit_sha>`.
Authorize full-scale run with distinct evaluation seed:
- Command: `<cmd> --n <N_full> --seed <eval_seed> --output-dir <full_out_dir> --resume`
(Ensure `--output-dir` is clean or strictly scoped to `<commit_sha>`, never tainted `archive_*`.)
Report exact persisted paths, per-arm counts, truncation rates, and verified summary metrics on completion.
```

---

## (d) Compute-Priority Escalation Note (`send_message` -> `<reviewer_session_id>`)

```text
[COMPUTE-PRIORITY ESCALATION] GPU Executor `<gpu_session_id>` is provisioned and idle on HOLD.

Blocking Item: Stage <1|3> sign-off for `<commit_sha>` (`<smoke_or_code_gate>`).
0-GPU Pre-Sync Status: `HEAD == <commit_sha>` verified; remote `pytest` & manifest checks passed.

Request:
- Please prioritize auditing the blocking `<commit_sha>` gate ahead of parallel
  non-blocking historical/documentation audits so provisioned compute does not
  sit idle while maintaining full `LLM-research` redline verification.
```
