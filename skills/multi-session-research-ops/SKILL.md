---
name: multi-session-research-ops
description: >-
  编排主控、独立盲审与 GPU 执行三会话闭环科研：支持一键更换全部新会话平滑接力、send_message 门禁审查、四档分流（含探索小样本先测后评）、HOLD/STOP & FIX 止损恢复与省 Token 锚点交接。
---

# 三会话闭环科研编排

统筹 **主控**、**编码子智能体**、**独立盲审** 与 **远程 GPU** 协同门禁，确保“零自审放行、零未审烧卡”。工作语言（简体中文与大白话）及省 Token 硬规（`schedule`、`research`/`flash_lite`/`flash`/`inherit`、一任务一弃、`~80k–100k` 换窗、模糊参数不猜填）见 `rules/AGENTS.md`。

> 模板：[handoff_templates.md](./references/handoff_templates.md)｜生命周期：[session_lifecycle_ops.md](./references/session_lifecycle_ops.md)｜防空转：[gpu_idle_and_shared_cache.md](../colab-gpu-experiment-ops/references/gpu_idle_and_shared_cache.md)｜目录：[recommended_workspace_layout.md](./references/recommended_workspace_layout.md)。

## 1. 场景 1：新项目建窗 / 换窗接力与三会话边界

- [ ] **模型锁定与建窗查重**：主控（`$ANTIGRAVITY_CONVERSATION_ID`）与远程 GPU 用 `"model": "gemini-4-hydrogen-high"`（**Hydrogen High**）；独立盲审用 `"model": "gemini-4-neon-high"`（**Neon High**）；建窗先 `ListConversations` 查重再 `CreateConversation`。
- [ ] **强制归档退役老会话**：新开或单/全换会话确认接管后，立即 `UpdateConversation` 设 `"archived": true` 归档老会话（严禁 `DeleteConversation` -> `./references/session_lifecycle_ops.md` §1 与 `(0)`）。
- [ ] **一键更换全部新会话（`"更换所有会话"` / `"全部换新会话"`）**：按 `./references/session_lifecycle_ops.md` 5 步接力——`ListConversations` 盘点 -> 子智能体 `(h)` 提锚点 -> `send_message` `(i)` 唤醒新同行 -> **“先新后旧”**待新 GPU 接管建 `*/25` 后停旧任务并 `UpdateConversation` 归档老会话（可用 `scripts/session_rotate.py` 查膨胀、`verify-ids`、`archive` 与 `<=800 B` `anchor`）。
- [ ] **守住职责边界与 `reviews/*.md` 严格只读**：仅盲审写 `reviews/*.md`，整改写 `reviews/YYYY-MM-DD_*_response.md`；测试审计配合 `@skill:experiment-redline-audit`，硬件执行配合 `@skill:colab-gpu-experiment-ops`：

| 角色 | 专属职责与工具 | 严禁红线 |
| :--- | :--- | :--- |
| **主控会话**（`Hydrogen High`） | 保持主上下文极轻：专职收发 `send_message`、跟门禁、派 `invoke_subagent`、汇总答疑 | 严禁在主上下文直接干重活（检索/排查/跑测/改码）；禁自审与改 `reviews/*.md` |
| **编码子智能体**（`invoke_subagent`） | 改码、写 `RED->GREEN` 单测、跑 `0-compute`（`pytest`/`--dry-run-scan-only`）与写 `*_response.md` | 禁推未验改动、直连 GPU 或改 `reviews/*.md` |
| **独立盲审会话**（`Neon High`） | 主上下文极轻，唯一写 `reviews/*.md` 与签门禁；每交付物新派 `1` 个全新零先验只读 `invoke_subagent` | 严禁在盲审主上下文直接承担重度读文件、全仓检索或批量跑测；严禁复用旧子智能体或主窗直审（否则视为无效非盲审）；禁改源码 |
| **远程 GPU 会话**（`Hydrogen High`） | 仅留 `*/25` 保活、路由与汇总，实操派 `gpu-experiment-runner`；单格完成即全量回拉（禁攒多格），满 `21.5–22h` 执行 `PRE_EVICTION_DRAIN` | 无签发禁跑正式及 `N>32`（仅允许按 §4 探索小样本快测车道跑非 Holdout `N<=32` 诊断，且严禁替代正式签发）；禁在 `STOP & FIX` 目录续跑 |

