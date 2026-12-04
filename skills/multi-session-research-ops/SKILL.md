---
name: multi-session-research-ops
description: >-
  编排主控、独立盲审与 GPU 执行三会话闭环科研：支持一键更换全部新会话平滑接力、send_message 门禁审查、快/轻/全三档分流、HOLD/STOP & FIX 止损恢复与省 Token 锚点交接。
---

# 三会话闭环科研编排

用于统筹协调 **主控会话**、**编码子智能体**、**独立盲审会话** 与 **远程 GPU 执行会话** 的标准操作协议，确保“零自审放行、零未审烧卡”。

各门禁的具体启动命令与消息模板见 [references/handoff_templates.md](./references/handoff_templates.md)；新建或重组项目时的目录结构可选参考 [references/recommended_workspace_layout.md](./references/recommended_workspace_layout.md)（非阻塞参考）。

## 0. 新项目三会话启动流程（`@skill:conversations`）

启动新科研项目时，将当前主窗口设为主控会话，并通过 `ConversationService`（`http://$ANTIGRAVITY_LS_ADDRESS/product.v1.ConversationService/<Method>`，携带请求头 `x-antigravity-csrf-token: $ANTIGRAVITY_CSRF_TOKEN`、`Content-Type: application/json`、`Connect-Protocol-Version: 1`）拉起两个独立同行会话：

1. **先查重再去创建（`ListConversations`）**：在创建同行会话前，当 `$ANTIGRAVITY_PROJECT_ID` 非空时携带 `"projectId": "$ANTIGRAVITY_PROJECT_ID"` 调用 `ListConversations`（独立窗口不传 `projectId`；固定传 `"includeArchived": false`），避免恢复项目时重复拉起评审或实验标签页。
2. **锁定主控窗口（`$ANTIGRAVITY_CONVERSATION_ID`）**：立即将当前主窗口定为 **轻量化消息收发与总调度枢纽**（专职收发 `send_message`、跟踪门禁、通过 `invoke_subagent` 派发干活子智能体并向用户大白话答疑，禁止在主上下文亲自承接重型读写排查），默认使用 **Hydrogen High**（`gemini-4-hydrogen-high`；若当前处于其他模型，开跑前提示用户在界面右上角切回该模型）。可选通过 `UpdateConversation` 设置 `title` 与 `tags` 便于识别。
3. **拉起两个同行会话（`CreateConversation`）**：调用 `CreateConversation`，传入 `"projectId": "$ANTIGRAVITY_PROJECT_ID"`（非空时）、`title`、`model`、`tags` 及包含主控 `$ANTIGRAVITY_CONVERSATION_ID` 的初始 `prompt`（`[{"text": "..."}]`），并记下返回的两个 `conversation.id`：
   - **独立盲审会话（`评审会话`）**：使用 `"model": "gemini-4-neon-high"`（**Neon High**）；负责对抗式 `LLM-research` 审查、维护 `reviews/` 台账以及签发 `STOP & FIX` / `GO` 门禁。
   - **远程 GPU 执行会话（`实验会话`）**：使用 `"model": "gemini-4-hydrogen-high"`（**Hydrogen High**）；负责显卡申请与保活（`@skill:colab-gpu-experiment-ops`）、干净 `commit SHA` 同步、先冒烟后全量与原子 `.jsonl` 续跑，并严格服从 `HOLD` 指令。
4. **沙盒重放规则**：若终端沙盒拦截本地回环请求（出现连接被拒、`"Port ... not allowed for HTTP"` 或 HTTP 403），仅针对该 `curl` 命令在沙盒外重跑一次。

### 一键更换全部新会话接力协议（用户指令：`"更换所有会话"` / `"全部换新会话"`）

当用户在新主控窗口发出 **“更换所有会话”**（或等价换窗接力命令）时，主控**不得**直接大量读仓或手写总结，立即按以下 `5` 步自动完成平滑接管：

