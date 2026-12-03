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
incremental atomic flushing, idempotent `--resume`, incomplete-arm gating,
positive/negative smoke controls & deterministic binary futility checks, and
append-only holdout ledger logging). Shifting deterministic 0-compute checks
left cuts multi-round rework loops without replacing Step 1's independent
isolated review.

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
4. **Split Discipline, Holdout Ledger & Post-Hoc Separation**
   - Confirm no algorithm, threshold, or rule was tuned after inspecting test-set
     metrics and then reported as a pre-registered primary result on the same
     split. Any post-hoc fix must report pre- vs post-fix side-by-side, stay
     explicitly labeled exploratory, and be validated on a fresh held-out split.
   - **Append-Only Holdout Access Ledger (`只追加不篡改的保留集访问账本`)**: Every
     split read must be logged in `.research/holdout_access.jsonl` via
     `python3 ./scripts/audit_dataset.py --record-holdout --dataset-file <PATH> --split <SPLIT> --run-kind <explore|smoke|tune|confirm|final_eval>`.
     Before any confirmatory run (`confirm` / `final_eval`), run `--check-holdout`;
     if the same dataset SHA-256 was previously touched in `explore`, `smoke`,
     or `tune`, the script blocks execution with `HOLDOUT_CONTAMINATION` (exit 1)
     and refuses to append.
   - **Exploration Firewall (`探索期防火墙`)**: Keep exploratory numbers and
     post-hoc analyses out of frozen main tables/claims unless explicitly marked
     exploratory (automated via `./scripts/audit_paper.py claim-hygiene`).
5. **Result Sanity & Statistical Rigor**
   - **Pre-Compute Metric, Power & Gate Stress Check**: Verify any decomposed
     metric or pre-registered gate algebraically and via 0-compute synthetic
     counterexamples using `./scripts/audit_stats.py` (zero-dependency stdlib):
     - `mcnemar`: exact paired McNemar binomial test (`--b01`/`--b10` or
       `--input` JSONL, optional `--correction bonferroni --n-tests K`,
       `--require-significant`);
     - `power`: Connor (1987) paired two-sided sample-size check (`--p01`, `--p10`,
       `--alpha`, `--power`) before sizing confirmatory runs;
     - `null-check`: balanced Rademacher sign-flip Monte Carlo + exact
       Clopper-Pearson upper CI (`--input` or `--diffs`, `--draws`, `--min-draws`,
       `--max-fpr`, `--seed`) to confirm false-positive control under paired nulls.
   - **Apples-to-Apples Key-Set Invariant & Consolidator Round-Trip**: Before
     comparing two methods or suites, assert `set(A.by_task.keys()) == set(B.by_task.keys())`
     and matching per-task `n` (never diff summaries solely by field labels like
     `all_8tasks` without verifying the keys, and re-aggregate over exact task
     intersections if needed); enforce a round-trip test checking consolidated
     master JSONs directly against each raw mode/field in source JSONs.
   - **Strict Inequality & Item-Clustered Bootstrap Rule**: Separate `beat` (`>`)
     from `non_inferior` (`>=` plus pre-registered TOST) in boolean flags; when
     pooling decisions across `K` models/templates over the same `N` items, run
     `./scripts/audit_stats.py cluster-bootstrap --input <JSONL> --treatment <ARM> --control <ARM> --expected-arms <LIST> [--non-inferiority-margin <M>]`
     (which resamples by `item_id`, computes the Phipson–Smyth (2010) p-value
     `(k + 1) / (n_boot + 1)`, checks `--non-inferiority-margin`, and exits 2
     with `INCOMPLETE_MISSING_ARMS` if any expected arm is absent or item sets
     mismatch across arms).
   - **Smoke Positive/Negative Controls & Deterministic Binary Futility Stop**:
     When applicable, partition small-sample smoke probes into disjoint
     **positive-control** (`effect >= min`) and **negative/placebo-control**
     (`|effect| <= max`, `max < min`) subsets and re-score directly from raw
     outputs before scaling up. Early stopping during a run is permitted **only**
     for deterministic binary unit-pass/executability thresholds (`0 <= s <= n <= N`,
     `0 < q <= 1`) when passing all remaining `N - n` items still cannot reach
     `q`: `(s + (N - n)) / N < q`. **Statistical p-value peeking is strictly
     prohibited**: never stop a confirmatory experiment early based on interim
     p-values without a pre-registered alpha-spending boundary.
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
   - **Statistical Reporting & Figure Audit Reference**: For ML/LLM reporting
     pitfalls (interaction fallacy `A sig vs B ns != diff sig`, CI vs. PI
     confusion, overlapping-error-bar inference, skew/outlier sensitivity,
     `AUTHOR_INPUT_NEEDED` for missing design metadata) and publication figure
     standards, consult `./references/figure_and_reporting_stats.md`.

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
10. **Theory Four Witnesses & Test-Authenticity Guards**:
    - **Four Falsifiable Theory Witnesses (`check_theory_four_witnesses`)**: For
      any theoretical claim, prove all four witnesses in plain, non-tautological
      form: (1) `minimal_positive` (passes on a minimal non-trivial case),
      (2) `nonzero_nuisance` + `sensitivity_control` (applies genuine non-zero
      perturbation and proves a non-zero sensitivity delta rather than passing
      on zero-noise inputs), (3) `boundary_or_limit` (behaves correctly at
      extreme/boundary regimes), and (4) `premise_removal` + `mechanism`
      (removing the key assumption MUST fail/raise, with a concrete failure
      mechanism that rejects empty phrases like “恒真” / `tautology` /
      `always true`).
    - **Real-Call Verification (`check_tests_reference_symbols` & `ImplementationCallGuard`)**:
      Use `check_tests_reference_symbols` (AST reachable-call check, ignoring
      `if False:` dead branches and local stubs) and runtime
      `ImplementationCallGuard` / `ImplementationCallGuard.patch(...)` (for
      dynamically loaded modules or `assert_called(min_calls=1)`) so tests
      cannot pass by exercising hollow mocks instead of the real code.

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
5. **5-Dimensional Generalization Disclosure Table (`五维泛化性披露表`)**: In
   every GO / CONDITIONAL deliverable (matching `rules/AGENTS.md` 评估原则 5),
   explicitly disclose empirical coverage vs. untested boundaries across all five
   dimensions—never claim general validity for unmeasured cells:

   | Dimension | Status (`已实测 (run_id)` / `未知 (unknown)`) | Exact Tested Scope or Boundary Explanation (`已测范围或未测边界说明`) |
   | :--- | :--- | :--- |
   | `model_family`（模型家族） | e.g., `已实测 (run_20261203)` or `未知 (unknown)` | List tested model families or explicitly state untested families |
   | `architecture`（架构） | e.g., `已实测 (...)` or `未知 (unknown)` | Dense/MoE/encoder-decoder tested vs. untested architectures |
   | `scale`（参数规模） | e.g., `已实测 (...)` or `未知 (unknown)` | Exact parameter range tested vs. untested scales |
   | `task`（任务类型） | e.g., `已实测 (...)` or `未知 (unknown)` | Tested task domains/formats vs. unverified domains |
   | `deployment`（部署与推理条件） | e.g., `已实测 (...)` or `未知 (unknown)` | Serving engine, quantization, prompt/budget regime vs. untested setups |

