---
name: multi-session-research-ops
description: >-
  编排主控、独立盲审与 GPU 执行三会话闭环科研：通过 send_message 严格执行门禁审查、快/轻/全三档分流、HOLD/STOP & FIX 止损恢复与省 Token 锚点交接，杜绝自审与盲目烧卡。
---

# Multi-Session Research Orchestration Ops

Standard operating protocol for coordinating **Main Coordinator**,
**Coding Subagents**, **Independent Blind Reviewer**, and **Remote GPU Executor**
sessions with zero self-approval and zero unreviewed GPU spend.

See [references/handoff_templates.md](./references/handoff_templates.md) for
exact bootstrap commands and message templates across all gates, and
[references/recommended_workspace_layout.md](./references/recommended_workspace_layout.md)
as an optional non-blocking directory layout reference for new or reorganized projects.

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

## 1. Role Topology, Artifact Immutability & Working Language

- **Default Working Language & Plain-Language Rule (`默认工作语言与全程通俗表达`)**: **Simplified Chinese (`简体中文`)** is the default working language for Coordinator/Reviewer/Runner reports, `send_message` traffic, and user summaries. Across all research stages—topic framing (`立题讨论`), protocol review (`方案审查`), redline failure alerts (`红线报错`), experiment reporting (`实验汇报`), and user Q&A (`给用户答疑`)—all sessions MUST prioritize **plain, accessible Simplified Chinese (`通俗直白的简体中文大白话`)** to explain issues and their real impact, without dumping jargon or unexplained acronyms on the user, **until the final paper-writing stage (`直到最后撰写正式论文阶段`)** when formal academic prose applies. Code identifiers, file paths, commands, `Finding ID`s, and gate tags (`GO_PLAN` / `GO_SMOKE` / `GO_FULL` / `GO_CLOSEOUT` / `CONDITIONAL` / `STOP & FIX` / `HOLD`) remain in English.
- **Independent Reviewer Artifact Immutability (`独立评审产物只读保护`)**: Coordinator and Coding Subagents MUST treat `reviews/*.md` as **read-only**. Only the Independent Blind Reviewer creates or updates `reviews/*.md` reports; Coordinator and Coding Subagent responses MUST be written to separate `reviews/YYYY-MM-DD_*_response.md` files and never edit or overwrite the original review artifact.

| Role | Scope & Tools | Hard Prohibitions |
| :--- | :--- | :--- |
| **Main Coordinator** (Main Session) | Routes messages (`send_message`), tracks gates, enforces execution priority, summarizes verified outcomes, answers user Q&A | Never write/patch non-trivial code inline in main context (delegate to coding subagent); never self-approve gates; never fabricate unverified metrics; never edit `reviews/*.md` (write responses to `*_response.md` only) |
| **Coding Subagents** (`invoke_subagent`) | Implement code fixes, write adversarial `RED->GREEN` tests, run local CPU checks (`pytest`, `--dry-run-scan-only`), sync docs | Never push unverified diffs or launch remote GPU runs; never edit `reviews/*.md` (write remediation logs to separate `*_response.md`) |
| **Independent Blind Reviewer** (Peer Session) | Delegates clean-slate `LLM-research` audits via `invoke_subagent` on plans, pushed `commit SHA` diffs, small-N GPU smokes, and full runs; sole writer of `reviews/*.md` | Never edits implementation code directly or relies on author summaries without verifying `file:line` & outputs |
| **Remote GPU Executor** (Peer Session) | Keeps main context light for GPU keep-alive crons (`*/25`), message routing, and summaries; delegates concrete sync, `0-GPU Pre-Sync`, smoke/full launches, and result pulls/checks via `invoke_subagent` (defined via `define_subagent`, e.g., `gpu-experiment-runner`) | Never launches GPU training/eval without Coordinator's post-signoff Go; never resumes over `STOP & FIX` stale artifacts; never runs heavy multi-step execution directly in main context |

*Pair with `@skill:experiment-redline-audit` for test design and
`@skill:colab-gpu-experiment-ops` for Colab/VRAM hardware execution.*

## 2. Five-Stage Closed-Loop Gate Machine & 4-Question Substantive Sign-Off

Every Reviewer sign-off (`GO_PLAN`, `GO_SMOKE`, `GO_FULL`, `GO_CLOSEOUT`, or `CONDITIONAL`) MUST use template `(e)` in [references/handoff_templates.md](./references/handoff_templates.md) and substantively answer **all 4 mandatory sign-off questions**:

1. **Q1 — Artifact / Data Authenticity (`数据与产物真实性`)**: Verify real artifacts, logs, and manifest hashes on disk or pinned `commit SHA` (for Stage-0 `GO_PLAN`, adapt Q1 to **前置输入与问题边界核对**: verify input datasets, problem framing, and scope assumptions against source docs).
2. **Q2 — Baseline Execution & Config Parity (`基线执行与参数等价性`)**: Verify baselines ran fairly with equivalent context, prompt budget, and hyperparameters (for Stage-0 `GO_PLAN`, adapt Q2 to **基线公平性与预算核对**: verify planned baselines, compute budget, and parity controls).
3. **Q3 — Claim-Strength Alignment (`主张强度与证据对齐`)**: Explicitly declare `EXACT` vs `NARROWER`. Any narrowed claim or `User Ruling` boundary MUST state the exact downgraded scope.
4. **Q4 — Active Falsification Attempt (`主动证伪尝试`)**: Record `>= 1` concrete falsification check citing an exact `file:line` + verbatim quoted line (`> ...`) or manifest `SHA-256` hash.

1. **Stage 0 — Plan Lock (`GO_PLAN` / `Rev.N` Sign-off)**:
   - Draft/revise pre-registered protocol doc (`docs/...`) -> submit to Reviewer -> wait for Reviewer 4-question `GO_PLAN` sign-off before coding or GPU prep.
2. **Stage 1 — Subagent Implementation & `0-Compute` Proof**:
   - Delegate implementation + adversarial tests to a coding subagent (`invoke_subagent`) with exact acceptance criteria.
   - Verify **all** local `0-compute` checks pass after the final edit (`pytest`, `--dry-run-scan-only --seed <smoke_seed>`, `--cpu-mock-smoke`).
   - Commit & push clean tree to `origin/main`, record short `commit SHA` + `eval_manifest.set_sha256` + `content_manifest.set_sha256`.
   - Submit `commit SHA`, `file:line` audit map, and exact check outputs to Reviewer (`send_message`).
3. **Stage 2 — Pre-Sync, Safe Review-Window GPU Prep (`HOLD` on Pending Branch) & Written Smoke Gate (`GO_SMOKE`)**:
   - While awaiting Reviewer sign-off, the pending branch's Smoke/Full Eval remains on **`HOLD`**. First run **`0-GPU Pre-Sync`** (sync pinned `commit SHA` via `git pull --ff-only` or `git archive` + file-parity check on `.git`-free Colab runtimes, archive old artifacts, run remote `pytest` & `--dry-run-scan-only` manifest check).
   - **Safe Review-Window GPU Prep (`评审等待期防显卡空转`)**: If a GPU is already provisioned, do **not** leave it passively idle while waiting for review. Instead, run only safe prep tasks that are strictly isolated from the pending code and Holdout sets:
     1. **Cache Warmup**: Download/warm required model weights and tokenizers into local cache;
     2. **Hardware Probes**: Run real VRAM / KV-cache / chat-template / throughput probes on synthetic or public dummy inputs (e.g., verifying peak memory `<= 0.88 * VRAM` and OOM-halving batch fallback, never touching Holdout splits);
     3. **Already-Approved Frozen Work**: Run **already-approved, frozen** independent upstream assets or decoupled baselines whose code and inputs are already `GO`-locked and share no code dependency or output directory with the branch under review—and **MUST execute inside a separate isolated directory checked out at the `GO`-locked frozen commit SHA** (NEVER inside the same directory just synced to the pending unapproved `<commit_sha>`), OR only after an explicit `git diff <frozen_sha> <commit_sha>` verification proving zero shared loader/util/config changes between the frozen SHA and pending `<commit_sha>`.
   - **Hard Redlines During Review Wait**:
     - **NEVER** run the pending/unapproved branch's Smoke or Full Eval;
     - **NEVER** touch Holdout splits (avoiding `HOLDOUT_CONTAMINATION`);
     - **NEVER** `--resume` over `STOP & FIX` tainted directories.
   - **Priority Preemption & Fallback Release**: Once Reviewer issues `GO_SMOKE` / `GO_FULL`, pause or finish the current atomic prep batch cleanly and immediately switch the GPU to the `P0` approved mainline experiment. If no safe prep work exists and the review wait is long, follow `@skill:colab-gpu-experiment-ops` to stop/drop temporary fallback cards (e.g., `40GB` A100) rather than burning Compute Units (`CU`) idly.
   - If Reviewer issues `STOP & FIX` after a `0-GPU Pre-Sync`, treat that pre-synced `commit SHA` as superseded and require a fresh `0-GPU Pre-Sync` on the new fixed SHA before unlocking Smoke.
   - Only **after** Reviewer issues written `GO_SMOKE` (with all 4 substantive answers) on the exact `commit SHA`, dispatch `--smoke-n` (small sample, dedicated smoke seed) to GPU Executor.