1. **识别现存会话（`ListConversations`）**：调用 `ListConversations`（规则同上），自动盘点当前项目现存未归档窗口，区分**待退役旧三会话**与用户**已手动新开（或需自动 `CreateConversation` 新建）的同行窗口**（评审必须为 `gemini-4-neon-high`；GPU 执行为 `gemini-4-hydrogen-high`），绝不重复拉起多余标签页。
2. **只读子智能体提取锚点（保主控极轻）**：仅派发 `1` 个只读 `invoke_subagent` 提取当前工程最新 `commit SHA`、最近 `reviews/*.md` 裁决、`.research/`（`holdout_access.jsonl`、`precompute_manifest.json`、`anomaly_log.md`）以及旧三会话末尾进度与仍在跑的定时/GPU 任务清单，浓缩为模板 `(h)` 锚点交接单回传主控。
3. **绑定并唤醒新同行（`CreateConversation` / `send_message`）**：把本主控窗口标注为新协调枢纽；若目标新评审/新 GPU 窗口尚未建立则按 `## 0.` 模板拉起，若已存在则直接用 `send_message` 发送模板 `(i)` 的岗位激活＋锚点交接单（锁定本主控 `$ANTIGRAVITY_CONVERSATION_ID`、重申 `reviews/*.md` 只读隔离及当前 `HOLD` / 已批范围）。
4. **“先新后旧”平滑移交 GPU 保活**：**必须先等新 GPU 执行会话确认接管远端卡运行态并重建 `*/25` 守护定时任务回执后**，主控才向旧会话发出退役收尾通知并提醒/协助用户停掉旧定时任务与归档旧三窗口，严防保活真空或双控抢卡撞车。
5. **回传接管结果**：主控用“三成关键数据 ＋ 七成大白话”向用户汇报新三会话 ID 对照表、当前远端显卡与门禁状态，以及可安全关闭/归档的旧会话 ID 列表。

## 1. 角色分工、产物只读保护与工作语言

- **默认工作语言与全程通俗表达**：主控、评审与实验三方的汇报、`send_message` 跨会话消息以及面向用户的总结，一律默认使用 **简体中文**。从立题讨论、方案审查、红线报错、实验汇报到给用户答疑的全流程，所有会话都必须优先使用 **通俗直白的简体中文大白话** 讲清问题与实际影响，避免向用户堆砌生僻术语或未解释的缩写，**直到最后撰写正式论文阶段** 才切换为正式学术表达。代码标识符、文件路径、命令、`Finding ID` 以及门禁标签（`GO_PLAN` / `GO_SMOKE` / `GO_FULL` / `GO_CLOSEOUT` / `CONDITIONAL` / `STOP & FIX` / `HOLD`）保留英文原样。
- **独立评审产物只读保护**：主控与编码子智能体必须把 `reviews/*.md` 视为 **只读** 文件。只有独立盲审会话有权创建或更新 `reviews/*.md` 报告；主控与编码子智能体的整改回复必须另写到独立的 `reviews/YYYY-MM-DD_*_response.md` 文件中，严禁直接修改或覆盖原始评审文件。

| 角色 | 职责范围与可用工具 | 严禁红线 |
| :--- | :--- | :--- |
| **主控会话**（主窗口） | 保持主上下文极轻：专职收发 `send_message`、跟踪门禁、通过 `invoke_subagent` 派发检索/编码/验证子智能体、汇总结论与用户答疑 | 严禁在主上下文直接干重活（代码/文献检索、多文件读写排查、多轮本地测试及编码修改一律派子智能体，主控仅作极轻量确认）；严禁自审签发门禁；严禁编造未实测指标；严禁编辑 `reviews/*.md`（回复仅写 `*_response.md`） |
| **编码子智能体**（`invoke_subagent`） | 负责落地代码修复、编写对抗式 `RED->GREEN` 单测、跑本地 CPU 检查（`pytest`、`--dry-run-scan-only`）与同步文档 | 严禁推送未验证的改动或直接触发远程 GPU 跑卡；严禁编辑 `reviews/*.md`（整改记录写到独立的 `*_response.md`） |
| **独立盲审会话**（同行会话） | 通过 `invoke_subagent` 拉起零历史负担的 `LLM-research` 审计，核查方案、已推送 `commit SHA` 的改动、小样本冒烟与全量结果；是 `reviews/*.md` 的唯一写入方 | 严禁直接修改实现代码；严禁未经核验 `file:line` 与实测输出就轻信作者摘要 |
| **远程 GPU 执行会话**（同行会话） | 保持主上下文轻量，只留 GPU 保活定时任务（`*/25`）、消息路由与结果汇总；具体同步、`0-GPU Pre-Sync`、冒烟/全量启动与结果回拉核验均通过 `invoke_subagent` 派发（经 `define_subagent` 定义，如 `gpu-experiment-runner`） | 未收到主控转发的书面签发前严禁启动训练或评测；严禁在 `STOP & FIX` 污染目录上直接续跑；严禁在主上下文直接跑多步重型操作 |

