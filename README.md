# LLM-research

End-to-end adversarial research audit and execution toolkit for ML/LLM projects, bundling **research discipline rules**, **pre-proposal scientific framing audits**, **pre-compute experimental redline audits**, **multi-account Colab GPU execution ops**, and **multi-session closed-loop research orchestration**.

## Included Components

- **Rules** (`rules/AGENTS.md`): Six literature novelty & pre-discussion search-first criteria, five LLM experimental design principles, and eight adversarial audit iron laws.
- **Skills & Accompanying Assets**:
  - `research-novelty-and-framing-audit`: Mandatory `Pre-Discussion Hard Gate` (search & read primary texts before recommending or concluding), project kickoff & Notion multi-database setup (`Step 0`), adversarial literature search, primary-text reading ledger, single-tension & invariance logic checks, and micro-pilot gating.
    - `references/audit_templates.md`: Standardized search log, primary-text reading ledger, and 10-point framing redline checklist.
    - `references/notion_workspace_blueprint.md`: Multi-database Notion kickoff architecture, canonical SQL DDL schemas, and verified Notion MCP serialization rules.
  - `experiment-redline-audit`: Five-axis code/data/baseline/metric/gate audit, Builder shift-left preflight, and Red-First counterexample tests.
    - `references/builder_preflight_checklist.md`: Six-point 0-compute pre-handoff checklist (prompt zero-leak, JSON example validity, dual-oracle/chance-null bounds, GPU VRAM/KV-cache sizing, atomic `--resume` parity, incomplete-arm gating).
    - `scripts/audit_dataset.py`: Zero-dependency Python stdlib JSONL auditor (duplicate IDs, cross-split leakage, parallel alignment, label/stratum checks).
    - `examples/test_redlines_template.py`: Reusable `GoldAccessTrap`, nested-`<think>` parser boundary cases, dual extreme-positive / paired-null gate checks, and prompt-example / zero-leak / `--resume` idempotency helpers.
  - `colab-gpu-experiment-ops`: Multi-account Google Colab GPU execution & experiment ops (MCP + `colab` CLI `--auth=adc --config` isolation, `COLAB_CLI_ASSIGN_RETRIES=0`, `G4/A100/H100` rotation, `>=80%` utilization tuning, `G4` FP64 vs `A100` TTFT hardware separation, `*/25` keep-alive daemon cron, 24h pre-reclaim evacuation, and cross-session handoff).
  - `multi-session-research-ops`: New-project 3-session bootstrap (`Coordinator` main window + spawned `Blind Reviewer` & `GPU Experiment Runner` peers via `@skill:conversations`), main-session coding-subagent delegation, `HOLD` & `STOP & FIX -> Archive -> Re-Audit` recovery, Smoke-before-Scale gating, and Section 4 compute-priority scheduling (`P0 > P1 > P2` parallel `invoke_subagent` dispatch + waiting-mode deferral).
    - `references/handoff_templates.md`: Five ready-to-send handoff templates (3-session `ConversationService` bootstrap, Coding Subagent dispatch brief, Reviewer `commit SHA` submission, GPU Executor four-state messages, and compute-priority escalation).
- **Self-Tests** (`tests/test_llm_research_redlines.py`): Run `PYTHONDONTWRITEBYTECODE=1 pytest -v` to verify `GoldAccessTrap`, `<think>` parser boundary cases, dual-counterexample gates, prompt leak/JSON checks, `audit_dataset.py`, hooks, and handoff payload builders.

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
