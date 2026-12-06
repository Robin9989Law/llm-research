# 三会话生命周期、流转细节与僵局收口细则

本文档承载 `multi-session-research-ops` 的完整建窗、全会话接力、六步流转展开与 `3.1–3.3` 复审锁/僵局/User Ruling 操作细则；通用跨阶段纪律见 `rules/AGENTS.md`，交互消息模板见 `./handoff_templates.md`，等待期防空转与共享缓存细则见 `../../colab-gpu-experiment-ops/references/gpu_idle_and_shared_cache.md`。

## 1. 新项目三会话启动流程（`ConversationService` 4 步＋强制归档）

通过 `ConversationService`（`http://$ANTIGRAVITY_LS_ADDRESS/product.v1.ConversationService/<Method>`，携带请求头 `x-antigravity-csrf-token: $ANTIGRAVITY_CSRF_TOKEN`、`Content-Type: application/json`、`Connect-Protocol-Version: 1`）拉起两个独立同行会话（JSON 构造器见 `./handoff_templates.md` `(0)`）：

1. **先查重再去创建（`ListConversations`）**：建同行会话前，若 `$ANTIGRAVITY_PROJECT_ID` 非空则传 `"projectId": "$ANTIGRAVITY_PROJECT_ID"`（独立窗口不传）及 `"includeArchived": false` 调用 `ListConversations`，避免重复拉起评审或实验页。
2. **锁定主控窗口（`$ANTIGRAVITY_CONVERSATION_ID`）**：将本窗定为轻量化消息收发与总调度枢纽（默认 **Hydrogen High** `gemini-4-hydrogen-high`；非该模型则提示右上角切回）。可选 `UpdateConversation` 设 `title`/`tags`。
3. **拉起同行会话（`CreateConversation`）**：传 `"projectId": "$ANTIGRAVITY_PROJECT_ID"`（非空时）、`title`、`model`、`tags` 及含主控 `$ANTIGRAVITY_CONVERSATION_ID` 的 `prompt`（`[{"text": "..."}]`），记录两 `conversation.id`：
   - **独立盲审（`评审会话`）**：`"model": "gemini-4-neon-high"`（**Neon High**），负责对抗式 `LLM-research` 审查、维护 `reviews/*.md`（唯一写入方）及签发门禁。
   - **远程 GPU（`实验会话`）**：`"model": "gemini-4-hydrogen-high"`（**Hydrogen High**），负责显卡与 `*/25` 保活（`@skill:colab-gpu-experiment-ops`）、干净 `commit SHA` 同步、先冒烟后全量、原子 `.jsonl` 续跑及服从 `HOLD`。
4. **沙盒重放**：若终端沙盒拦截本地回环（连接被拒、`"Port ... not allowed for HTTP"` 或 HTTP 403），仅对该 `curl` 在沙盒外重跑一次。
5. **新开/单换会话必立即归档老会话**：按 `@skill:conversations` API，**凡新开会话（三方任一窗口，单换/全换同），新会话 `CreateConversation` 确认接管（老窗已空闲/收口）后，必须立即调用 `UpdateConversation` 设置 `"archived": true` 归档全部已退役老会话**（严禁把退役老对话继续留在活跃列表，也严禁使用 `DeleteConversation` 删转录）。

### 一键更换全部新会话接力协议（`"更换所有会话"` / `"全部换新会话"`）

用户发出 **“更换所有会话”** 时，主控禁重度读仓或手写总结，按 `5` 步接管：

1. **识别现存会话（`ListConversations`）**：盘点未归档窗口，区分**待退役旧三会话**与**已开/需 `CreateConversation` 新建的同行窗**（评审 `gemini-4-neon-high`；GPU `gemini-4-hydrogen-high`），绝不重开多余页。
2. **只读子智能体提锚点（保主控极轻）**：派 `1` 个只读 `invoke_subagent`（`research` / `flash_lite`）提最新 `commit SHA`、`reviews/*.md` 裁决、`.research/`（`holdout_access.jsonl`、`precompute_manifest.json`、`anomaly_log.md`）与旧三会话末尾进度/定时任务，缩成模板 `(h)` 回传主控。
3. **绑定并唤醒新同行（`CreateConversation` / `send_message`）**：本窗作新主控；缺同行窗按上文 4 步拉起，已有则 `send_message` 发模板 `(i)`（锁 `$ANTIGRAVITY_CONVERSATION_ID`、重申 `reviews/*.md` 只读及当前 `HOLD`/已批范围）。
4. **“先新后旧”平滑移交保活与强制归档**：**必须先等新 GPU 会话确认接管运行态并重建 `*/25` 守护任务回执后**，主控才通知旧会话收尾、停旧定时任务并立即调用 `UpdateConversation`（`"archived": true`）归档全部退役老会话，严防真空或双控抢卡。
5. **回传接管结果**：用“三成关键数据＋七成大白话”汇报新三会话 ID、显卡与门禁状态及已 `UpdateConversation`（`"archived": true`）归档的旧会话 ID。

### 自动化换窗与 `send_message <= 800 B` 锚点工具（`scripts/session_rotate.py`）