*测试设计配合 `@skill:experiment-redline-audit`，Colab 与显存硬件执行配合 `@skill:colab-gpu-experiment-ops`。*

## 2. 五阶段闭环门禁状态机与 4 问实质性签发

评审每次签发门禁（`GO_PLAN`、`GO_SMOKE`、`GO_FULL`、`GO_CLOSEOUT` 或 `CONDITIONAL`）都必须采用 [references/handoff_templates.md](./references/handoff_templates.md) 中的模板 `(e)`，并对 **全部 4 个必答签发问题** 给出实质性核查结论：

1. **Q1 — 数据与产物真实性**：核验磁盘或锁定 `commit SHA` 上的真实产物、日志与清单哈希（处于 Stage-0 `GO_PLAN` 时，Q1 调整为 **前置输入与问题边界核对**：对照原始文档核验输入数据集、问题定义与范围假设）。
2. **Q2 — 基线执行与参数等价性**：核验各基线是否按等价的上下文、提示预算与超参数公平跑完（处于 Stage-0 `GO_PLAN` 时，Q2 调整为 **基线公平性与预算核对**：核验计划中的基线设置、算力预算与对齐控制）。
3. **Q3 — 主张强度与证据对齐**：明确标注 `EXACT` 还是 `NARROWER`。凡属收窄口径或受 `User Ruling` 约束的边界，必须写明降级后的精确范围。
4. **Q4 — 主动证伪尝试**：至少记录 `>= 1` 条具体证伪核查，并给出精确的 `file:line` 与原文引用（`> ...`）或清单 `SHA-256` 哈希。

1. **Stage 0 — 先开框架，主控抛想法 -> 盲审分析立题并签发 `GO_PLAN`**：
   - 先按 `## 0.` 启动完整三会话闭环；用户在 **主控窗口** 提出初步研究想法或方向直觉，由主控派只读子智能体整理资料后转交 **独立盲审会话** 具体执行文献查新、原文对比、反向证伪与边界剖析（形成 `docs/...` 预注册方案）。
   - 等评审给出 4 问齐全的 `GO_PLAN` 签发后，再进入编码实现或显卡准备。
2. **Stage 1 — 子智能体实现与 `0-compute` 本地验证**：
   - 带着明确的验收标准，通过 `invoke_subagent` 把实现与对抗式测试交给编码子智能体。
   - 确认末次修改后 **全部** 本地 `0-compute` 检查跑通（`pytest`、`--dry-run-scan-only --seed <smoke_seed>`、`--cpu-mock-smoke`）。
   - 将干净工作树提交并推送到 `origin/main`，记下短 `commit SHA` 以及 `eval_manifest.set_sha256`、`content_manifest.set_sha256`。
   - 通过 `send_message` 把 `commit SHA`、`file:line` 核查索引与实测检查输出发给评审会话。