6. **Notion Sync (if configured)**: If the project has an active Notion research
   notebook (see `../research-novelty-and-framing-audit/references/notion_workspace_blueprint.md`),
   append a numbered row with a `YYYY-MM-DD HH:mm` timestamp recording the
   verdict, P0/P1 findings summary, and exact verified command outputs to
   `研究工作日志与成果库` (and `实验与消融记录库` for Smoke/Pilot/Full runs).

## Step 5 — Manuscript & Artifact Closure Gate

Whenever remediation, directory refactoring, or baseline additions complete, verify all sync gates in the same pass before declaring closure (using `./scripts/audit_paper.py` where applicable; every subcommand emits strict finite JSON with `allow_nan=False` and exits `0` on pass or warnings-only, `1` on violations or warnings under `--strict`, and `2` on input/file/network errors):

1. **Thesis `.tex` Sync & Blacklist Scan (`audit_paper.py tex-sync`)**: Run
   `python3 ./scripts/audit_paper.py tex-sync --metrics <METRICS_JSON> --write-macros <MACROS_TEX> --tex-files <TEX...> --withdrawn-numbers <OLD...> --blacklist TODO,pending,TBD [--strict-table-numbers]`
   to regenerate number macros directly from verified JSON and confirm zero
   unresolved `TODO`/`pending`/`TBD` placeholders, zero retracted/withdrawn
   numbers, and no un-macroed table numbers.
2. **Bibliography & CrossRef DOI Verification (`bib-check`)**:
   - Run `python3 ./scripts/audit_paper.py bib-check --bib <REF_BIB> --tex-files <TEX...>`
     to verify brace-balanced BibTeX syntax, zero duplicate keys, and zero
     missing citations offline, then build cleanly (`biber` + `pdflatex`/`latexmk`).
   - Run `python3 ./scripts/audit_paper.py bib-check --bib <REF_BIB> [--tex-files <TEX...>] --verify-doi [--timeout 10] [--offline-fixture PATH.json] [--strict]`
     (`--tex-files` may be omitted when `--verify-doi` is explicitly set) to
     verify DOIs via CrossRef (`api.crossref.org`, stripping `https://doi.org/`,
     `http://dx.doi.org/`, `doi:`; arXiv/OpenReview entries without `doi` go to
     `skipped_no_doi`; HTTP 404, title/first-author surname mismatch, or year
     delta `>= 2` are violations; `±1` year Early Access drift is a warning).
