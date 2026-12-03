# LLM-research

End-to-end adversarial research audit and execution toolkit for ML/LLM projects, bundling **research discipline rules**, **pre-proposal scientific framing & paper-card audits**, **pre-compute experimental redline, stats & figure audits**, **multi-account Colab GPU execution & reusable precomputation**, **multi-session closed-loop orchestration**, **`.tex` manuscript writing & polishing**, and **mutually blind mock review & rebuttal packages**.

## Included Components

- **Rules** (`rules/AGENTS.md`): Default Simplified Chinese plain-language working agreement (academic prose reserved for final `.tex` writing), six literature novelty & pre-discussion search-first criteria, five LLM experimental design principles, eight adversarial audit iron laws, and stage-scoped skill loading + fingerprint-isolated GPU precomputation discipline.
- **Skills & Accompanying Assets (6 Skills)**:
  1. `research-novelty-and-framing-audit`: Mandatory `Pre-Discussion Hard Gate` (search & read primary texts before recommending or concluding), project kickoff & Notion multi-database setup (`Step 0`), plain-Chinese 3-layer framing (`研究大方向 → 具体小问题 → 核心待验证命题`) & 6 boundary questions for colliding papers, domain-term back-substitution & zero-numeric pre-screening, active falsification against 3 wrapper-stitch patterns, primary-text reading ledger, and retraction/erratum + preprint-warning vs peer-reviewed-rejection checks.
     - `references/audit_templates.md`: Standardized search log, 3-column colliding-paper table, 4-column metric-alignment table, primary-text reading ledger, 6-question boundary checklist, and 10-point framing redline checklist.
     - `references/proposal_and_antislop.md`: 3-tier commitment calibration (`可交付主线` / `审慎探索` / `边界确认`), section forbidden-claim contracts, and Chinese anti-slop guidelines.
     - `references/notion_workspace_blueprint.md`: Multi-database Notion kickoff architecture, canonical SQL DDL schemas, anomaly-log rules, and verified Notion MCP serialization rules.
     - `scripts/audit_paper_card.py`: Zero-dependency auditor for reading notes and paper cards (`--note`, `--mode` across `page-grounded` / `structure-grounded` / `source-limited`, `--manifest` with `max_pdf_pages` & sparse pages, boundary-safe figure/table/equation coverage checks, `--strict`, `--json`).
  2. `experiment-redline-audit`: Five-axis code/data/baseline/metric/gate audit, Builder shift-left preflight, Red-First counterexample tests, 5-dimensional generalization disclosure (`五维泛化性披露表`), and manuscript/artifact closure gates.
     - `references/builder_preflight_checklist.md`: Eight-point 0-compute pre-handoff checklist (prompt zero-leak, JSON example validity, dual-oracle/chance-null bounds, GPU VRAM/KV-cache sizing, atomic `--resume` parity, incomplete-arm gating, smoke positive/negative control partitioning & binary unit-pass futility stop without p-value peeking, and append-only holdout ledger logging).
     - `references/figure_and_reporting_stats.md`: Plain-Chinese ML/LLM statistical reporting pitfalls (interaction fallacy, CI vs PI, overlapping error bars, small-sample/skewed diagnostics) and 5-step publication-figure QA checklist.
     - `scripts/audit_dataset.py`: Zero-dependency Python stdlib JSONL auditor (duplicate IDs, cross-split leakage, parallel alignment, label/stratum checks) plus append-only holdout access ledger (`--record-holdout` / `--check-holdout` into `.research/holdout_access.jsonl`, blocking exploratory-to-confirmatory reuse with `HOLDOUT_CONTAMINATION`).
     - `scripts/audit_stats.py`: Zero-dependency statistical redline & confirmatory auditor (`mcnemar` exact paired test, `power` Connor 1987 sample-size calculation, `null-check` Rademacher sign-flip + Clopper-Pearson upper CI, and `cluster-bootstrap` by `item_id` with Phipson–Smyth p-value, `--non-inferiority-margin`, and `INCOMPLETE_MISSING_ARMS` gating).
     - `scripts/audit_paper.py` (with `_paper_ext/`): Zero-dependency manuscript, bibliography & figure auditor covering `tex-sync`, `bib-check`, `svg-check`, `claim-hygiene`, plus **5 Phase 1B extensions**:
       1. `bib-check --verify-doi`: CrossRef / offline-mock DOI metadata verification (`_paper_ext/bib_doi.py`).
       2. `svg-layout-check`: SVG schematic canvas width, effective font pt size, off-canvas text anchors, and risky element audit (`_paper_ext/figure_audit.py`).
       3. `pdf-text-check`: Effective glyph size (`Tf`/`Tm`/`cm`) audit on plain and `FlateDecode` PDF content streams (`_paper_ext/figure_audit.py`).
       4. `fig-lint`: Static AST/regex preflight for Python plotting scripts (`jet`/`rainbow`/`hsv` colormaps, `<300` DPI, non-editable vector fonttype, unlogged drops, missing uncertainty cues) (`_paper_ext/figure_audit.py`).
       5. `consistency-sweep`: Manuscript trailing-zero precision drift, rounding drift, self-reference/SD term mixing, and equivalent physical/time unit mixing (`_paper_ext/consistency.py`).
     - `examples/test_redlines_template.py`: Reusable `GoldAccessTrap`, nested-`<think>` parser boundary cases, dual extreme-positive / paired-null gate checks, prompt-example / zero-leak / `--resume` idempotency helpers, 4-witness theory check (`check_theory_four_witnesses`), AST reachable-call verification (`check_tests_reference_symbols`), and runtime `ImplementationCallGuard`.
  3. `colab-gpu-experiment-ops`: Multi-account Google Colab GPU execution & experiment ops (MCP + `colab` CLI `--auth=adc --config` isolation, `COLAB_CLI_ASSIGN_RETRIES=0`, `G4/A100/H100` rotation, `>=80%` utilization tuning, `G4` FP64 vs `A100` TTFT hardware separation, `*/25` keep-alive daemon cron, 24h pre-reclaim evacuation, and cross-session handoff).
     - **GPU 可复用指纹隔离预计算（Plain-Chinese Overview）**：等待盲审放行（`HOLD`）且卡已在线时，绝不让显卡干等空转，也不偷跑未过审代码或 Holdout 测试集；改为在独立目录内优先执行三类**可复用预计算**：(a) 逐题直存未解析原始输出 `raw_generations.jsonl`（后续改评分脚本只在 CPU 重算几秒钟）；(b) 与待审算法无关的输入共享缓存（已冻结基线生成、检索索引、固定提示词 KV-cache 前缀）；(c) 已获批扩样本池的幂等 `--resume` 增量分片。所有缓存必须绑定 `input_fingerprint`（联合哈希代码 SHA、提示词模板、模型权重与解码参数），输入一改自动作废重算。
  4. `multi-session-research-ops`: New-project 3-session bootstrap (`Coordinator` main window + spawned `Blind Reviewer` & `GPU Experiment Runner` peers via `@skill:conversations`), plain-language Simplified Chinese working rule (`通俗直白的简体中文大白话` until `.tex` writing), read-only `reviews/*.md` protection, 5-stage gate lifecycle (`GO_PLAN` / `GO_SMOKE` / `GO_FULL` / `GO_CLOSEOUT` / `CONDITIONAL` / `STOP & FIX`), 4-question substantive sign-off (template `(e)`), 2-round deadlock breaker (`《分歧对照单》` via template `(f)`), `User Ruling` scientific-integrity guardrails, main-session coding-subagent delegation, `HOLD` & `STOP & FIX -> Archive -> Re-Audit` recovery, `Safe Review-Window GPU Prep` (`评审等待期防显卡空转` with isolated frozen-SHA execution), Smoke-before-Scale gating, and Section 4 compute-priority scheduling (`P0 > P1 > P2` parallel `invoke_subagent` dispatch + waiting-mode deferral).
     - `references/handoff_templates.md`: Ready-to-send handoff templates across 3-session `ConversationService` bootstrap, Coding Subagent dispatch, Reviewer `commit SHA` submission, GPU Executor four-state messages, 4-question substantive sign-off (`(e)`), 2-round Disagreement Sheet (`(f)`), reusable fingerprint precomputation & anomaly log (`(g)`), and compute-priority escalation.
  5. `paper-writing-and-polishing`: Activated **only** upon entering formal `.tex` drafting, academic polishing, or submission packaging (`Stage Gate`). Enforces anti-weak-result-whitewashing (never claim `"comparable"` without pre-registered TOST/non-inferiority margin), `[Evidence needed: ...]` / `[AUTHOR_INPUT_NEEDED: ...]` dual placeholders, 6-step macro-to-micro drafting/polishing workflow, `claim + evidence + boundary` alignment, Chinese-to-English 6-element reordering, 8-category `Results` slimming without hiding `qualification`/`edge_case` failures, and mandatory `audit_paper.py` closure checks.
     - `references/section_and_tone.md`: Section responsibilities, 8-category `Results` triage, modal verb strength calibration, and anti-AI-slop rules.
     - `references/submission_and_layout.md`: Venue-respecting submission checklist, 10-line ML/LLM data & code availability rules, LaTeX float/overflow diagnostics, and `audit_paper.py` preflight workflow.
  6. `mock-review-and-rebuttal`: Activated **only** for pre-submission mock peer review (`Stage A`) and journal/conference rebuttal packages (`Stage B`)—never replaces experiment-phase `Blind Reviewer`. Stage A spawns 3 isolated `research` subagents over one immutable packet (disclosing `同上下文模拟，不保证互盲` if isolation is unavailable), freezes severity-classified reports, and runs an independent `audit_paper.py` forensic sweep. Stage B prepares mutually blind per-reviewer `.tex` files with an anti-fabrication firewall (`VERIFIED_DONE` vs `REPORTED_DONE_UNVERIFIED`), forbids dodging leakage/statistical/truncation redlines as `out of scope`, and runs `audit_paper.py` before `audit_rebuttal.py`.
     - `references/review_and_rebuttal_playbook.md`: Isolated mock-review briefs, severity rubric, decision triage, mutually blind response rules, and reviewer-perspective checklist.
     - `scripts/audit_rebuttal.py`: Zero-dependency LaTeX rebuttal package auditor verifying `\RevisedExcerpt` / `\revtext` verbatim fidelity against `--manuscript`, non-empty comment/response count parity (`--expected-comments` / `--reviewer-counts`), and `--redline` equivalence against clean `--manuscript`.
     - `templates/`: `cover-letter.tex`, `response-to-reviewers.tex`, and `revised-manuscript-redline.tex`.