3. **Stage 2 — 预同步、评审等待期安全算力准备（待审分支 `HOLD`）与书面冒烟门禁（`GO_SMOKE`）**：
   - 等待评审签发期间，待审分支的冒烟与全量评测保持 **`HOLD`**。先做 **`0-GPU Pre-Sync`**（通过 `git pull --ff-only` 或在无 `.git` 的 Colab 运行时上用 `git archive` 加文件一致性校验同步锁定 `commit SHA`，归档旧产物，并在远端跑通 `pytest` 与 `--dry-run-scan-only` 清单校验）。
   - **评审等待期防显卡空转**：若远程显卡已经就绪，**不要** 在等评审期间让卡干等空转，而应只运行与待审代码及 Holdout 集严格隔离的安全准备工作：
     1. **缓存预热**：提前下载并预热后续所需的模型权重与分词器到本地 `cache`；
     2. **硬件探针**：用合成或公开虚拟输入跑真实显存、KV-cache、对话模板与吞吐探针（例如验证峰值显存 `<= 0.88 * VRAM` 及 OOM 减半回退机制，绝不触碰 Holdout 切分）；
     3. **已获批冻结任务**：运行 **已获批、已冻结** 的独立上游资产或解耦基线——前提是其代码与输入已处于 `GO`-locked 冻结状态，与待审分支没有代码依赖或输出目录重叠，且 **必须在检出至 `GO`-locked 冻结 commit SHA 的独立隔离目录中执行**（严禁在刚同步过未批 `<commit_sha>` 的同一目录里直接开跑），或者先做显式 `git diff <frozen_sha> <commit_sha>` 核验，证明冻结 SHA 与待审 `<commit_sha>` 之间 loader/util/config 零共享改动。
   - **评审等待期硬红线**：
     - **严禁** 跑未获批待审分支的冒烟或全量评测；
     - **严禁** 触碰 Holdout 切分（防止 `HOLDOUT_CONTAMINATION`）；
     - **严禁** 在 `STOP & FIX` 污染目录上直接 `--resume`。
   - **高优抢占与兜底卡释放**：一旦评审签发 `GO_SMOKE` / `GO_FULL`，在当前原子预备批次收尾或暂停后立即把显卡切换给 `P0` 主线已批实验；若等待期间既无安全准备可做、评审耗时又长，按 `@skill:colab-gpu-experiment-ops` 停掉或退回临时兜底卡（如 `40GB` A100），避免白白烧掉 `CU`。
   - 若在 `0-GPU Pre-Sync` 后收到评审的 `STOP & FIX`，该预同步 `commit SHA` 立即作废，必须针对修复后的新 SHA 重做一次 `0-GPU Pre-Sync` 才能解锁冒烟。
   - 仅当收到评审针对该精确 `commit SHA` 发出的书面 `GO_SMOKE`（含全部 4 问实质作答）后，才向 GPU 执行会话派发 `--smoke-n`（小样本 + 专用冒烟种子）。
4. **Stage 3 — 冒烟审计门禁 -> 全量启动（`GO_FULL`）**：
   - 将冒烟 JSON、`dev` 收敛指标、截断与类别均衡情况及清单哈希交回评审会话。
   - 仅当评审针对冒烟明确给出 4 问齐全的 `GO_FULL` 签发后，才授权 GPU 执行会话启动 `N>=300` 全量跑卡（使用独立正式评测种子，如 `202603`）。
5. **Stage 4 — 全量运行收尾与并行审计（`GO_CLOSEOUT`）**：
   - 执行会话上报落盘输出路径与实测汇总指标；评审会话完成最终 4 问 `GO_CLOSEOUT` 审计并更新 `reviews/` 台账。

## 3. 紧急 `HOLD`、`STOP & FIX` 止损恢复、僵局熔断与复审锁范围

一旦评审签发 `STOP & FIX`，或冒烟/执行端触发红线（`STRICT_NO_TRUNCATION_VIOLATION`、`DEV_CONVERGENCE_GATE_FAILED`、`DATA_LEAKAGE_DETECTED`、类别严重偏斜或分数异常塌缩），立即执行以下 4 步：

