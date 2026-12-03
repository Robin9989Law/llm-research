---
name: experiment-redline-audit
description: >-
  Runs an adversarial, red-first scientific audit of ML/LLM experiment code,
  verifiers, baselines, and result summaries to catch data leakage, unfair
  baselines, post-hoc overfitting, and statistical flaws. Use before launching
  compute/GPU runs, after modifying evaluation or algorithm code, before writing
  claims into a paper or report, or whenever the user asks for a strict/redline
  experiment audit.
---

# Experiment Redline Audit

Audit experiments from the perspective of a skeptical, adversarial reviewer.
Never equate "code runs cleanly" or "happy-path unit tests pass" with
scientific validity.

## Step 0 — Builder Shift-Left Preflight (Before Independent Audit)

Before handing an implementation branch to an independent reviewer, the Builder
must execute every check in `./references/builder_preflight_checklist.md`
(rendered-prompt zero-leak scan, embedded JSON/schema validity, generator
anti-degeneracy & chance-null verification, hardware memory/KV-cache math,
incremental atomic flushing, and idempotent `--resume`). Shifting deterministic
0-compute checks left cuts multi-round rework loops without replacing Step 1's
independent isolated review.

## Step 1 — Break Self-Review Bias

1. **Isolate the reviewer when possible**: If auditing code written or heavily
   modified in the current conversation, delegate a fresh read-only `research`
   subagent to inspect raw dataflows, prompts, verifiers, and metric
   aggregations without narrative bias.
2. **Verify names against actual implementation**: Never assume a function,
   baseline, metric, or dataset does what its symbol or label suggests. Read the
   exact lines building inputs, routing decisions, scoring outputs, and
   aggregating tables.

## Step 2 — Five Mandatory Adversarial Audit Axes

Inspect every experimental pipeline along these five axes and cite exact
`file:line` evidence:

1. **Information Isolation & Zero Leakage**
   - Verify online inference, verification, retry, and routing paths never read
     gold answers, reference specs, or post-hoc best-of-candidates (`oracle`).
   - Verify calibration/decision splits are strictly disjoint from evaluation
     splits, and predictor signals are independent of target harm/success labels.
   - **Rendered-Prompt Zero-Leak & Schema-Example Audit**: Scan 100% of
     rendered prompts across all arms for verbatim gold or optimal-value leaks,
     validate every embedded JSON/structured example with `json.loads`/schema
     checks, and keep deterministic format placeholders schematic rather than
     concrete numeric anchors.
   - **Eval-ID Exact-Set Equality Gate**: Before GPU runs, assert
     `set(baseline_eval_ids) == set(frozen_main_eval_ids)` and verify
     `unique_src` / SHA-256 against the single source of truth; fail loudly
     instead of returning `None` on mismatch, and explicitly deprecate or
     raise in retired dataset loaders so old splits cannot silently bleed back.
2. **Verifier & Grader Integrity**
   - Test verifiers against corrupted valid outputs (wrong IDs, semantics, or
     constraints) to confirm blind spots do not pass.
   - Check thinking-model parsers: strip closed `<think>...</think>` blocks with
     nesting-depth tracking (`depth >= 1`) first (preventing scratchpad leaks
     and rejecting unclosed outer or inner truncations), cover full-width
     punctuation and Markdown formatting (e.g., `：`, `**X**`), and ensure
     two-stage `gen→score` probes strip already-emitted answer lines instead of
     triggering autoregressive echo.
   - **Generator Anti-Degeneracy & Dual-Oracle Cross-Check**: For parameterized or
     synthetic benchmarks, cross-verify exact reference solutions with an
     independent solver (e.g., primal/dual LP vs. exact rational or brute-force
     reference), exclude trivial/myopic endpoint degeneracies, and bound
     uniform-random or trivial-heuristic chance-null false positives.
   - Verify raw/sampled dataset ID uniqueness (no duplicate split ingestion) and
     hard-fail alignment assertions across parallel translations (run
     `python3 ./scripts/audit_dataset.py` from this skill directory or
     `python3 ~/.gemini/config/plugins/llm-research/skills/experiment-redline-audit/scripts/audit_dataset.py`
     for a zero-dependency check of single-file duplicates, cross-split leakage,
     and parallel alignment).
   - **Per-Item Record Contract**: Require every GPU evaluation script to
     atomically persist per-item `*.jsonl` records (`item_id`, `task`,
     `raw_output`, `parsed_answer`, `correct`, `truncated`, `tokens`,
     `latency_ms`) and assert the file is non-empty with line count equal to
     `n_eval` before reporting summary metrics.
   - Check that `try ... except Exception` blocks cannot swallow bugs or
     instrumentation errors, and missing grading dependencies fail loudly instead
     of silently falling back to weaker scorers.