## 2. 场景 2：六步流转、送审签发与前置分流决策树

- [ ] **Step 1 立题与 Step 2 设计先签 `GO_PLAN`**：主控转想法交盲审按 `@skill:research-novelty-and-framing-audit` 先查后断；设计期先定范围与决策树，**重型/核心改动须先就方案文档签发 `GO_PLAN` 再写代码**，随后连同 `0-compute` 与 `commit SHA` 送审（-> `./references/session_lifecycle_ops.md` §2）。
- [ ] **Step 3 实验循环（抢卡即预拉＋等待期防空转）**：抢卡按 `../colab-gpu-experiment-ops/SKILL.md` 预拉（**仅限已敲定的已知底座模型，未敲定前按 `rules/AGENTS.md` 追问不猜填**）；待审分支 `HOLD` 跑 `pytest`/`--dry-run-scan-only` 与 **评审等待期防显卡空转**（[gpu_idle_and_shared_cache.md](../colab-gpu-experiment-ops/references/gpu_idle_and_shared_cache.md)，仅限缓存预热、`<= 0.88 * VRAM` 探针或独立冻结 SHA 目录 `GO`-locked 基线；禁碰 Holdout `HOLDOUT_CONTAMINATION` 或 `STOP & FIX` 目录续跑；收到 `GO_SMOKE`/`GO_FULL` 切回，长等停 `40GB` `A100`）；单格完即回拉，满 `21.5–22h` `PRE_EVICTION_DRAIN`。
- [ ] **Step 4–6 数据、图表与逐块写稿**：`audit_dataset.py`+`audit_stats.py` 审定 -> `audit_paper.py` 过线呈用户 -> 大纲过审再按 `@skill:paper-writing-and-polishing` 逐块写评，签 `GO_CLOSEOUT` 接 `@skill:mock-review-and-rebuttal`。
- [ ] **签发门禁须用模板 `(e)` 实质回答 Q1–Q4**：覆盖 `GO_PLAN` / `GO_SMOKE` / `GO_FULL` / `GO_CLOSEOUT` / `CONDITIONAL`：① **Q1 数据与产物真实性**（核真实文件与哈希 / `GO_PLAN` 核前置输入）；② **Q2 基线与参数等价性**（核预算/上下文/超参）；③ **Q3 主张与证据对齐**（标 `EXACT`/`NARROWER`；**正负结论双向适用**，阴性标 `[实现/超参/规模]`，禁大词）；④ **Q4 主动证伪**（`>= 1` 条证伪核查，附 `file:line`、原话或 `SHA-256`；`会话 ID / commit SHA / 模型 / 实测数值` 核原件）。

### 主动前置分流决策树（Pre-Registered Decision Tree）

- [ ] **上卡前立界与三类结局**：`Stage 0_PLAN`/`Stage 2_PILOT` 写死**四问盲区立界**、**即时诊断灯**及硬门槛——**结局 A**（净增益与 `doc_headroom` 达标且诊断灯正常才扩全量）；**结局 B**（半破撞天花板即拆因，禁硬扩 `N`）；**结局 C**（梯度反伤或 `doc_headroom < 10 pp`，停当前卡 `HOLD` 或切高余量任务可即刻落盘，仅标 `[底座/任务]`）。
- [ ] **严禁无门控连跑消融**：**严禁“一次性无门控连跑完 `C1→C2→C3` 全套消融”**——多臂消融默认**逐格回报诊断灯过门控后再起下一臂**。
- [ ] **冻结/转切/换题前置反事实分诊闸**：饱和底座切高余量任务或停卡 `HOLD` 仅标 `[底座/任务]`；任何**方法论降级、方法论失败定性、全线冻结/换新题**必标 `[实现/超参/规模]` 并过 `rules/AGENTS.md` 铁律 8 与 `./references/handoff_templates.md` `(e)`/`(f)`：**`>= 5–6` 个互异方向性探索失败**＋**层位、容量、对齐目标、优化配方**四维分诊＋**`已观测事实 / 待排工程假阴性 / 缺失对照`** 三栏（`< 5` 个方向禁收工，记窄设定局部观测并推下一互异方向）；须**串行推进 `1` 条路线＋后验动态重规划**（禁并行铺多路线或照旧表硬跑，同维调学习率/换种子仅计 `1` 个方向），**每方向完结（无论成败）必兵分两路**（深挖科学问题 vs 开辟新互异试错方向）。