1. **立即冻结**：向 GPU 执行会话发送 **`HOLD`**，暂停所有排队中的全量任务，同时保活健康运行时与心跳。
2. **隔离污染产物**：在本地与远端同时把污染输出目录移入 `outputs/.../archive_<reason>/`；严禁覆盖或直接在污染断点上 `--resume`。
3. **子智能体 `RED->GREEN` 修复**：派编码子智能体完成三件事：(a) 把回复写进独立的 `reviews/YYYY-MM-DD_*_response.md`（保持原 `reviews/*.md` 严格只读），(b) 修复根因并补一条能复现该故障的确定性对抗 `RED->GREEN` 单测，(c) 重跑全套 `0-compute` 检查。
4. **复审闭环**：推送新 `commit SHA` -> 拿到评审复审签发 -> 重跑 `Smoke` 验证通过后再解锁全量。

### 3.1 复审锁范围

因 `STOP & FIX` 触发复审时，评审的拦截权限严格锁定在以下 3 项之内：
1. **(i) 原阻断项关闭情况**：此前提出的阻断性 `Finding ID` 是否已真正解决；
2. **(ii) 新 `git diff` 引入的回归**：本次新 `git diff` 范围内新引入的 **P0 或 P1 回归问题**；
3. **(iii) 此前漏掉的存量 P0（`origin=missed_p0`）**：新发现的、原本就存在的 **P0 级科学诚信或正确性缺陷**，必须附带精确 `file:line` 与可复现反例，并显式标记 `origin=missed_p0`。

复审中新注意到的纯代码风格/文档问题（**P2**），以及未改动代码上的非回归型偏好建议（**P1**），一律记为 `Non-Blocking Note`，严禁以此触发 `STOP & FIX`。

### 3.2 两轮僵局熔断协议

- **区分“修出新 Bug”与“设计僵局”**：补丁写坏引入的新 P0 回归不计入僵局次数。仅当 **同一个稳定 `Finding ID`**（或同一核心设计/边界取舍）经历 **连续 2 轮 `STOP & FIX`** 仍无法收敛时，才触发僵局熔断。
- **冻结改码并升级**：同一 `Finding ID` 或核心分歧第 2 轮仍未收敛时，**立即冻结代码修改**，算力保持 **`HOLD`**，并按 [references/handoff_templates.md](./references/handoff_templates.md) 模板 `(f)` 发出四要素 **《分歧对照单》**：
  1. `核心分歧`（稳定的 `Finding ID` 与核心争议点）
  2. `双方证据与复现输出`（各方 `file:line` 引证与可复现输出）
  3. `影响边界`（对主张成立性、指标与下游阶段的精确影响）
  4. `三选一收口路径`：
     - **(1) `0-compute` 判别测试**：跑一个确定性的 CPU 或解析检验直接定分止争；
     - **(2) `CONDITIONAL (NARROWER)` 降级或砍枝**：收窄主张边界，或砍掉有争议的分支；
     - **(3) 提交用户终裁**：升级交由用户做出 `User Ruling`。

### 3.3 `User Ruling` 科学诚信与原话溯源边界

- **允许裁决范围**：`User Ruling` **仅限于** 工程实现、工具链选型、模型选择、项目范围或表述取舍。
- **不可豁免的实证红线**：`User Ruling` **严禁** 用来豁免任何实证或科学诚信红线：
  - `data leakage`（数据泄露）
  - `fabricated/altered metrics`（篡改或编造指标）
  - `invalid statistical口径`（失效统计口径）
  - `undisclosed truncation or limitations`（未披露截断或局限性）
- **必填字段与 `HOLD` 不变量**：每一条 `User Ruling` 记录都必须包含：
  - `user_quote`：用户逐字原话（严禁把 `"继续推进"`、`"尽快"`、`"go ahead"` 等泛泛催促曲解成放行缺陷或跳过限制的授权）；
  - `scope_locked`：精确锁定的适用范围或选定的折中方案；
  - `required_claim_disclosure`：强制披露声明文本（凡用户同意保留的局限性，必须以 `CONDITIONAL (NARROWER)` 显式写明）。