- **Self-Tests** (`tests/`): Run `env -u PYTHONPATH PYTHONDONTWRITEBYTECODE=1 pytest -v` across all 11 test modules (`test_llm_research_redlines.py`, `test_audit_stats.py`, `test_audit_paper.py`, `test_audit_paper_ext.py`, `test_theory_and_ast.py`, `test_rules_and_novelty.py`, `test_novelty_nature_ext.py`, `test_multi_session.py`, `test_stats_figure_docs.py`, `test_writing_skill.py`, and `test_rebuttal_auditor.py`).

## 上下文防膨胀与按科研阶段按需调配

1. **Progressive Disclosure（渐进式按需加载）**：Antigravity 启动时仅将各技能的简短 `description` 注入列表，**正文 `SKILL.md` 与 `references/` 均按当前阶段按需读取**，严禁在早期立题或跑实验时全量预读后续技能文档。推荐按四阶段切换：
   - **立题与文献查新**：仅读 `research-novelty-and-framing-audit`；
   - **实验实现、跑卡与多会话评审**：按需读 `experiment-redline-audit`、`colab-gpu-experiment-ops`、`multi-session-research-ops`；
   - **正式 `.tex` 写稿与投稿打包**：仅在实验收敛后启用 `paper-writing-and-polishing`；
   - **投稿前模拟审稿与返修**：仅在成稿审校或收到审稿意见后启用 `mock-review-and-rebuttal`。
