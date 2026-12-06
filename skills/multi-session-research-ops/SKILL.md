---
name: multi-session-research-ops
description: >-
  编排主控、独立盲审与 GPU 执行三会话闭环科研：支持一键更换全部新会话平滑接力、send_message 门禁审查、四档分流（含探索小样本先测后评）、HOLD/STOP & FIX 止损恢复与省 Token 锚点交接。
---

# 三会话闭环科研编排

统筹 **主控会话**、**编码子智能体**、**独立盲审会话** 与 **远程 GPU 执行会话** 的协同门禁协议，确保“零自审放行、零未审烧卡”。通用工作语言（简体中文与 30%/70% 大白话）、`rules/AGENTS.md` 省 Token 硬规（`schedule` 禁轮询与 `*/25`/`PRE_EVICTION_DRAIN`、模型分级 `research`/`flash_lite`/`flash`/`inherit` 与一任务一弃、`~80k–100k` 换窗归档、极简 `send_message`、模糊参数不猜填）为本协议前置底座。

> 门禁模板见 [references/handoff_templates.md](./references/handoff_templates.md)；建窗/换窗、流转与熔断细则见 [references/session_lifecycle_ops.md](./references/session_lifecycle_ops.md)；等待期防空转与共享缓存快测见 [gpu_idle_and_shared_cache.md](../colab-gpu-experiment-ops/references/gpu_idle_and_shared_cache.md)；目录布局见 [references/recommended_workspace_layout.md](./references/recommended_workspace_layout.md)。

## 0. 三会话绑定与换窗接力入口

- **模型与角色锁定**：`主控会话`（`$ANTIGRAVITY_CONVERSATION_ID`）与 `远程 GPU`（`实验会话`）用 `"model": "gemini-4-hydrogen-high"`（**Hydrogen High**）；`独立盲审`（`评审会话`）用 `"model": "gemini-4-neon-high"`（**Neon High**）。
- **建窗与强制归档**：先 `ListConversations` 查重再 `CreateConversation`；**凡新开或单/全换会话确认接管后，必须立即调用 `UpdateConversation` 设 `"archived": true` 归档退役老会话（严禁使用 `DeleteConversation`）**，详见 `./references/session_lifecycle_ops.md` §1 与模板 `(0)`。
- **一键更换全部新会话（`"更换所有会话"` / `"全部换新会话"`）**：按 `./references/session_lifecycle_ops.md` 5 步接力——`ListConversations` 盘点 -> 只读子智能体用模板 `(h)` 提锚点 -> `send_message` 发模板 `(i)` 唤醒新同行 -> **“先新后旧”**等新 GPU 会话确认接管并重建 `*/25` 后再停旧任务并 `UpdateConversation` 归档全部退役老会话。

## 1. 三会话专属职责边界

遵循 `rules/AGENTS.md` 工作语言与 `reviews/*.md` **严格只读**（仅独立盲审写入，整改写 `reviews/YYYY-MM-DD_*_response.md`）：

| 角色 | 专属职责与工具 | 严禁红线 |
| :--- | :--- | :--- |
| **主控会话**（`Hydrogen High`） | 保持主上下文极轻：专职收发 `send_message`、跟踪门禁、派 `invoke_subagent` 干活、汇总结论与大白话答疑 | 严禁在主上下文直接干重活（检索/多文件排查/跑测/改码一律派子智能体）；禁自审签门禁与编辑 `reviews/*.md` |
| **编码子智能体**（`invoke_subagent`） | 改码、写对抗式 `RED->GREEN` 单测、跑本地 `0-compute` 检查（`pytest`、`--dry-run-scan-only`）及写 `*_response.md` | 严禁推送未验改动、直连触发远程 GPU 跑卡或修改 `reviews/*.md` |
| **独立盲审会话**（`Neon High`） | 保持主上下文极轻，唯一可维护 `reviews/*.md` 与签发门禁；每个交付物均新派 `1` 个全新零先验只读 `invoke_subagent` 评审 | 严禁在盲审主上下文直接承担重度读文件、全仓检索或批量跑测；严禁复用旧子智能体或主窗直审（否则视为无效非盲审）；禁直接改源码 |
| **远程 GPU 会话**（`Hydrogen High`） | 主上下文仅留 `*/25` 保活、消息路由与汇总，实操派 `gpu-experiment-runner`；抢卡即第一时间预拉模型缓存防空载回收；单格完成即全量回拉（禁攒多格），VM 满 `21.5–22h` 执行 `PRE_EVICTION_DRAIN` | 未获书面签发禁跑正式及 `N>32` 任务（仅允许按 §4 探索小样本快测车道跑非 Holdout `N<=32` 诊断，且严禁替代正式签发）；禁在 `STOP & FIX` 污染目录续跑 |

*测试审计配合 `@skill:experiment-redline-audit`，硬件与 Colab 执行配合 `@skill:colab-gpu-experiment-ops`。*