- 等待 `User Ruling` 期间，GPU 执行会话必须始终保持 **`HOLD`**。

## 4. 算力优先调度、并行子智能体派发与等待期静默

当远程 GPU 节点已就位且待审分支处于等待评审状态（未批分支 `HOLD`）时，**不要让显卡被动空等**：从 Stage 2 调起 **评审等待期防显卡空转** 任务（模型/分词器缓存预热、虚拟输入显存/KV-cache/吞吐硬件探针，或处于 `GO`-locked 冻结状态、使用独立隔离目录且零接触 Holdout 的上游资产/解耦基线），同时请评审会话 **优先签发阻塞卡点的 `commit SHA` 代码或冒烟门禁**，非阻塞事后审计报告靠后处理。一旦评审签发 `GO_SMOKE` / `GO_FULL`，待当前原子批次收尾后立即抢占切换给 `P0` 主线已批实验；若长等待期间没有安全准备工作可做，按 `@skill:colab-gpu-experiment-ops` 释放临时兜底卡（如 `40GB` A100）止损 `CU`。在主控正全力推进或疏通算力门禁期间，评审会话进入 **静默等待模式**：先把完成的非阻塞文档或收尾报告存盘在 `reviews/` 本地，等阻塞算力门禁打通后再发送，避免打断主控当前上下文。

### 优先级并行子智能体派发

- **独立任务并行派发**：当主控会话或远程 GPU 执行会话同时接到多个互不依赖的任务时，应 **并行** 发起多个 `invoke_subagent` 调用，而不是串行排队——前提是写入目标互不重叠（或通过 `Workspace: "share"` / `"branch"` 隔离，避免并发改同一个文件）。
- **明确优先级序列（执行 / 算力 / 送审）**：
  1. **P0（阻塞算力与门禁修复）**：修复 `STOP & FIX` 缺陷、执行冒烟或全量跑卡（收到 `GO_SMOKE` / `GO_FULL` 后立即平稳抢占评审等待期防显卡空转任务），或提交用于解锁已开机显卡的阻塞性 `commit SHA` 审计。
  2. **P1（预同步与评审等待期防显卡空转）**：`0-GPU Pre-Sync`、评审等待期防显卡空转任务（缓存预热、虚拟硬件显存/KV-cache 探针、处于 `GO`-locked 冻结状态的独立上游或基线运行）、环境准备与独立实验分支。
  3. **P2（非阻塞日常杂务）**：文档润色、界面/工具小修或历史台账整理（不得挤占 P0 派发，也不得打断进行中的 P0 门禁）。

## 5. 省 Token 与降往返分级流程

1. **三档车道分流（按风险定审级，不搞一刀切）**：
   - **快车道（免盲审）**：纯 UI、文案整理或非核心单测，本地跑通验证直接闭环，不惊动独立盲审会话；
   - **轻审车道（省前审）**：边界明确的小补丁或局部修 Bug，跳过 Stage-0 方案锁，改完跑通 `0-compute` 验证后直接送复核；
   - **全套双盲（必走全门禁）**：核心架构、防泄露、GPU 烧钱主跑与统计口径改动，必须走完 Stage-0 `GO_PLAN` 与全套门禁终审。
2. **动笔前 3 秒先摸真源码参数**：出方案或派活前，先实读目标函数签名、配置字段与真实报错行号，从源头压掉因猜错参数引发的 `REVISE_PLAN` 返工轮。
3. **主控只管收发调度 ＋ 只传锚点不抄全文 ＋ 轻活轻模型**：主控窗口严守轻量化收发与决策，代码排查、改动与跑测一律 `invoke_subagent` 下沉子智能体；跨会话与子任务交接统一用模板 `(h)` 只传 `commit SHA` / `文件:行号` / 实测命令与计数，不粘贴整文件或长日志；只读核查优先派发轻模型；主会话接近 ~150k Token 时主动 `/compact` 或切新窗接力。