推荐直接用零依赖 CLI `python3 scripts/session_rotate.py` 替代手拼长命令与手抄 UUID：
- **盘点膨胀与插件版本过期（`inspect`）**：`python3 scripts/session_rotate.py inspect --transcript-warn-bytes 350000 --json`（调 `ListConversations(includeArchived=False)` + `GetConversation`，输出活跃会话 `id`、`title`、`runState`、`transcript_bytes`、`installed_version` 比对及 `needs_rotation` 列表）。
- **防 UUID 拼错门禁（`verify-ids`）**：`python3 scripts/session_rotate.py verify-ids --ids <ID1> <ID2> --json`（校验目标 UUID 在 `ListConversations` 中真实存在，防 `e664 -> e64a` 错写，缺失即非零退出）。
- **安全空闲归档（`archive`）**：`python3 scripts/session_rotate.py archive --ids <OLD_ID1> --json`（先 `GetConversation` 校验 `RUN_STATE_IDLE`，非空闲拒绝除非显式 `--force`；保留原 `annotations.title` 调 `UpdateConversation` 设 `archived: true` 并二次回查确认；**严禁调用 `DeleteConversation`**）。
- **紧凑锚点与 `send_message <= 800 B` 规则**：`python3 scripts/session_rotate.py anchor --repo <REPO> --max-bytes 800 --json` 提取 `HEAD SHA`、`git status --short`、最新 `reviews/*.md` 与 `.research/` 状态文件；跨会话 `send_message` 交接载荷应控制在 **`<= 800 B`** 紧凑锚点内，严禁粘贴千字长文或原始日志。

## 2. 六步闭环科研流转操作细则（Step 1–6）

1. **Step 1 — 立题验证（主控说想法 → 评审按方法论核验）**：
   - 先启动完整三会话闭环；用户在主控窗口说出初步研究想法，主控整理背景后转交独立盲审会话。
   - 独立盲审会话启用 `@skill:research-novelty-and-framing-audit` 执行“先查后断”、近邻原文比对、六问机制边界、零数值初筛与反向证伪分析，判定是否值得推进。
2. **Step 2 — 范围与实验设计（主控定“做与不做” + 出方案 → 评审签 `GO_PLAN` → 进实验会话）**：
   - 主控先与用户敲定清晰范围边界（做什么、明确不做什么），派子智能体起草实验设计方案（`docs/...`），并硬性写死 **主动前置分流决策树（Pre-Registered Decision Tree）**（含四问盲区立界、即时诊断灯与 **结局 A / B / C** 硬数字门槛）。
   - 重型/核心改动须先就方案文档签发 `GO_PLAN` 再写代码，随后将代码与 `0-compute` 验证（`pytest`、`--dry-run-scan-only --seed <smoke_seed>`、`--cpu-mock-smoke`）连同干净 `commit SHA`（附 `eval_manifest.set_sha256`、`content_manifest.set_sha256`）送审预核。
   - 仅当评审针对方案与代码签发 4 问齐全的 **`GO_PLAN`** 后，才交由 GPU 实验会话进入同步与上卡流程。
3. **Step 3 — 实验过程三方循环（主控 ↔ 评审 ↔ 实验）**：
   - **主动前置分流决策树与逐格门控**：上卡（含 `Stage 0_PLAN` / `Stage 2_PILOT`）前写死三类硬数字门槛——**结局 A（真破局扩全量）**、**结局 B（半破撞天花板，立即拆因禁止硬扩 `N`）**、**结局 C（梯度反伤或底座 `doc_headroom < 10 pp`，立即调档或止损转切）**。严禁一次性无门控连跑完 `C1→C2→C3` 全套消融；必须逐格回报诊断灯过门控后再起下一臂。
   - **`0-GPU Pre-Sync` 与等待期防空转**：待审分支保持 `HOLD`，先在远端同步 `git pull --ff-only` 或 `git archive` 并跑通 `pytest` 与 `--dry-run-scan-only`；等待期防空转与共享缓存快测严格遵循 `../../colab-gpu-experiment-ops/references/gpu_idle_and_shared_cache.md`。
   - **冒烟 → 修复 → 全量循环**：拿到精确 `<commit_sha>` 的书面 `GO_SMOKE` 后由实验会话跑 `--smoke-n`（在 `STOP & FIX` 后须重做 `0-GPU Pre-Sync`）；将冒烟指标、诊断灯、截断与均衡汇报给评审拿到 `GO_FULL` 后再授权全量跑卡（如 `--seed 202603`）。
   - **单格回拉与 `PRE_EVICTION_DRAIN`**：单格完成即于当次 `*/25` 巡检内全量回拉（禁攒多格），按 `/proc/uptime` 监控到 VM 满 `21.5–22h` 强制执行 `PRE_EVICTION_DRAIN` 防回收撤离并切换新卡 `--resume`。
4. **Step 4 — 实验数据整理（主控整理交评审 → 审定重做与补测）**：
   - 主控派子智能体结合 `audit_dataset.py` 与 `audit_stats.py`（聚类 Bootstrap、功效与缺臂检查）整理结果矩阵与异常日志，交独立盲审会话核对真实性、对比公平性与统计口径，拍板重做、补测对齐或锁定项并留存 `reviews/`。