4. **Stage 3 — Smoke Audit Gate -> Full-Scale Launch (`GO_FULL`)**:
   - Return Smoke JSON + `dev` convergence + truncation/class-balance + manifest hashes to Reviewer.
   - Only after Reviewer explicitly issues 4-question `GO_FULL` sign-off on Smoke, authorize full-scale `N>=300` (distinct eval seed, e.g., `202603`) to GPU Executor.
5. **Stage 4 — Full Run Closeout & Parallel Audits (`GO_CLOSEOUT`)**:
   - Executor reports exact persisted output paths & verified summary metrics; Reviewer conducts final 4-question `GO_CLOSEOUT` audit and updates `reviews/`.

## 3. Emergency `HOLD`, `STOP & FIX` Recovery, Deadlock Breaker & Scope Lock

Trigger immediately if Reviewer emits `STOP & FIX` OR Smoke/Executor hits a redline (`STRICT_NO_TRUNCATION_VIOLATION`, `DEV_CONVERGENCE_GATE_FAILED`, `DATA_LEAKAGE_DETECTED`, class skew, or abnormal score collapse):

1. **Immediate Freeze**: Send **`HOLD`** to GPU Executor to pause any queued full runs while keeping healthy runtime/keepalive alive.
2. **Quarantine Stale Outputs**: Move tainted directories into `outputs/.../archive_<reason>/` on both local and remote hosts; never overwrite or `--resume` over tainted checkpoints.
3. **Subagent Red->Green Patch**: Dispatch coding subagent to (a) record response in a separate `reviews/YYYY-MM-DD_*_response.md` (keeping original `reviews/*.md` strictly read-only), (b) fix root cause + add deterministic adversarial `RED->GREEN` unit test catching the exact failure mode, and (c) re-run full `0-compute` suite.
4. **Re-Audit Loop**: Push new `commit SHA` -> obtain Reviewer re-audit sign-off -> re-run `Smoke` before unlocking full scale.

### 3.1 Re-Audit Scope Lock (`复审锁范围`)

During a re-audit after `STOP & FIX`, Reviewer blocking authority is strictly locked to:
1. **(i) Prior Blocking Closure**: Whether previously raised blocking `Finding ID`s are resolved;
2. **(ii) New `git diff` Regressions**: Newly introduced **P0 or P1 regressions** within the new `git diff`;
3. **(iii) Missed Pre-Existing P0s (`origin=missed_p0`)**: Newly uncovered pre-existing **P0 scientific-integrity or correctness flaws** backed by exact `file:line` + reproducible counterexample, explicitly tagged `origin=missed_p0`.

All newly spotted pure style/documentation **P2** items and non-regression pre-existing **P1** preferences on untouched code MUST be logged as `Non-Blocking Note` and MUST NOT trigger `STOP & FIX`.

### 3.2 2-Round Deadlock Breaker (`两轮僵局熔断协议`)