3. **Figure Values, Vector Layout, PDF Font Size & Script Lint (`svg-check`, `svg-layout-check`, `pdf-text-check`, `fig-lint`)**:
   Follow `./references/figure_and_reporting_stats.md` and run all applicable automated checks:
   - `python3 ./scripts/audit_paper.py svg-check --metrics <METRICS_JSON> --svg-files <SVG...> [--tol 1e-6]`
     verifies annotated values (`data-series`/`data-metric`/`data-value`) match `metrics.json`.
   - `python3 ./scripts/audit_paper.py svg-layout-check --svg-files <SVG...> [--max-width-mm 183] [--min-font-pt 5.0] [--max-font-pt 7.0] [--strict]`
     flags `<!doctype`/`<!entity`, `<script>`, `<foreignObject>`, external refs,
     oversized width (`> max-width-mm`), effective font `< min-font-pt` (including
     rotated `transform`s), and out-of-`viewBox` anchors as violations, and
     gradients/filters, empty `<text>`, font `> max-font-pt`, or missing units/width as warnings.
   - `python3 ./scripts/audit_paper.py pdf-text-check --pdf-files <PDF...> [--min-font-pt 5.0] [--max-font-pt 7.0] [--check-spacing] [--strict]`
     parses plain and `FlateDecode` PDF streams (`Tf`/`Tm`/`cm`/`Tc`/`Tw`) to
     catch physical printed text `< min-font-pt` (including `< 5pt` subscripts)
     as violations and `> max-font-pt`, anomalous `Tc`/`Tw` spacing, or
     textless raster PDFs as warnings.
   - `python3 ./scripts/audit_paper.py fig-lint --py-files <PY...> [--strict]`
     AST-audits plotting scripts for syntax errors, distorted colormaps
     (`jet`/`rainbow`/`hsv`), non-vector fonts (`svg.fonttype != 'none'`,
     `pdf.fonttype != 42`), or `< 300` DPI (violations), plus missing error
     bands on `seed`/`folds` averages, unguarded `np.interp`, unlogged
     `.dropna()`/`.sample()`, missing `rotation_mode='anchor'`, opaque white
     `bbox`, or PNG-only exports (warnings).
4. **Cross-Document Consistency & Claim Hygiene (`consistency-sweep`, `claim-hygiene` + `五维泛化性披露表`)**:
   - Run `python3 ./scripts/audit_paper.py consistency-sweep --files <TEX_OR_MD...> [--strict]`
     to catch trailing-zero precision drift (`8.26` vs `8.260`), mixed
     self-reference (`this study`/`this work`/`this paper`) or `SD`/`Std`/`standard deviation`,
     and mixed equivalent length/time units (`um`/`mm`/`cm`/`m`, `ms`/`s`) as
     violations, plus decimal rounding drift (`8.26` vs `8.258`) as warnings.
   - Run `./scripts/audit_paper.py claim-hygiene` across its three explicit modes:
     - `--exploration-firewall --explore-files <EXPLORE...> --frozen-files <TEX...>`
       (optional `--exempt-numbers` / `--bib-text`): blocks exploratory 3+ sig-fig
       numbers from leaking into frozen main text;
     - `--check-exploratory-labels --draft-files <DRAFT...> --keys <KEY...>`:
       ensures every post-hoc/exploratory result key is explicitly labeled
       exploratory (`探索性结果` / `标为探索性` / `exploratory`) and never
       promoted as primary;
     - `--check-vague-words --files <FILES...>` (opt-in): flags unquantified
       vague words (e.g., `strong`/`weak`/`hard`/`easy` or `显著提升` without
       statistical support).
   Confirm the manuscript/report includes the complete **5-Dimensional Generalization Disclosure Table (`五维泛化性披露表`)** matching Step 4.
5. **Human Audit Pack Accountability**: Pair every staged blind-review CSV with
   a read-only `--check-status` and fail-loud `--score` validator so unfilled
   ratings never silently pass or get guessed.
6. **Zero-Env Full-Repo CPU `pytest`**: Run all repo CPU test suites with
   plain `pytest` (no manual `PYTHONPATH` workarounds) and confirm zero stale
   import paths or silent skips outside documented optional hardware deps.
