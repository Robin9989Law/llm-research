---
name: mock-review-and-rebuttal
description: >-
  执行投稿前模拟审稿（三视角隔离评审＋数值核查）与互盲 LaTeX Rebuttal 回复包核验，内置防编造与文本一致性检查。仅用于投稿前模拟审稿与返修，绝不替代实验阶段独立盲审。
---

# 投稿前模拟审稿与互盲返修

**严格适用边界**：本技能**仅用于投稿前的期刊/会议模拟同行评审（阶段 A）与收到审稿意见后的返修回复包准备（阶段 B）**，绝不替代 `multi-session-research-ops` 中各阶段的独立盲审员（`Blind Reviewer`，按 `rules/AGENTS.md` 对每个交付物新派全新零先验只读 `invoke_subagent`），也严禁混入实验内部门禁标记。检查清单、分级表与话术模板见 [review_and_rebuttal_playbook.md](./references/review_and_rebuttal_playbook.md)。

## 场景 1：投稿前建立不可变评审包与三视角模拟审稿（阶段 A）

- [ ] **构建单一不可变评审数据包**：仅放入用户提供的稿件/材料、已核实的章节图表锚点、缺失文件边界说明及通用 ML/LLM 评审维度；严禁预先塞入人工挑出的槽点、疑似缺陷或另一审稿人的草稿。
- [ ] **并行新派 3 个隔离 `research` 子代理（`invoke_subagent`）**：预设三份侧重说明（1 原创性与边界；2 方法与统计严谨性；3 可复现性、图表与清晰度），每次新派 3 个独立零先验 `research` 子代理各自只收同一数据包与对应侧重（禁复用旧上下文）；若环境无法隔离，必向用户明示 **`同上下文模拟，不保证互盲`**。
- [ ] **各自冻结报告与问题分级**：横向对比前先冻结三份报告，严禁为造差异或抹平重叠而改写；问题拆为 `Major Concern`（仅核心论点立不住时标 `Blocking: Yes`，否则 `Blocking: No`）与 `Minor Comment`（绝不标 `Blocking`），每条配齐稳定编号、`Claim pointer`、`Evidence pointer`（缺则写 `location not provided`）与 `Resolution test`；无问题层直写 `None identified from the supplied material`（禁硬凑）。

## 场景 2：审后取证核验与大白话汇总

- [ ] **独立运行 `audit_paper.py` 取证审计**：三份报告冻结后，运行 `skills/experiment-redline-audit/scripts/audit_paper.py`（`tex-sync`、`bib-check`、`consistency-sweep`、`claim-hygiene`）并复核人工算术、上下界与汇总口径；严禁将审计结果回灌给审稿子代理或伪装成审稿人共识。
- [ ] **大白话汇总阻塞项与修改步骤**：用**通俗易懂的简体中文（大白话）**向用户总结三方共识阻塞项、权重差异、取证审计问题与可落地修改步骤。

## 场景 3：互盲 LaTeX 返修与防编造答复包（阶段 B）

- [ ] **拆解审稿决定与编辑硬指令**：依据实际决定（`Major Revision`、`Minor Revision`、`Revise & Resubmit`、`Transfer` 或 `Appeal-like`）分类（禁凭语气猜测），先提炼编辑硬性指令再为每位审稿人意见编号。
- [ ] **按审稿人分文件严格互盲**：内部单独维护策略追踪表；对外用 `./templates/response-to-reviewers.tex` 为**每位审稿人生成彼此独立的 `.tex` 回复文件**（配套 `./templates/cover-letter.tex` 与 `./templates/revised-manuscript-redline.tex`），内部统一中性编号（`Comment 1`、`Comment 2`），绝不泄露或引用其他审稿人。
- [ ] **防编造防火墙标签**：仅亲眼核查代码、测试、`audit_paper.py` 或修改稿段落后才标 `VERIFIED_DONE`；仅口头声称“已修/已补”无核验证据者必标 **`REPORTED_DONE_UNVERIFIED`**（或 `AUTHOR_INPUT_NEEDED`）；审稿人遗漏正文已有内容归为 **`CLARIFY_EXISTING`**，视作路标不够醒目，正面回答并优化行文，禁反呛。
- [ ] **不可让步红线禁标 `out of scope`**：严禁用 `out of scope` / `OUT_OF_SCOPE` 逃避**数据泄露**、**统计学硬伤**（检验错误、多重未校正、无依据写打平）及**截断率/完整实验披露缺失**。
- [ ] **强制两步顺序自动审计（不可颠倒）**：每次改稿后，① 先跑 `python3 skills/experiment-redline-audit/scripts/audit_paper.py`（`tex-sync`、`bib-check`、`consistency-sweep`、`claim-hygiene`）；② 再跑 `./scripts/audit_rebuttal.py --manuscript <clean.tex> --response <response.tex> [--redline <redline.tex>] [--expected-comments N | --reviewer-counts R1:5,R2:3] --json` 核验 `\RevisedExcerpt` / `\revtext` 逐字对齐、非空条目一致与红线稿等价性。
