# LLM-research

End-to-end adversarial research audit and execution toolkit for ML/LLM projects, bundling **research discipline rules**, **pre-proposal scientific framing audits**, **pre-compute experimental redline audits**, **multi-account Colab GPU execution ops**, and **multi-session closed-loop research orchestration**.

## Included Components

- **Rules** (`rules/AGENTS.md`): Default Simplified Chinese plain-language working agreement (academic prose reserved for final `.tex` writing), six literature novelty & pre-discussion search-first criteria, five LLM experimental design principles, and eight adversarial audit iron laws.
- **Skills & Accompanying Assets**:
  - `research-novelty-and-framing-audit`: Mandatory `Pre-Discussion Hard Gate` (search & read primary texts before recommending or concluding), project kickoff & Notion multi-database setup (`Step 0`), plain-Chinese 3-layer framing (`研究大方向 → 具体小问题 → 核心待验证命题`) & 6 boundary questions for colliding papers, domain-term back-substitution & zero-numeric pre-screening, active falsification against 3 wrapper-stitch patterns, primary-text reading ledger, and retraction/erratum + preprint-warning vs peer-reviewed-rejection checks.
    - `references/audit_templates.md`: Standardized search log, 3-column colliding-paper table, 4-column metric-alignment table, primary-text reading ledger, 6-question boundary checklist, and 10-point framing redline checklist.
    - `references/notion_workspace_blueprint.md`: Multi-database Notion kickoff architecture, canonical SQL DDL schemas, and verified Notion MCP serialization rules.
  - `experiment-redline-audit`: Five-axis code/data/baseline/metric/gate audit, Builder shift-left preflight, Red-First counterexample tests, 5-dimensional generalization disclosure (`五维泛化性披露表`), and manuscript/artifact closure gates.
    - `references/builder_preflight_checklist.md`: Eight-point 0-compute pre-handoff checklist (prompt zero-leak, JSON example validity, dual-oracle/chance-null bounds, GPU VRAM/KV-cache sizing, atomic `--resume` parity, incomplete-arm gating, smoke positive/negative control partitioning & binary unit-pass futility stop without p-value peeking, and append-only holdout ledger logging).
    - `scripts/audit_dataset.py`: Zero-dependency Python stdlib JSONL auditor (duplicate IDs, cross-split leakage, parallel alignment, label/stratum checks) plus append-only holdout access ledger (`--record-holdout` / `--check-holdout` into `.research/holdout_access.jsonl`, blocking exploratory-to-confirmatory reuse with `HOLDOUT_CONTAMINATION`).
    - `scripts/audit_stats.py`: Zero-dependency statistical redline & confirmatory auditor (`mcnemar` exact paired test, `power` Connor 1987 sample-size calculation, `null-check` Rademacher sign-flip + Clopper-Pearson upper CI, and `cluster-bootstrap` by `item_id` with Phipson–Smyth p-value, `--non-inferiority-margin`, and `INCOMPLETE_MISSING_ARMS` gating).
    - `scripts/audit_paper.py`: Zero-dependency manuscript & artifact auditor (`tex-sync` macro generation + residue/withdrawn-number/strict-table scans, `bib-check` brace-balanced BibTeX + `.tex` citation check, `svg-check` metric-to-SVG verification, and `claim-hygiene` splitting `--exploration-firewall`, `--check-exploratory-labels`, and opt-in `--check-vague-words`).
    - `examples/test_redlines_template.py`: Reusable `GoldAccessTrap`, nested-`<think>` parser boundary cases, dual extreme-positive / paired-null gate checks, prompt-example / zero-leak / `--resume` idempotency helpers, 4-witness theory check (`check_theory_four_witnesses`), AST reachable-call verification (`check_tests_reference_symbols`), and runtime `ImplementationCallGuard`.
  - `colab-gpu-experiment-ops`: Multi-account Google Colab GPU execution & experiment ops (MCP + `colab` CLI `--auth=adc --config` isolation, `COLAB_CLI_ASSIGN_RETRIES=0`, `G4/A100/H100` rotation, `>=80%` utilization tuning, `G4` FP64 vs `A100` TTFT hardware separation, `*/25` keep-alive daemon cron, 24h pre-reclaim evacuation, and cross-session handoff).
  - `multi-session-research-ops`: New-project 3-session bootstrap (`Coordinator` main window + spawned `Blind Reviewer` & `GPU Experiment Runner` peers via `@skill:conversations`), plain-language Simplified Chinese working rule (`通俗直白的简体中文大白话` until `.tex` writing), read-only `reviews/*.md` protection, 5-stage gate lifecycle (`GO_PLAN` / `GO_SMOKE` / `GO_FULL` / `GO_CLOSEOUT` / `CONDITIONAL` / `STOP & FIX`), 4-question substantive sign-off (`Q1`–`Q4` via template `(e)`), 2-round deadlock breaker (`《分歧对照单》` via template `(f)`), `User Ruling` scientific-integrity guardrails, main-session coding-subagent delegation, `HOLD` & `STOP & FIX -> Archive -> Re-Audit` recovery, `Safe Review-Window GPU Prep` (`评审等待期防显卡空转` with isolated frozen-SHA execution), Smoke-before-Scale gating, and Section 4 compute-priority scheduling (`P0 > P1 > P2` parallel `invoke_subagent` dispatch + waiting-mode deferral).
    - `references/handoff_templates.md`: Ready-to-send handoff templates across 3-session `ConversationService` bootstrap, Coding Subagent dispatch, Reviewer `commit SHA` submission, GPU Executor four-state messages, 4-question substantive sign-off (`(e)`), 2-round Disagreement Sheet (`(f)`), and compute-priority escalation.
- **Self-Tests** (`tests/`): Run `PYTHONDONTWRITEBYTECODE=1 pytest -v` across the full suite (`test_llm_research_redlines.py`, `test_audit_stats.py`, `test_audit_paper.py`, `test_theory_and_ast.py`, `test_rules_and_novelty.py`, and `test_multi_session.py`) to verify all scripts, template guards, rules, and handoff builders.

## Separation with Global Rules & Installation

General epistemic principles (fact-grounding, epistemic boundaries, sobriety, verify-before-asserting) are stored in `global-rules/epistemic-discipline.md` and installed into `~/.gemini/config/rules/epistemic-discipline.md` so they remain always-on globally with zero duplication. Research-specific rules live inside `rules/AGENTS.md` so you can toggle them together with `agy plugin enable/disable llm-research`.

### Install on a New Machine

```bash
git clone https://github.com/Robin9989Law/llm-research.git
cd llm-research
bash ./scripts/install.sh
```

`scripts/install.sh` syncs the plugin to `~/.gemini/config/plugins/llm-research`, installs `epistemic-discipline.md` into `~/.gemini/config/rules/epistemic-discipline.md` (backing up any modified existing file first), and runs `agy plugin validate --strict`. In addition, the bundled `hooks.json` (`SessionStart` via `scripts/ensure_global_rules.py`) automatically provisions `epistemic-discipline.md` into `~/.gemini/config/rules/` if absent on first session startup.

## Updating & Extending

- **Update rules**: Edit `rules/AGENTS.md` directly.
- **Add a skill**: Create `skills/<skill-name>/SKILL.md` inside this plugin directory.
- **Add lifecycle hooks or MCP configs**: Place `hooks.json` or `mcp_config.json` directly at the plugin root (`~/.gemini/config/plugins/llm-research/`).
- **Bump version**: Increment `"version"` in `plugin.json` after meaningful updates.
