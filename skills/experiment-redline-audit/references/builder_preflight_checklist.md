# Builder Shift-Left Preflight Checklist (0-Compute Gate)

Execute this general 6-point preflight **before** handing any ML/LLM experiment
branch to an independent reviewer. Catching deterministic defects early avoids
multi-round `STOP & FIX` rework while keeping independent review as the final launch gate.

## 1. Rendered-Prompt Zero-Leak & Schema Example Validity
- Scan **100%** of rendered prompts across every condition/split to verify **zero**
  verbatim gold answers, oracle values, or secret reference strings appear in
  model inputs (dictionary-key traps alone do not catch prompt-formatting leaks).
- Parse **100%** of embedded structured-output examples (JSON/YAML/code blocks)
  with strict parsers (`json.loads` and schema/simplex validators) so malformed
  examples never induce artificial formatting failures.
- Keep deterministic format placeholders schematic (e.g., `"<integer>"` or
  `"<float>"` as valid JSON strings inside ```` ```json ```` fences) rather than
  concrete numbers that anchor model guesses or bare unquoted tokens that fail `json.loads`.

## 2. Generator Non-Degeneracy, Dual-Oracle Parity & Chance-Null FP Cap
- For parameterized or synthetic suites, cross-verify ground-truth labels or
  optimal values using an **independent second exact solver** (e.g., numerical LP
  primal/dual vs. exact rational arithmetic or brute-force search) with strict
  duality/agreement tolerances.
- Assert split key/parameter disjointness across calibration, validation, and
  held-out test splits, and exclude trivial or myopic endpoint degeneracies.
- Stress-test the evaluator under **uniform-random** and **trivial heuristic**
  baselines in 0-compute CPU simulation so chance-null false-positive pass rates
  stay strictly bounded below pre-registered decision margins.

## 3. Thinking-Model Parser Nesting & Truncation Rejection
- Strip reasoning blocks (`<think>...</think>`) using explicit **nesting-depth
  tracking** (`depth >= 1` when starting inside a prefilled reasoning block).
- Reject unclosed outer or nested reasoning truncations (`valid = False`,
  `truncated = True`) even if partial answer syntax appears inside unfinished prose.
- Verify tolerance boundaries (strict `<` vs `<=`) and formatting variants
  (full-width punctuation, Markdown emphasis) with explicit boundary unit tests.

## 4. Constrained-GPU VRAM/KV-Cache Budget & OOM Defense
- Pre-compute per-model worst-case memory before GPU allocation:
  `model_weights + kv_cache(batch_size, max_seq_len) + workspace <= 0.88 * VRAM`.
- Set conservative per-model `batch_size`, pin execution explicitly to target
  device(s) rather than silent CPU offload, implement automatic OOM batch-size
  halving retries, and ensure callers drop references cleanly before cache cleanup.

## 5. Incremental Atomic Flush, Idempotent `--resume` & Smoke-First Slicing
- Execute sequentially across conditions/arms with **atomic per-batch `.jsonl`
  flushing** so disconnects lose at most one batch.
- Support `--split`, `--models`, and `--modes` CLI slicing to run a fast
  small-sample hardware/sanity smoke probe (~15–20 min) before full grids.
- Prove in a CPU test that interrupting mid-run and restarting with `--resume`
  yields **zero duplicate keys** and byte/metric-identical output to a full run.

## 6. Incomplete-Arm Gate & Zero-Compute Reproduction Deliverable
- When required models, conditions, or arms are missing, gate aggregators must
  return `INCOMPLETE_MISSING_ARMS` instead of silently substituting partial data
  into `GO`/`STOP` flags.
- Attach to the review handoff: exact commit SHA, full 0-compute `pytest` output,
  and deterministic `--dry-run` reproduction command.