2. **长会话上下文防膨胀（`/compact` 与 `conversations` 交接）**：当会话上下文变重、接近长程多轮阈值时，优先使用 `/compact` 压缩历史，或通过 `@skill:conversations` 另起新窗口并写入 `scratch/` 交接单，保持每轮推理精干。
3. **非科研仓库如何彻底关闭本插件**：`llm-research` 作为全局插件安装于 `~/.gemini/config/plugins/llm-research`；若在非科研工程项目中希望完全关闭其规则与技能注入，请直接执行 `agy plugin disable llm-research`（科研项目恢复时执行 `agy plugin enable llm-research`）。注意：项目级 `.agents/skills.json` 中的 `"exclude"` 仅过滤项目本地 `entries`，**不会**屏蔽已启用的全局插件。

## Separation with Global Rules & Installation

General epistemic principles (fact-grounding, epistemic boundaries, sobriety, verify-before-asserting) are stored in `global-rules/epistemic-discipline.md` and installed into `~/.gemini/config/rules/epistemic-discipline.md` so they remain always-on globally with zero duplication. Research-specific rules live inside `rules/AGENTS.md` so you can toggle them together with `agy plugin enable/disable llm-research`.

### Install on a New Machine

```bash
git clone https://github.com/Robin9989Law/llm-research.git
cd llm-research
bash ./scripts/install.sh
```

