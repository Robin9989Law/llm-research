---
name: multi-session-research-ops
description: >-
  Orchestrates closed-loop multi-session ML/LLM research execution across a
  Main Coordinator (delegating code edits to subagents and answering the user),
  an Independent Blind Reviewer session, and a Remote GPU Executor session.
  Use when running multi-session research pipelines, enforcing plan/code/smoke
  review gates via send_message, issuing HOLD/STOP & FIX recoveries, or
  prioritizing GPU-unblocking audits under LLM-research.
---

# Multi-Session Research Orchestration Ops

Standard operating protocol for coordinating **Main Coordinator**,
**Coding Subagents**, **Independent Blind Reviewer**, and **Remote GPU Executor**
sessions with zero self-approval and zero unreviewed GPU spend.

See [references/handoff_templates.md](./references/handoff_templates.md) for
exact bootstrap commands and message templates across all gates.

## 0. New Project 3-Session Bootstrap (`@skill:conversations`)

When starting a new research project, turn the current main window into the
Coordinator and spawn two standalone peer sessions via `ConversationService`
(`http://$ANTIGRAVITY_LS_ADDRESS/product.v1.ConversationService/<Method>` with
`x-antigravity-csrf-token: $ANTIGRAVITY_CSRF_TOKEN`, `Content-Type: application/json`,
`Connect-Protocol-Version: 1`):

1. **Deduplicate First (`ListConversations`)**: Query `ListConversations` with
   `"projectId": "$ANTIGRAVITY_PROJECT_ID"` when `$ANTIGRAVITY_PROJECT_ID` is
   non-empty (omit `projectId` in standalone windows; `"includeArchived": false`)
   before creating peers so resumed projects do not spawn duplicate
   Reviewer/Runner tabs.
2. **Lock Main Window (`$ANTIGRAVITY_CONVERSATION_ID`)**: Immediately treat the
   current main window as the **Main Coordinator / Execution-Orchestration Hub**
   (user Q&A, `send_message` routing, `invoke_subagent` coding delegation),
   defaulting to **Hydrogen High** (`gemini-4-hydrogen-high`; if currently on
   another model, remind the user to switch the UI model selector before
   starting). Optionally label it via `UpdateConversation` (`title`, `tags`).
3. **Spawn Two Peer Conversations (`CreateConversation`)**: Call
   `CreateConversation` with `"projectId": "$ANTIGRAVITY_PROJECT_ID"` (when
   non-empty), `title`, `model`, `tags`, and an initial `prompt`
   (`[{"text": "..."}]`) embedding Coordinator's `$ANTIGRAVITY_CONVERSATION_ID`,
   and record both returned `conversation.id`s:
   - **Blind Reviewer (`评审会话`)**: Spawn with `"model": "gemini-4-neon-high"`
     (**Neon High**); assigned adversarial `LLM-research` review, `reviews/`
     ledger maintenance, and `STOP & FIX` / `GO` gates.
   - **GPU Experiment Runner (`实验会话`)**: Spawn with
     `"model": "gemini-4-hydrogen-high"` (**Hydrogen High**); assigned GPU
     provisioning & keep-alive (`@skill:colab-gpu-experiment-ops`), clean
     `commit SHA` sync, smoke-first + atomic `.jsonl` execution, and strict
     `HOLD` obedience.
4. **Sandbox Retry Rule**: If the terminal sandbox blocks the localhost HTTP call
   (connection refused or `"Port ... not allowed for HTTP"` / HTTP 403), rerun
   only that `curl` command outside the sandbox.

## 1. Role Topology & Hard Boundaries

| Role | Scope & Tools | Hard Prohibitions |
| :--- | :--- | :--- |
| **Main Coordinator** (Main Session) | Routes messages (`send_message`), tracks gates, enforces execution priority, summarizes verified outcomes, answers user Q&A | Never write/patch non-trivial code inline in main context (delegate to coding subagent); never self-approve gates; never fabricate unverified metrics |
| **Coding Subagents** (`invoke_subagent`) | Implement code fixes, write adversarial `RED->GREEN` tests, run local CPU checks (`pytest`, `--dry-run-scan-only`), sync docs | Never push unverified diffs or launch remote GPU runs |
| **Independent Blind Reviewer** (Peer Session) | Delegates clean-slate `LLM-research` audits via `invoke_subagent` on plans, pushed `commit SHA` diffs, small-N GPU smokes, and full runs; archives `reviews/*.md` | Never edits implementation code directly or relies on author summaries without verifying `file:line` & outputs |
| **Remote GPU Executor** (Peer Session) | Keeps main context light for GPU keep-alive crons (`*/25`), message routing, and summaries; delegates concrete sync, `0-GPU Pre-Sync`, smoke/full launches, and result pulls/checks via `invoke_subagent` (defined via `define_subagent`, e.g., `gpu-experiment-runner`) | Never launches GPU training/eval without Coordinator's post-signoff Go; never resumes over `STOP & FIX` stale artifacts; never runs heavy multi-step execution directly in main context |

*Pair with `@skill:experiment-redline-audit` for test design and
`@skill:colab-gpu-experiment-ops` for Colab/VRAM hardware execution.*

## 2. Five-Stage Closed-Loop Gate Machine