- **Distinguish Regressions vs Design Deadlock**: Do NOT count fresh P0 regressions introduced by a broken patch toward deadlock. Deadlock counting applies ONLY when the **same stable `Finding ID`** (or the same core design/boundary choice) fails to converge across **2 consecutive `STOP & FIX` rounds**.
- **Freeze & Escalate**: On round 2 non-convergence of the same `Finding ID` / core disagreement, **freeze code edits**, keep GPU compute on **`HOLD`**, and issue the 4-field Disagreement Sheet (**《分歧对照单》**, template `(f)` in [references/handoff_templates.md](./references/handoff_templates.md)):
  1. `核心分歧` (Stable `Finding ID` and core point of contention)
  2. `双方证据与复现输出` (Each side's `file:line` citations and reproducible outputs)
  3. `影响边界` (Exact impact on claim validity, metrics, and downstream stages)
  4. `三选一收口路径`:
     - **(1) `0-compute` Tie-Breaker Test (`0 算力判别测试`)**: Run a deterministic CPU/analytical check that settles the dispute;
     - **(2) `CONDITIONAL (NARROWER)` Scope Narrowing / Branch Drop (`降级或砍枝`)**: Downgrade the claim boundary or drop the contested branch;
     - **(3) User Arbitration (`提交用户终裁`)**: Escalate to the user for a `User Ruling`.

### 3.3 `User Ruling` Scientific-Integrity Guardrails (`科学诚信与原话溯源边界`)

- **Allowed Domain**: `User Ruling` governs **engineering, tooling, model choice, project scope, or presentation trade-offs ONLY**.
- **Non-Waivable Empirical Redlines**: `User Ruling` is **explicitly forbidden** from waiving empirical or scientific-integrity redlines:
  - `data leakage` (数据泄露)
  - `fabricated/altered metrics` (篡改或编造指标)
  - `invalid statistical口径` (失效统计口径)
  - `undisclosed truncation or limitations` (未披露截断或局限性)
- **Mandatory Fields & `HOLD` Invariant**: Every `User Ruling` block MUST include:
  - `user_quote`: exact verbatim user quote (never misinterpret generic `"继续推进"` / `"尽快"` / `"go ahead"` as authorization to waive a finding or limitation);
  - `scope_locked`: exact locked scope or chosen trade-off;
  - `required_claim_disclosure`: mandatory disclosure text (any user-accepted limitation MUST be disclosed explicitly as `CONDITIONAL (NARROWER)`).
- While awaiting a `User Ruling`, GPU Executor MUST remain on **`HOLD`**.

## 4. Compute-Priority Scheduling, Parallel Subagent Dispatch & Waiting-Mode Deferral

When a remote GPU node is provisioned and awaiting review on the pending branch (`HOLD` on the unapproved branch), **do not leave the GPU passively idle**: dispatch **Safe Review-Window GPU Prep (`评审等待期防显卡空转`)** from Stage 2 (model/tokenizer cache warmup, dummy-input VRAM/KV-cache/throughput hardware probes, or already-`GO`-locked decoupled upstream assets/baselines with isolated output dirs and zero Holdout access) while asking Reviewer to **prioritize the blocking `commit SHA` code/smoke gate sign-off** ahead of parallel non-blocking post-hoc audit reports. Once Reviewer issues `GO_SMOKE` / `GO_FULL`, preempt prep cleanly after the current atomic batch and immediately switch the GPU to the `P0` approved mainline experiment; if no safe prep work exists during a long wait, drop temporary fallback cards (e.g., `40GB` A100) per `@skill:colab-gpu-experiment-ops` to stop wasting Compute Units (`CU`). While Coordinator is actively executing or unblocking a compute gate, Reviewer operates in **waiting mode**: archive completed non-blocking documentation/closeout reports locally in `reviews/` first and withhold sending them until the blocking GPU gate clears (avoiding interrupting Coordinator's active context).

### Priority-Ordered Parallel Subagent Dispatch

- **Parallel Dispatch on Independent Tasks**: When the Main Coordinator (默认执行会话) or Remote GPU Executor receives multiple independent tasks simultaneously, dispatch multiple `invoke_subagent` calls **in parallel** rather than serializing them—provided write targets are disjoint (or use `Workspace: "share"` / `"branch"` to avoid concurrent edits to the same file).
- **Explicit Priority Ranking (Execution / Compute / Submission)**:
  1. **P0 (Blocking Compute / Gate Fixes)**: Fixing `STOP & FIX` bugs, running Smoke/Full runs (preempting any Safe Review-Window GPU Prep cleanly on `GO_SMOKE` / `GO_FULL`), or submitting blocking `commit SHA` audits to unblock provisioned GPUs.
  2. **P1 (Pre-Sync / Safe Review-Window GPU Prep)**: `0-GPU Pre-Sync`, Safe Review-Window GPU Prep (`评审等待期防显卡空转`: cache warmup, dummy hardware VRAM/KV-cache probes, and already-`GO`-locked independent upstream/baseline runs), environment prep, and independent experiment branches.
  3. **P2 (Non-Blocking Housekeeping)**: Documentation polish, UI/tooling tasks, or historical audits (do not delay P0 dispatch or interrupt active P0 gates).

## 5. 省 Token 与降往返分级流程

1. **三档车道分流（按风险定审级，不搞一刀切）**：
   - **快车道（免盲审）**：纯 UI、文案整理或非核心单测，本地跑通验证直接闭环，不惊动独立盲审会话；
   - **轻审车道（省前审）**：边界明确的小补丁或局部修 Bug，跳过 Stage-0 方案锁，改完跑通 `0-compute` 验证后直接送复核；
   - **全套双盲（必走全门禁）**：核心架构、防泄露、GPU 烧钱主跑与统计口径改动，必须走完 Stage-0 `GO_PLAN` 与全套门禁终审。
2. **动笔前 3 秒先摸真源码参数**：出方案或派活前，先实读目标函数签名、配置字段与真实报错行号，从源头压掉因猜错参数引发的 `REVISE_PLAN` 返工轮。
3. **只传锚点不抄全文 + 轻活轻模型 + 及时清窗**：跨会话与子任务交接统一用模板 `(h)` 只传 `commit SHA` / `文件:行号` / 实测命令与计数，不粘贴整文件或长日志；只读核查优先派发轻模型；主会话接近 ~150k Token 时主动 `/compact` 或切新窗接力。