3. **Baseline Fairness & Fidelity**
   - Capture the **exact final prompt/input** sent to every baseline and ablation;
     confirm original task context, options, schemas, and constraints are intact.
   - Verify white-box representation probes/routers are benchmarked against
     **zero-extra-cost paired logits/entropy/margin baselines** obtained from the
     same forward pass, and cross-family features match dimensionality.
   - Check placebo subtractions (e.g., `D(s) - D(P0)`) algebraically to ensure
     they do not cancel the neutral baseline or inflate treatment gains when the
     placebo degrades accuracy, and confirm length/format matching actually holds.
   - Verify baselines respond to declared factors (prompt templates, seeds,
     budgets) and match their published names rather than handicapped proxies.
   - For published SOTA baselines, inspect official repositories (pin exact
     commit SHA and log structural deltas vs. any local proxy); never reuse
     an official paper name on a stripped-down heuristic proxy. When running
     faithful baseline reproductions, freeze your primary method bit-for-bit
     and report old proxies alongside faithful runs side-by-side.
   - **Multi-Stage Truncation & Budget Overshoot Disclosure**: For two-step,
     retry, or cascade baselines, report `any_stage_truncation_rate`, per-stage
     truncation rates, total-token multiplier, and `actual_eval_cost - target_budget`;
     never attribute low scores to method failure when a single stage suffers
     `> 10%` truncation under tight caps.
4. **Split Discipline & Post-Hoc Separation**
   - Confirm no algorithm, threshold, or rule was tuned after inspecting test-set
     metrics and then reported as a pre-registered primary result on the same
     split. Any post-hoc fix must report pre- vs post-fix side-by-side and be
     validated on a fresh held-out split.
5. **Result Sanity & Statistical Rigor**
   - **Pre-Compute Metric & Gate Stress Check**: Verify any decomposed metric or
     pre-registered gate (e.g., `D_bias`, pass thresholds) algebraically and via
     0-compute synthetic counterexamples; confirm correlated cells (such as
     shared-generation channels) are not double-counted as pseudo-replicates.
   - **Apples-to-Apples Key-Set Invariant & Consolidator Round-Trip**: Before
     comparing two methods or suites, assert `set(A.by_task.keys()) == set(B.by_task.keys())`
     and matching per-task `n` (never diff summaries solely by field labels like
     `all_8tasks` without verifying the keys, and re-aggregate over exact task
     intersections if needed); enforce a round-trip test checking consolidated
     master JSONs directly against each raw mode/field in source JSONs.
   - **Strict Inequality & Item-Clustered Bootstrap Rule**: Separate `beat` (`>`)
     from `non_inferior` (`>=` plus pre-registered TOST) in boolean flags; when
     pooling decisions across `K` models/templates over the same `N` items, use
     item-clustered bootstrap by `item_id` rather than treating `K * N` as
     independent binomial draws.
   - **Constrained-GPU VRAM/KV-Cache Budget & Resumable Staging**: Before launch,
     verify `weights + kv_cache(batch_size, max_seq_len) + headroom <= 0.88 * VRAM`
     per model, explicit device pinning (avoiding silent CPU offload), OOM
     automatic batch-size halving, caller reference unbinding before GPU cache
     cleanup, per-batch atomic `.jsonl` flushing, idempotent duplicate-free
     `--resume`, CLI slicing (`--split`/`--models`/`--modes`) for a short
     small-sample smoke probe prior to full grids, and explicit
     `INCOMPLETE_MISSING_ARMS` gating on partial runs.
     For multi-account Google Colab GPU execution (`colab` CLI + MCP state
     isolation, `G4`/`A100`/`H100` rotation, `G4` FP64 vs `A100` TTFT
     hardware separation, `*/25` keep-alive, 24h backup, and session handoff),
     activate the sibling `colab-gpu-experiment-ops` skill.
   - **Inference Backend Throughput Realism**: Verify full-grid wall-clock
     budgets against the actual serving stack (padded native generation vs.
     continuous-batching engines with matched chat templates and full
     reasoning-trace persistence) before launch.
   - Flag suspicious patterns immediately: below-chance baselines, gains appearing
     only on synthetic benchmarks but vanishing on public suites, high truncation
     artifacts, pseudo-replication across correlated items/checkpoints,
     uncorrected multiple comparisons, or equating `p >= 0.05` with "equivalence"
     without a pre-specified TOST/non-inferiority margin.

## Step 3 — Lightweight Red-First Counterexample Tests

Do **not** build a custom testing framework. Add a single compact test file
(e.g., `test_adversarial_redlines.py`) using the project's native test runner
(`pytest`, `unittest`, etc.) with targeted counterexamples (adapt the reusable
boilerplate in `./examples/test_redlines_template.py`):