1. **Stage 0 — Plan Lock (`Rev.N` Sign-off)**:
   - Draft/revise pre-registered protocol doc (`docs/...`) -> submit to Reviewer -> wait for Reviewer sign-off before coding or GPU prep.
2. **Stage 1 — Subagent Implementation & `0-Compute` Proof**:
   - Delegate implementation + adversarial tests to a coding subagent (`invoke_subagent`) with exact acceptance criteria.
   - Verify **all** local `0-compute` checks pass after the final edit (`pytest`, `--dry-run-scan-only --seed <smoke_seed>`, `--cpu-mock-smoke`).
   - Commit & push clean tree to `origin/main`, record short `commit SHA` + `eval_manifest.set_sha256` + `content_manifest.set_sha256`.
   - Submit `commit SHA`, `file:line` audit map, and exact check outputs to Reviewer (`send_message`).
3. **Stage 2 — Pre-GPU Idle Prep (`HOLD`) & Written Smoke Gate**:
   - While awaiting Reviewer sign-off, GPU Executor remains on **`HOLD`** for GPU compute. Optionally dispatch **`0-GPU Pre-Sync`** (sync pinned `commit SHA` via `git pull --ff-only` or `git archive` + file-parity check on `.git`-free Colab runtimes, archive old artifacts, run remote `pytest` & `--dry-run-scan-only` manifest check, confirm VRAM/model cache) so execution starts immediately on sign-off.
   - If Reviewer issues `STOP & FIX` after a `0-GPU Pre-Sync`, treat that pre-synced `commit SHA` as superseded and require a fresh `0-GPU Pre-Sync` on the new fixed SHA before unlocking Smoke.
   - Only **after** Reviewer signs off the exact `commit SHA`, dispatch `--smoke-n` (small sample, dedicated smoke seed) to GPU Executor.
4. **Stage 3 — Smoke Audit Gate -> Full-Scale Launch**:
   - Return Smoke JSON + `dev` convergence + truncation/class-balance + manifest hashes to Reviewer.
   - Only after Reviewer explicitly signs off Smoke, authorize full-scale `N>=300` (distinct eval seed, e.g., `202603`) to GPU Executor.
5. **Stage 4 — Full Run Closeout & Parallel Audits**:
   - Executor reports exact persisted output paths & verified summary metrics; Reviewer conducts final closeout audit and updates `reviews/`.

## 3. Emergency `HOLD` & `STOP & FIX` Recovery Protocol

Trigger immediately if Reviewer emits `STOP & FIX` OR Smoke/Executor hits a redline (`STRICT_NO_TRUNCATION_VIOLATION`, `DEV_CONVERGENCE_GATE_FAILED`, `DATA_LEAKAGE_DETECTED`, class skew, or abnormal score collapse):

1. **Immediate Freeze**: Send **`HOLD`** to GPU Executor to pause any queued full runs while keeping healthy runtime/keepalive alive.
2. **Quarantine Stale Outputs**: Move tainted directories into `outputs/.../archive_<reason>/` on both local and remote hosts; never overwrite or `--resume` over tainted checkpoints.
3. **Subagent Red->Green Patch**: Dispatch coding subagent to (a) archive/verify response doc (`reviews/YYYY-MM-DD_*_response.md`), (b) fix root cause + add deterministic adversarial `RED->GREEN` unit test catching the exact failure mode, and (c) re-run full `0-compute` suite.
4. **Re-Audit Loop**: Push new `commit SHA` -> obtain Reviewer re-audit sign-off -> re-run `Smoke` before unlocking full scale.

## 4. Compute-Priority Scheduling, Parallel Subagent Dispatch & Waiting-Mode Deferral

When a remote GPU node is provisioned and sitting idle on `HOLD`, ask Reviewer to **prioritize the blocking `commit SHA` code/smoke gate sign-off** ahead of parallel non-blocking post-hoc audit reports, preventing paid compute idle waste without ever bypassing a correctness gate. While Coordinator is actively executing or unblocking a compute gate, Reviewer operates in **waiting mode**: archive completed non-blocking documentation/closeout reports locally in `reviews/` first and withhold sending them until the blocking GPU gate clears (avoiding interrupting Coordinator's active context).

### Priority-Ordered Parallel Subagent Dispatch

- **Parallel Dispatch on Independent Tasks**: When the Main Coordinator (默认执行会话) or Remote GPU Executor receives multiple independent tasks simultaneously, dispatch multiple `invoke_subagent` calls **in parallel** rather than serializing them—provided write targets are disjoint (or use `Workspace: "share"` / `"branch"` to avoid concurrent edits to the same file).
- **Explicit Priority Ranking (Execution / Compute / Submission)**:
  1. **P0 (Blocking Compute / Gate Fixes)**: Fixing `STOP & FIX` bugs, running Smoke/Full runs, or submitting blocking `commit SHA` audits to unblock provisioned GPUs.
  2. **P1 (Pre-Sync / Parallel Experiment Prep)**: `0-GPU Pre-Sync`, environment prep, and independent experiment branches.
  3. **P2 (Non-Blocking Housekeeping)**: Documentation polish, UI/tooling tasks, or historical audits (do not delay P0 dispatch or interrupt active P0 gates).