## 2. 六步流转、4 问签发与主动前置分流决策树

评审签发门禁（`GO_PLAN` / `GO_SMOKE` / `GO_FULL` / `GO_CLOSEOUT` / `CONDITIONAL`）须用模板 `(e)` 实质回答 **4 问**：
1. **Q1 — 数据与产物真实性**：核验磁盘/`commit SHA` 真实产物与哈希（`GO_PLAN` 适配为前置输入、数据集与“做/不做”边界核对）；
2. **Q2 — 基线执行与参数等价性**：核验等价预算/上下文/超参（`GO_PLAN` 适配为计划基线公平性与算力预算核对）；
3. **Q3 — 主张强度与证据对齐**：标明 `EXACT` 或 `NARROWER`（受 `User Ruling` 约束须写明精确降级范围；**正负结论双向适用**，阴性/失败亦须标 `[实现/超参/规模]`，禁升格全称壁垒或大词包装）；
4. **Q4 — 主动证伪尝试**：至少 `>= 1` 条具体证伪核查，附 `file:line` 与原文引用（`> ...`）或清单 `SHA-256`（转发 `会话 ID / commit SHA / 模型 / 实测数值` 必核对原件）。

- **六步流转骨架**（完整细节见 `./references/session_lifecycle_ops.md` §2）：
  - **Step 1 立题**：主控转想法 -> 盲审按 `@skill:research-novelty-and-framing-audit` 先查后断、原文核对与反证。
  - **Step 2 设计与预审**：主控敲定“做与不做”并起草方案（硬性写死下方决策树）；**重型/核心改动须先就方案文档签发 `GO_PLAN` 再写代码**，随后连同 `0-compute` 验证与干净 `commit SHA` 送审预核。
  - **Step 3 实验循环**：**任何一张卡一抢到手，不管后续指令或签发是否已到，第一时间就地预拉模型缓存，绝不干等空载被系统回收**（严禁碰 Holdout 或无签发擅跑 `N>32`）；再按 **主动前置分流决策树**、**等待期防空转**与 **`Smoke -> Fix -> Full`** 闭环推进，单格完即于当次 `*/25` 回拉，满 `21.5–22h` 执行 `PRE_EVICTION_DRAIN`。
  - **Step 4–6 数据、图表与写稿**：`audit_dataset.py` + `audit_stats.py` 审定重做/锁数 -> `audit_paper.py` 过线后再呈用户 -> 先大纲过审再按 `@skill:paper-writing-and-polishing` “逐块写、逐块评”，收口签 `GO_CLOSEOUT` 接 `@skill:mock-review-and-rebuttal`。

### 主动前置分流决策树（Pre-Registered Decision Tree）与等待期安全规则
- **决策树与逐格门控**：上卡（含 `Stage 0_PLAN` / `Stage 2_PILOT`）前必须先写死**四问盲区立界**、**即时诊断灯**及三类硬数字门槛：
  - **结局 A（真破局扩全量）**：跨种子与基线净增益及 `doc_headroom` 达标且诊断灯无塌缩/反伤，才准扩全量；
  - **结局 B（半破撞天花板）**：中间探针改善但终效卡死，**必须立即拆因定位**，严禁靠硬扩 `N` 烧卡碰运气；
  - **结局 C（梯度反伤或底座无余量）**：主/副梯度失衡、高熵噪点或目标底座 `doc_headroom < 10 pp`，因底座饱和切往高余量任务及 `HOLD` 停当前跑卡可即刻执行（仅标 `[底座/任务]` 作用域）；但不得借此直接判方法论失败或全线收工。
  - **冻结/转切/换题前置反事实分诊闸**：执行层对饱和底座切高余量任务或停当前卡 `HOLD` 可即刻落盘（标 `[底座/任务]`），但任何**方法论降级、方法论失败定性、全线冻结或换新题**，必须附 `[实现/超参/规模]` 作用域并同时满足 **`>= 5–6` 个互异方向性探索失败**（跨越**层位、容量、对齐目标、优化配方**、架构变体或跨社区替代路线中至少 `5` 个独立方向且各自排净工程假阴性）+ `experiment-redline-audit` 四维反事实分诊 + **`已观测事实 / 待排工程假阴性 / 缺失对照`** 三栏摊平；`< 5` 个方向严禁停摆收工、贴“本质不可行/信息论死结”标签或推“全线冻结/换新题”，只记窄设定局部观测并推进下一互异方向；**多路线探索必须串行推进，每次只做当前最有把握的 `1` 条路线，做完后基于实证后验动态重规划下一路线（禁并行铺多路线浪费 CU 或机械照旧表硬跑；同维调学习率/换种子仅计 `1` 个方向）；且每方向完结（无论成败）后验复盘必兵分两路：一路盘点至今全部真实数据与结论、深挖凝练最深刻有创新价值的科学问题深入探索，另一路依最新后验开辟新互异试错方向（落卡仍坚持只跑最有把握的 `1` 条）**。
  - **严禁“一次性无门控连跑完 `C1→C2→C3` 全套消融”**——多臂消融默认**逐格回报诊断灯过门控后再起下一臂**。