`scripts/install.sh` syncs the plugin to `~/.gemini/config/plugins/llm-research`, installs `epistemic-discipline.md` into `~/.gemini/config/rules/epistemic-discipline.md` (backing up any modified existing file first), and runs `agy plugin validate --strict`. In addition, the bundled `hooks.json` (`SessionStart` via `scripts/ensure_global_rules.py`) automatically provisions `epistemic-discipline.md` into `~/.gemini/config/rules/` if absent on first session startup.

## Third-Party Attribution

Portions of the paper-card auditing, figure/PDF/BibTeX/consistency auditing, rebuttal package auditing/templates, proposal commitment calibration, and experiment-log practices in `llm-research` are adapted from:

- **[Yuan1z0825/nature-skills](https://github.com/Yuan1z0825/nature-skills)** (commit `3f036d8`)
  - **Apache License 2.0** (`THIRD_PARTY_LICENSES/nature-skills-Apache-2.0.txt`): adaptations in `skills/research-novelty-and-framing-audit/scripts/audit_paper_card.py`, `skills/experiment-redline-audit/scripts/_paper_ext/` (`bib_doi.py`, `consistency.py`, `figure_audit.py`), `skills/mock-review-and-rebuttal/scripts/audit_rebuttal.py`, and `skills/mock-review-and-rebuttal/templates/` (`cover-letter.tex`, `response-to-reviewers.tex`, `revised-manuscript-redline.tex`), incorporating ideas from the Apache-2.0 `academic-figure-skill` QA workflow.
  - **MIT License** (`THIRD_PARTY_LICENSES/nature-skills-MIT-notices.txt`): adaptations of `skills/nature-proposal-writer` (`license: MIT`) in `skills/research-novelty-and-framing-audit/references/proposal_and_antislop.md` and `skills/nature-experiment-log` (`license: MIT`, `author: Jiahao8595`) across `skills/research-novelty-and-framing-audit/references/notion_workspace_blueprint.md`, `skills/colab-gpu-experiment-ops/SKILL.md`, and `skills/multi-session-research-ops/references/handoff_templates.md`.

## Updating & Extending

- **Update rules**: Edit `rules/AGENTS.md` directly (keep total size `<= 10240` bytes).
- **Add a skill**: Create `skills/<skill-name>/SKILL.md` inside this plugin directory.
- **Add lifecycle hooks or MCP configs**: Place `hooks.json` or `mcp_config.json` directly at the plugin root (`~/.gemini/config/plugins/llm-research/`).
- **Bump version**: Increment `"version"` in `plugin.json` after meaningful updates.