1. **Access-logging gold-field trap**: Wrap reference/gold fields in a proxy
   dict or object that records any read/membership check (immune to broad
   `except Exception`), run the online pipeline end-to-end, and assert zero reads.
2. **Semantic corruption counterexample**: Mutate non-trivial semantic fields on a
   known-good sample and assert the online verifier and offline grader reject it.
3. **Baseline prompt & factor assertions**: Call the prompt/input builders for
   every baseline/ablation and assert required original context and sensitivity
   to `template_id` / config changes.
4. **Dependency fail-fast check**: Mask/monkeypatch critical grading libraries
   and assert an explicit error (`ImportError`/`RuntimeError`) is raised.
5. **Summary red-flag scanner**: Scan aggregated result JSONs for below-chance
   tasks, synthetic-vs-public divergence, truncation spikes, or split ID overlap.
6. **Metric & gate dual-counterexample simulation**: Before GPU runs, run a
   1-second synthetic test on the actual dataset labels checking (a) an **extreme
   positive case** (100% pure target effect/bias must be detected, not missed)
   and (b) a **paired null with realistic flip noise** (false-positive pass rate
   of any pre-registered gate must stay controlled, e.g., <= 5–10%), plus
   data-ID uniqueness and parser formatting/truncation counterexamples (full-width
   colon, Markdown bold, unclosed `<think>`).
7. **Eval-ID Exact-Set & Per-Item `.jsonl` Contract Tests**: Assert loaded eval IDs
   equal the frozen main replay ID set (`unique_src` & SHA-256 matched), retired
   loaders cannot be selected silently, and every mock/real evaluation runner
   writes a non-empty per-item `.jsonl` matching `n_eval`.
8. **Consolidator Round-Trip & Key-Set Equality Test**: Cross-check consolidated
   master JSON fields against exact raw mode keys (e.g., `gen_only` vs
   `full_text`) and verify shared-task key-set equality before computing diffs.
9. **Prompt Zero-Leak, Embedded JSON, Generator Null & Resume Parity**: Scan
   all rendered prompts for verbatim gold/optimal-value leaks and valid
   embedded JSON examples, verify nested `<think>` boundary cases, test generator
   chance-null FP caps, and verify partial-run `--resume` idempotency using
   `./examples/test_redlines_template.py`.

**Red-First Rule**: Whenever adding a counterexample test for a suspected or
newly fixed flaw, verify first that it **fails RED** on the buggy code before
accepting a green pass.

## Step 4 — Structured Go / No-Go Deliverable

Report findings concisely with zero hype or hedging:

1. **Verdict**: Explicit `GO`, `CONDITIONAL (reframe claims)`, or `STOP & FIX`.
2. **P0 / P1 Findings Table**: Severity, root issue, exact `file:line` citation,
   and concrete impact on thesis/paper claims.
3. **Verified Test & Scan Evidence**: Exact commands run and observed results
   (e.g., `8 failed, 1 passed` -> `9 passed`).
4. **Minimal Remediation Sequence**: Prioritize **0-compute fixes** (code bugs,
   disjoint splits, re-grading, honest naming, claim scoping) before recommending
   any new GPU/compute runs.
5. **Notion Sync (if configured)**: If the project has an active Notion research
   notebook (see `../research-novelty-and-framing-audit/references/notion_workspace_blueprint.md`),
   append a numbered row with a `YYYY-MM-DD HH:mm` timestamp recording the
   verdict, P0/P1 findings summary, and exact verified command outputs to
   `研究工作日志与成果库` (and `实验与消融记录库` for Smoke/Pilot/Full runs).

## Step 5 — Manuscript & Artifact Closure Gate

Whenever remediation, directory refactoring, or baseline additions complete, verify all four sync gates in the same pass before declaring closure:

1. **Thesis `.tex` Blacklist Scan**: Run a regex scan over all manuscript `.tex`
   files confirming zero unresolved `pending`/`TODO` placeholders and zero
   retracted/leaked legacy headline metrics.
2. **Bibliography & PDF Build Cleanliness**: Ensure every compared baseline or
   prior work added to text/tables is present in `.bib` and builds cleanly
   (`biber` + `pdflatex`/`latexmk`) with zero undefined citations or references.
3. **Human Audit Pack Accountability**: Pair every staged blind-review CSV with
   a read-only `--check-status` and fail-loud `--score` validator so unfilled
   ratings never silently pass or get guessed.
4. **Zero-Env Full-Repo CPU `pytest`**: Run all repo CPU test suites with
   plain `pytest` (no manual `PYTHONPATH` workarounds) and confirm zero stale
   import paths or silent skips outside documented optional hardware deps.