5. **Step 5 — 可视化阶段（主控出方案 → 评审过红线 → 呈用户审核）**：
   - 数据锁定后，主控出可视化方案并跑通 `audit_paper.py` 插图检查（`fig-lint`、`svg-check`、`svg-layout-check`、`pdf-text-check`）；先由评审过线后，主控再呈交用户终审。
6. **Step 6 — 写论文与投稿阶段（大纲过审 → 逐块写、逐块评）**：
   - 动笔前主控先送全文大纲与主张–证据映射给评审核查（锁 `EXACT` / `NARROWER` 与证据不漏项）。大纲过审后按 `@skill:paper-writing-and-polishing` 切正式英文学术写作，严格“逐块撰写、逐块送评”（配合 `audit_paper.py`），收口后评审签 `GO_CLOSEOUT` 并接 `@skill:mock-review-and-rebuttal`。

## 3. 紧急恢复、复审锁、僵局熔断与 User Ruling 细则（3.1–3.3）

一旦触发 `STOP & FIX` 或红线（`STRICT_NO_TRUNCATION_VIOLATION`、`DEV_CONVERGENCE_GATE_FAILED`、`DATA_LEAKAGE_DETECTED`、类别严重偏斜、分数异常塌缩或 **结局 B/C**），立即执行 4 步恢复（**结局 B/C** 须停在当前格止损拆因或调档转切，严禁惯性续跑后续臂或硬扩 `N`）：
1. **立即冻结**：向 GPU 会话发 **`HOLD`**，暂停排队全量任务并保活健康运行时与心跳。
2. **隔离污染产物**：本地与远端同步把污染输出移入 `outputs/.../archive_<reason>/`；严禁覆盖或在污染断点上 `--resume`。
3. **子智能体 `RED->GREEN` 修复**：派编码子智能体将回复写入独立 `reviews/YYYY-MM-DD_*_response.md`（原 `reviews/*.md` 严格只读），修根因并补确定性对抗 `RED->GREEN` 单测，重跑全套 `0-compute` 检查。
4. **复审闭环**：推新 `commit SHA` -> 拿评审复审签发 -> 重跑 `Smoke` 通过后再解锁全量。

### 3.1 复审锁范围

`STOP & FIX` 触发复审时，评审拦截权限严格锁定于以下 3 项：
1. **(i) 原阻断项关闭**：原阻断性 `Finding ID` 是否真正解决；
2. **(ii) 新 `git diff` 回归**：新 `git diff` 内引入的 **P0 / P1 回归**；
3. **(iii) 存量漏报 P0（`origin=missed_p0`）**：新发现的原有 **P0 科学诚信或正确性缺陷**，须附精确 `file:line` 与可复现反例并显式标记 `origin=missed_p0`。

复审新发现的纯风格/文档（**P2**）及未改代码上的非回归偏好（**P1**），一律记为 `Non-Blocking Note`，严禁触发 `STOP & FIX`。

### 3.2 两轮僵局熔断协议

- **区分“修出新 Bug”与“设计僵局”**：补丁引入的新 P0 回归不计僵局次数；仅当 **同一稳定 `Finding ID`**（或同一核心设计/边界取舍）经历 **连续 2 轮 `STOP & FIX`** 仍未收敛时触发熔断。
- **冻结改码并升级**：第 2 轮仍未收敛时，**立即冻结改码**、算力保持 **`HOLD`**，按 `./handoff_templates.md` 模板 `(f)` 发出四要素 **《分歧对照单》**：
  1. `核心分歧`（稳定 `Finding ID` 与核心争议点）
  2. `双方证据与复现输出`（各方 `file:line` 引证与可复现输出）
  3. `影响边界`（对主张成立性、指标与下游阶段的精确影响）
  4. `三选一收口路径`：**(1) `0-compute` 判别测试**（确定性 CPU/解析检验定分）；**(2) `CONDITIONAL (NARROWER)` 降级或砍枝**（收窄主张或砍争议分支）；**(3) 提交用户终裁**（交用户做 `User Ruling`）。

### 3.3 `User Ruling` 科学诚信与原话溯源边界

- **允许裁决范围**：`User Ruling` **仅限** 工程实现、工具链、模型选择、项目范围或表述取舍；**严禁** 豁免以下实证/诚信红线：
  - `data leakage`（数据泄露） | `fabricated/altered metrics`（篡改或编造指标）
  - `invalid statistical口径`（失效统计口径） | `undisclosed truncation or limitations`（未披露截断或局限性）
- **必填字段与 `HOLD` 不变量**：每条 `User Ruling` 须含 `user_quote`（逐字原话，禁把 `"继续推进"`、`"尽快"`、`"go ahead"` 等泛泛催促曲解为放行缺陷或跳限制授权）、`scope_locked`（锁定范围/折中方案）与 `required_claim_disclosure`（强制披露声明，保留局限须以 `CONDITIONAL (NARROWER)` 写明）。等待 `User Ruling` 期间，GPU 会话须始终保持 **`HOLD`**。
