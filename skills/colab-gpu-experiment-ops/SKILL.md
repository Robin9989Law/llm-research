---
name: colab-gpu-experiment-ops
description: >-
  Executes the user's preferred ML/LLM experiment execution workflow and
  multi-account Google Colab GPU operations (MCP + colab CLI state isolation,
  G4/A100/H100 provisioning, >=80% utilization tuning, Blackwell FP64 vs A100
  TTFT hardware isolation, 25-min daemon keep-alive, 24h pre-reclaim backup,
  and cross-session handoff). Use whenever launching, monitoring, optimizing,
  backing up, or handing off remote Colab/GPU experiments under LLM-research.
---

# Colab GPU & Experiment Execution Ops

Standard operational workflow pairing `LLM-research` scientific gates with
multi-account Google Colab GPU execution. Never record raw API/HF/OAuth tokens
in workspace docs or skill files; read credentials only from runtime env vars
or local token caches (`~/.cache/huggingface/token`).

## 1. Experiment Execution Preferences (Workflow Discipline)

1. **Literature + Source Code Verification**: When evaluating external
   baselines or SOTA methods, inspect both primary papers and official code
   repositories (pinning exact commit SHA). Keep external baselines strictly
   isolated from the primary method unless an explicit joint hypothesis is
   pre-registered.
2. **Core-First + Smoke-First Gate**:
   - Prioritize **core mainline experiments** before optional expansions.
   - Always run `0`-compute checks (`pytest`, `--dry-run-scan-only`) and a
     small-sample GPU `--smoke-test` / `--smoke-n` probe (verifying JSON schema,
     zero leakage, zero `NaN/Inf`, and output format sanity) before launching
     full multi-seed grids.
3. **Cross-Session Independent Review**: After major algorithm or evaluation
   revisions, open a separate clean session for independent `LLM-research`
   redline review before claiming milestone closure.
4. **Autonomous Long-Horizon `/goal` Discipline**: Under `/goal`, keep
   advancing approved queues autonomously, surface wall-clock ETA and CU burn
   rates concisely at checkpoints, and enforce explicit peer/user approval
   before launching deferred or speculative branches.

## 2. Multi-Account Google Colab Setup (MCP + CLI Isolation)

Operate two Colab accounts cleanly without clobbering session state:

| Role | Access Path | State & Auth Convention |
| :--- | :--- | :--- |
| **Account A (Primary/MCP)** | Magpie `colab__*` MCP tools or `colab --auth=oauth2` | Uses default MCP session or default OAuth state; check quota via `colab__get_subscription`. |
| **Account B (Secondary / CLI Ultra)** | `colab --auth=adc --config /tmp/colab_<label>.json` (or `~/.local/bin/colab`) | Isolate session state per account/agent via `--config <scratch_json>` so `~/.config/colab-cli/sessions.json` is never overwritten. Check quota via `colab --auth=adc --config /tmp/colab_<label>.json usage`. |

### Critical `colab` CLI Guardrails

- **Prevent silent GPU reassignment**: Prefix all operational commands against an
  existing runtime (`exec`, `upload`, `download`, `ls`, `status`, `stop`) with
  `COLAB_CLI_ASSIGN_RETRIES=0`.
- **`colab exec` runs Python, not raw bash**: `colab exec` sends code to the
  remote IPython kernel (`cwd=/content`). Run shell pipelines via `subprocess`
  or `%%bash` rather than bare shell syntax, and launch multi-hour runs
  detached with persistent logs & exit codes:
  ```python
  import subprocess
  subprocess.Popen(
      ["bash", "-c", "nohup python3 -u ... > /tmp/run.log 2>&1; echo $? > /tmp/run.rc"],
      start_new_session=True,
  )
  ```
- **Idempotent Persistence**: Every long GPU run must write incremental
  per-item `.jsonl` outputs atomically and support `--resume`.

## 3. GPU Provisioning, Utilization & Hardware Hygiene

1. **High-VRAM Rotation (`G4 -> A100 -> H100`)**:
   - When allocating a new runtime, rotate across high-VRAM tiers:
     ```bash
     colab --auth=adc --config /tmp/colab_<label>.json new -s <session_name> --gpu G4  # e.g., -s gpu-w2
     # fallback / rotate: --gpu A100 --high-mem -> --gpu A100 -> --gpu H100
     ```
   - Treat `40GB` A100 instances as temporary/fallback only: once an `80GB/96GB`
     card is secured and data is synced/drained, stop the `40GB` runtime
     (`COLAB_CLI_ASSIGN_RETRIES=0 colab --auth=adc --config /tmp/colab_<label>.json stop -s <name>`,
     or `COLAB_CLI_ASSIGN_RETRIES=0 colab stop -s <name>` for default OAuth2) to avoid burning CU.
   - Monitor remaining Compute Units (`colab --auth=adc --config /tmp/colab_<label>.json usage`) and burn rate (`CU/hr`) actively;
     switch to the secondary account before exhaustion.