- **等待期与 `0-GPU Pre-Sync`**：待审分支保持 `HOLD`，先远端同步跑 `pytest` 与 `--dry-run-scan-only`；任何卡一抢到手不等后续指令即第一时间就地预拉模型缓存防空载被系统回收，并按 **评审等待期防显卡空转**（[gpu_idle_and_shared_cache.md](../colab-gpu-experiment-ops/references/gpu_idle_and_shared_cache.md)）仅做缓存预热、合成探针（`<= 0.88 * VRAM`）或独立隔离 frozen SHA 目录的 `GO`-locked 上游基线。严禁碰 Holdout（防 `HOLDOUT_CONTAMINATION`）、严禁在 `STOP & FIX` 目录续跑；收到 `GO_SMOKE`/`GO_FULL` 立即抢占切回，长等无安全任务即停 `40GB` `A100` 止损。

## 3. `HOLD`、`STOP & FIX`、复审锁与 `User Ruling` 红线

一旦评审签发 `STOP & FIX`，或冒烟/逐格门控触发红线（泄露、高截断、塌缩，或前置决策树 **结局 B 撞天花板 / 结局 C 梯度反伤与余量不足**）：
1. **立即发 `HOLD`** 冻结排队全量任务并保活健康运行时（**结局 B/C** 停在当前格止损拆因或调档转切，禁惯性续跑后续臂或硬扩 `N`）；
2. **隔离污染产物**至 `outputs/.../archive_<reason>/`（禁覆盖或 `--resume`）；
3. **编码子智能体 `RED->GREEN` 修复**：写 `reviews/YYYY-MM-DD_*_response.md`（原 `reviews/*.md` 只读）、补对抗单测、重跑 `0-compute`；
4. **推新 `commit SHA` 复审** 并重跑 `Smoke` 后再解锁全量。

- **复审锁 3 项权限**（细节与两轮僵局/`User Ruling` 字段展开见 `./references/session_lifecycle_ops.md` §3.1–3.3）：仅限 `(i) 原阻断项关闭`、`(ii) 新 git diff 回归`（P0/P1）、`(iii) 存量漏报 P0（origin=missed_p0）`；其余 P2 与非回归 P1 一律记 `Non-Blocking Note`。
- **僵局与 `User Ruling` 不可豁免红线**：同一稳定 `Finding ID` 连续 2 轮 `STOP & FIX` 触发冻结改码并按模板 `(f)` 发四要素《分歧对照单》；`User Ruling` 须附逐字 `user_quote`（`HOLD` 不放松），且 **严禁** 豁免以下 4 条底线：
  `data leakage` | `fabricated/altered metrics` | `invalid statistical口径` | `undisclosed truncation or limitations`

## 4. 四档车道分流与算力优先级调度

1. **算力优先与优先级并行子智能体派发**：从 Step 3 调起 **评审等待期防显卡空转**（`0.88 * VRAM`、久等停 `40GB` `A100`），同步请评审优先签发 `GO_SMOKE` / `GO_FULL`（期间非阻塞评审进入静默等待）。无写冲突子智能体并行派发（冲突用 `Workspace: "share"`/`"branch"`），优先级：**P0（阻塞算力与门禁修复）> P1（预同步与等待期防空转）> P2（非阻塞杂务）**。
2. **四档车道分流**：
   - **快车道（免盲审）**：纯 UI、纯文档或非核心单测，本地直接验证闭环；
   - **探索小样本快测车道（先测后评、N<=32 收敛前零消耗盲审额度）**：闲置测试卡非 Holdout 探索硬上限 **`N<=32`**，隔离目录与探索种子，**严禁接触 Holdout（防 `HOLDOUT_CONTAMINATION`）、严禁覆写冻结基线或复用 `STOP & FIX` 污染目录**，校验 `0 NaN/Inf` 后上卡先测后评；**探索期具体数值严禁写入冻结正文**；任何 **`N>32`** 扩跑或正式结论必先签 **`GO_SMOKE` / `GO_FULL`**；
   - **轻审车道（省前审）**：边界明确小补丁，跳 Stage-0，跑通 `0-compute` 直接复核；
   - **全套双盲**：核心架构、防泄露、正式 `N>32` 主跑与统计改动。
3. **省 Token 与换窗底座**：等待期禁 `schedule` 轮询（仅限 GPU `*/25` 与 `PRE_EVICTION_DRAIN`）、模型分级（`research`/`flash_lite` 读、`flash` 改测、`inherit` 终审）与一任务一弃、`~80k–100k` 换窗归档、极简 `send_message` 及跨窗转发 `会话 ID / commit SHA / 模型 / 实测数值` 原件核对，均严格执行 `rules/AGENTS.md`。