## 3. 场景 3：`HOLD`、`STOP & FIX`、僵局熔断与 `User Ruling` 红线

- [ ] **发 `HOLD` 与隔离污染产物**：遇 `STOP & FIX`、泄露/截断/塌缩或 **结局 B / 结局 C**，立即发 `HOLD` 停排队全量并保活运行时（停当前格止损或转切，禁续跑或硬扩 `N`），将污染产物移至 `outputs/.../archive_<reason>/`（禁覆盖或 `--resume`）。
- [ ] **子智能体 `RED->GREEN` 修复并推新 SHA 复审**：整改写 `reviews/YYYY-MM-DD_*_response.md`（原 `reviews/*.md` 只读）、补单测跑 `0-compute`、推新 `commit SHA` 复审并重跑 `Smoke` 后解锁全量。
- [ ] **复审锁 3 项权限**：复审仅查 `(i) 原阻断项关闭`、`(ii) 新 git diff 回归`（P0/P1）、`(iii) 存量漏报 P0（origin=missed_p0）`；其余 P2/非回归 P1 记 `Non-Blocking Note`（-> `./references/session_lifecycle_ops.md` §3.1–3.3）。
- [ ] **2 轮僵局熔断与 `User Ruling` 4 红线**：同稳定 `Finding ID` 连续 2 轮 `STOP & FIX` 冻结改码并发模板 `(f)`《分歧对照单》；`User Ruling` 附逐字 `user_quote`（保持 `HOLD`），**严禁**豁免：`data leakage` | `fabricated/altered metrics` | `invalid statistical口径` | `undisclosed truncation or limitations`。

## 4. 场景 4：四档车道分流与省 Token 调度

- [ ] **算力优先与优先级并行子智能体派发**：从 Step 3 调起 **评审等待期防显卡空转**（`0.88 * VRAM`、停 `40GB` `A100`），请评审优先签 `GO_SMOKE`/`GO_FULL`；无写冲突并行派发（冲突用 `Workspace: "share"`/`"branch"`），优先级：**P0（阻塞算力/门禁修复）> P1（预同步/防空转）> P2（非阻塞杂务）**。
- [ ] **按四档车道分流**：**快车道（免盲审）**（纯 UI/文档/非核心单测）；**探索小样本快测车道**（闲置卡非 Holdout `N<=32` 隔离先测后评、收敛前**零消耗盲审额度**、禁碰 Holdout `HOLDOUT_CONTAMINATION` 或复用 `STOP & FIX` 目录、**探索期具体数值严禁写入冻结正文**、`N>32` 或正式结论必签 `GO_SMOKE`/`GO_FULL`）；**轻审车道（省前审）**（明确小补丁，跳 Stage-0）；**全套双盲**（核心架构、防泄露、正式 `N>32` 主跑与统计）。
- [ ] **省 Token 硬规**：等待期禁 `schedule` 轮询（仅限 GPU `*/25` 与 `PRE_EVICTION_DRAIN`）、模型分级与一任务一弃、`~80k–100k` 换窗归档、极简 `send_message` 及原件核对，执行 `rules/AGENTS.md`。