2. **Target `>= 80%` Effective GPU Utilization**:
   - When substantial free VRAM is available (e.g., `>= 24 GiB`), keep KV
     caches resident on GPU and batch prefill/decode with automatic OOM
     batch-size halving or offload fallback rather than defaulting to slow
     per-item CPU offloading.
3. **Blackwell `G4` (`RTX PRO 6000 96GB`) vs. `A100` Hardware Separation**:
   - `G4` delivers fast BF16 inference but very slow **FP64** (`1:64`). Never
     re-run expensive FP64 solves (e.g., FP64 Ridge fits via `torch.linalg.solve`)
     redundantly on `G4`: load pre-fitted checkpoints (e.g., `--mapper-ckpt` /
     baseline `.pt`) fitted once on `A100` or cached from prior seeds.
   - **Never mix hardware latencies in one summary**: When running accuracy
     completions on `G4`, pass `--skip-ttft` (or equivalent latency-skip flag) so pure `A100-SXM4-80GB` TTFT
     benchmarks are never overwritten or contaminated.
4. **Avoid GPU Idle During Review Waits (`评审等待期防空转`)**:
   - Align with `@skill:multi-session-research-ops` when a GPU is already provisioned and a pending code branch is awaiting Reviewer sign-off (`HOLD` on the pending branch): do **not** let the GPU sit passively idle.
   - **Allowed safe prep** (strictly isolated from pending code, tainted `STOP & FIX` dirs, and Holdout splits):
     1. Warm model weights and tokenizers into local cache;
     2. Run real VRAM / KV-cache / chat-template / throughput probes on synthetic/public dummy inputs (verifying `<= 0.88 * VRAM` and OOM batch-halving fallback);
     3. Run **already-frozen, `GO`-locked** decoupled baselines or upstream assets with separate output directories—and **MUST execute inside a separate isolated directory checked out at the `GO`-locked frozen commit SHA** (NEVER inside the same directory just synced to the pending unapproved `<commit_sha>`), OR only after an explicit `git diff <frozen_sha> <commit_sha>` verification proving zero shared loader/util/config changes between the frozen SHA and pending `<commit_sha>`.
   - **Preemption & Fallback Release**: Never touch Holdout splits or unapproved branch evals during review wait; once `GO_SMOKE` / `GO_FULL` lands, finish/pause the current atomic batch cleanly and immediately switch to the `P0` mainline run. If no safe prep exists during a long wait, stop temporary fallback cards (e.g., `40GB` A100) to avoid burning CU.

## 4. Keep-Alive, 24h Pre-Reclaim Backup & Session Handoff

1. **Mandatory 25-Minute Keep-Alive Daemon Cron**:
   - Immediately after provisioning or adopting any active Colab session, create
     a `*/25 * * * *` `IsDaemon=true` schedule running a lightweight (~2s) probe:
     `nvidia-smi` telemetry + tiny `torch.randn(512, 512, device="cuda", dtype=torch.bfloat16)`
     matmul + active process/log/output checks (auto-pulling newly completed
     `summary*.json` and `per_item*.jsonl` files).
   - Once all outputs are verified locally and the runtime is no longer needed,
     run `COLAB_CLI_ASSIGN_RETRIES=0 colab --auth=adc --config /tmp/colab_<label>.json stop -s <name>`
     (or `COLAB_CLI_ASSIGN_RETRIES=0 colab stop -s <name>` for default OAuth2)
     and cancel the daemon via `manage_task` (`Action="kill"`).
2. **24-Hour Runtime Reclamation Protocol**:
   - Colab reclaims runtimes around the 24h mark. Before expiry (or when
     replacing a card), proactively pull:
     - All partial/complete `per_item*.jsonl` and `summary*.json` files
     - Fitted checkpoints (`*.pt`) and trained LoRA adapters (`tar` +
       integrity check)
     - Sync code snapshot (`/tmp/*_sync.tar.gz`)
3. **Zero-Drop Cross-Session Handoff Protocol**:
   When context becomes heavy, hand off via `ConversationService` cleanly:
   1. Write a self-contained handoff file in `scratch/` detailing active GPUs,
      account/CLI flags, exact CU balances, local backup paths, trimmed task
      queue, and do-not-run cancellations.
   2. Spawn the relay session via `CreateConversation` (using
      `"model": "gemini-4-hydrogen-high"` for GPU Experiment Runner sessions)
      instructing it to read the handoff file, create its own `*/25 * * * *`
      keep-alive cron, run its first GPU probe, and report back via
      `send_message`.
   3. Notify active peer/reviewer conversations (`send_message`) of the new
      conversation ID.
   4. **Gate**: Only after the relay session confirms its own keep-alive cron
      and GPU control are active (`RUN_STATE_RUNNING` + confirmation),
      verify via `manage_task` (`Action="list"`) and cancel old keep-alive crons
      (`Action="kill"`), then
      archive the old conversation via `UpdateConversation({"conversationId": "<old_conversation_id>", "annotations": {"archived": true}})`.
