<div align="center">
  <img src="assets/logo.png" alt="llm-research logo" width="108" />
  <h1>LLM 科研全流程严选 (<code>llm-research</code>)</h1>
  <p><strong>把“防泄题、防假阳、防空转、防口嗨”落到确定性程序上的轻量科研防坑工具包</strong></p>

  <p>
    <img src="https://img.shields.io/badge/version-v0.14.1-2563eb?style=flat-square" alt="version v0.14.1" />
    <img src="https://img.shields.io/badge/runtime-Python_3_stdlib-16a34a?style=flat-square" alt="Python stdlib only" />
    <img src="https://img.shields.io/badge/skills-6_staged_skills-7c3aed?style=flat-square" alt="6 staged skills" />
    <img src="https://img.shields.io/badge/auditors-5_CLI_+_3_ops_scripts-ea580c?style=flat-square" alt="5 CLI + 3 ops scripts" />
    <img src="https://img.shields.io/badge/rules-7.5_KB_slim-0d9488?style=flat-square" alt="7.5 KB slim rules" />
    <img src="https://img.shields.io/badge/tests-290_passed-15803d?style=flat-square" alt="290 passed" />
  </p>

  <p>
    <a href="#-为什么做它四大核心理念">核心理念</a> ·
    <a href="#-三会话闭环与六步科研流程">闭环架构</a> ·
    <a href="#-可视化与科研绘图双体系">可视化与绘图</a> ·
    <a href="#-六大按需技能">六大技能</a> ·
    <a href="#-五枚零依赖体检脚本">体检脚本</a> ·
    <a href="#-一分钟安装与升级">快速安装</a> ·
    <a href="#-手把手实战教程从开题到投稿一步不踩坑">实战教程</a> ·
    <a href="#-开源协议与第三方署名">开源协议</a>
  </p>
</div>

---

> [!IMPORTANT]
> **轻量高信噪设计（`v0.14.1`）**：拒绝重度状态机和日常打卡官僚门槛——常驻总规 [rules/AGENTS.md](rules/AGENTS.md) 仅 `7,678 B`（`~7.5 KB`），全部 6 份 `SKILL.md` 正文重构为场景化 `- [ ]` Checklist 后收口至 `<= 9,500 B`（总计 `44,167 B`，且均 `<= 51` 行），辅以 `PreToolUse` / `PreInvocation` 零误伤硬锁钩子（`schedule` 角色与 `< 20m`/`< 1200s` 高频防绕过拦截并放行 `*/25` GPU 保活、`DeleteConversation` 与偷看子智能体 `transcript.jsonl`/`task-*.log` 拦截、`reviews/*.md` 防覆写原件、`PreInvocation` 跳过子智能体与主窗 `400K`/`750K`/`1.1M` 三档递进换窗提醒）与三枚 P0 运维脚本（[`scripts/session_rotate.py`](scripts/session_rotate.py)、[`scripts/code_sha_gate.py`](scripts/code_sha_gate.py)、[`scripts/cu_ledger.py`](scripts/cu_ledger.py)），**平时大胆自由探索，只在「上卡前」「出结论前」「写稿返修前」三个真会翻车的关口由纯标准库脚本踩刹车**。标准科研仓目录参考见 [推荐工作区排布模板](skills/multi-session-research-ops/references/recommended_workspace_layout.md)（纯参考建议，非强制门禁）。

---

## 🎯 为什么做它：四大核心理念

| 理念 | 解决什么科研翻车点 | 具体怎么落地 |
| :--- | :--- | :--- |
| **1. 全程大白话，写稿再切学术腔** | 立题讨论与代码排查堆砌黑话、掩盖真正硬伤 | 全程用平实简体中文讲清因果与影响；**仅在正式 `.tex` 写稿与返修阶段**切换规范学术术语 |
| **2. 三成数据在前 ＋ 七成洞察在后** | 干堆一堆数字不讲样本量、分母、口径与实际意义 | 汇报严格“30% 完整句关键数值 ＋ 70% 大白话机理解释”，拒绝自嗨吹嘘 |
| **3. 显卡指纹隔离预计算** | 等独立盲审放行时 GPU 干等空转，或偷跑未过审代码 | 以 `input_fingerprint` 联合哈希版本/提示/参数，在隔离目录先算可复用生成与分片 |
| **4. 按阶段按需加载，不撑爆上下文** | 早期立题就把写稿、返修长手册一股脑塞进对话窗 | 依托渐进式披露，只读当前阶段对应技能与手册，非科研仓可一键 `agy plugin disable` |

---

## 🔄 三会话闭环与六步科研流程

<div align="center">
  <img src="assets/architecture.jpg" alt="llm-research 机制结构图" width="960" />
</div>

<details>
<summary>📐 展开查看纯文本结构图（Mermaid 版）</summary>

```mermaid
flowchart LR
    Boot["0. 先开启三会话框架"] --> S1["1. 立题：主控说想法 → 评审按方法论验证"]
    S1 --> S2["2. 设计：主控定范围与方案 → 评审过 GO_PLAN"]
    S2 --> S3["3. 实验：主控-评审-实验三方循环 (GO_SMOKE / GO_FULL / HOLD 预计算)"]
    S3 --> S4["4. 数据整理：主控汇总交评审 → 审定重做或补测"]
    S4 --> S5["5. 可视化：主控出方案 → 评审过红线 → 用户审核"]
    S5 --> S6["6. 写论文：主控出大纲过审 → 逐块写逐块评 → 模拟审稿返修"]
```

</details>

- **先开框架，六步接力不绕弯**：一启动就拉齐 **主控（`Hydrogen`） / 独立盲审（`Neon`） / 远端 GPU（`Hydrogen`）** 三会话——所有立题想法、实验范围与设计、整理后的数据、绘图方案和论文大纲，全部遵守 **“主控牵头起草 → 评审把关过线 → 才进算力/呈现用户/逐块动笔”**，彻底隔绝单窗口顺着作者瞎圆的惯性。
- **省 Token 四档分流与防空转硬规**：**快车道**（纯 UI/文案/非核心单测，免盲审）· **探索小样本快测车道**（闲置测试卡非 Holdout `N<=32` 隔离先测后评、收敛前零消耗盲审额度、探索数值禁入冻结正文，`N>32` 必经盲审签 `GO_SMOKE`/`GO_FULL`）· **轻审车道**（局部明确补丁，省前审）· **全套双盲**（防泄露/正式 `N>32` 主跑/统计必走全门禁）；等待 `invoke_subagent`/`send_message` 依靠系统自动唤醒，**禁设 `schedule` 轮询或派子智能体偷看**（`schedule` 仅限远端 `*/25` GPU 保活）；子智能体按 `research`/`flash_lite`（只读）、`flash`（改码/`pytest`/汇总）、`High`（`GO_PLAN`/`GO_FULL`/`GO_CLOSEOUT` 红线拍板）分级并**一任务一弃**；主窗 `~80k–100k Token` 早换窗，跨窗只传结论标签、`commit SHA` 与 `file:line` 锚点。

---

## 📊 可视化与科研绘图双体系

### 1. 过程可视化：右侧栏中文科研看板（MCP App）
内置纯 Python 标准库驱动的科研驾驶舱（[dashboard/server.py](dashboard/server.py) ＋ 离线预打包单文件 [dashboard/assets/dashboard.html](dashboard/assets/dashboard.html)，约 `584 KiB`），**用户侧零 `node_modules`、零额外依赖**：

- **两处一键唤起**：右侧辅助栏 `+` 菜单打开**「科研看板」**（`aux_pane`），或在任意对话中说“打开科研看板 / 刷新科研驾驶舱”触发 `open_research_dashboard`（返回紧凑结构化概览与 3 行中文摘要）。
- **4 阶段 × 12 里程碑交付门禁**：实时核对**立题查新 · 跑卡实验 · 写 `.tex` 稿 · 模拟审稿**全部真实产物与审计结果，未检测到产物一律标为未开始。
- **双模式热力矩阵与健康时间线**：支持在**「实验臂 × 分片预计算矩阵」**与**「7 格红线检查热力格」**之间切换，并按时间展示 5 枚体检脚本历史通过率与双格式异常记录。
- **只读白名单与 Holdout 绝对零泄露**：严格封禁 `/`、`$HOME`、`.ssh`/`.config` 等敏感目录及 `--record-holdout` / `--write-macros` / 无 fixture 联网 DOI；永远不读取盲测数据集正文，仅核对 `.research/holdout_access.jsonl` 账本元信息，混用即刻标红 `HOLDOUT_CONTAMINATION`。

### 2. 成果可视化：论文科研绘图规范与四重程序质检
结合 [`figure_and_reporting_stats.md`](skills/experiment-redline-audit/references/figure_and_reporting_stats.md) 与 [`audit_paper.py`](skills/experiment-redline-audit/scripts/audit_paper.py)，从“统计口径对齐、构图配色到成图字号校验”全程防错：

- **统计可视化防坑规范**：覆盖 **CI vs PI 区别**、**重叠误差棒禁肉眼推论**、**按图型核查清单**（配对差值图优先、`Mean ± SD / SEM / 95% CI` 显式标注）、**LLM Agent 必须画成迭代闭环架构图**、色盲友好配色（Okabe–Ito / Viridis，严禁 `jet`/`rainbow`）、真实印刷字号 `>= 5pt` 与矢量可编辑字体（`svg.fonttype = 'none'`、`pdf.fonttype = 42`）。
- **四道纯标准库插图体检命令**：
  - `svg-check`：核对 SVG 标注数值与 `metrics.json` 完全一致；
  - `svg-layout-check`：拦截越界截断、超栏宽、`> max` / `< 5pt` 过小字号及不安全外链脚本；
  - `pdf-text-check`：解析 PDF 底层 `Tf`/`Tm`/`cm` 变换核验真实物理落纸字号；
  - `fig-lint`：对绘图 `.py` 做 AST 静检，拦截彩虹色图、`< 300 DPI`、漏画误差棒与只导出 PNG 位图。

---

## 🧩 六大按需技能

> 每个阶段只按需读取对应技能手册，不一次性塞满上下文（点击中文名称即可直达对应 `SKILL.md` 与中文参考文档）。

| 阶段 | 技能名称 | 核心解决什么问题（含实验与可视化） | 关键配套参考 |
| :--- | :--- | :--- | :--- |
| **`01` 立题** | [**立题查新与精读审计**](skills/research-novelty-and-framing-audit/SKILL.md) | 先查后断、近邻文献原文六问边界、卡点跨路线文献灵感检索与受控验真、领域回代零数值初筛、三类伪创新反证与精读卡核验 | [查新与边界模板](skills/research-novelty-and-framing-audit/references/audit_templates.md) · [提案与防空话手册](skills/research-novelty-and-framing-audit/references/proposal_and_antislop.md) · [Notion 知识库蓝图](skills/research-novelty-and-framing-audit/references/notion_workspace_blueprint.md) |
| **`02` 红线与绘图** | [**实验红线、统计与图表审计**](skills/experiment-redline-audit/SKILL.md) | 零泄露隔离、公平基线、四问盲区立界与 4 项即时诊断灯、内置探针审计、0 算力双极点/零假设压测、统计功效、**科研绘图规范**与五维泛化披露 | [开发前左移自检表](skills/experiment-redline-audit/references/builder_preflight_checklist.md) · [红线细则与 CLI 参数](skills/experiment-redline-audit/references/redlines_and_cli_guide.md) · [统计汇报与科研绘图指南](skills/experiment-redline-audit/references/figure_and_reporting_stats.md) · [对抗反例单测模板](skills/experiment-redline-audit/examples/test_redlines_template.py) |
| **`03` 算力** | [**Colab 显卡运维与指纹预计算**](skills/colab-gpu-experiment-ops/SKILL.md) | 多账号 CLI/MCP 隔离、全链路诊断探针、“完一报一”逐格门控与停表转切、G4/A100/H100 分流、同路线 CPU/GPU 异步叠跑与共享缓存串行快测、`*/25` 保活 | [防空转缓存与 7 项交接细则](skills/colab-gpu-experiment-ops/references/gpu_idle_and_shared_cache.md)（含单格即刻全量回拉与 21.5–22h 防回收撤离规程） |
| **`04` 协作** | [**三会话闭环科研编排**](skills/multi-session-research-ops/SKILL.md) | 三会话闭环、前置分流决策树（结局 A/B/C）与禁无门控连跑、`GO_*`/`HOLD`/`STOP & FIX`、两轮熔断《分歧对照单》与省 Token 四档分级流 | [会话生命周期与换窗熔断细则](skills/multi-session-research-ops/references/session_lifecycle_ops.md) · [跨会话交接短模板](skills/multi-session-research-ops/references/handoff_templates.md) · [推荐工作区排布模板](skills/multi-session-research-ops/references/recommended_workspace_layout.md) |
| **`05` 写作与成图** | [**正式论文写作与排版润色**](skills/paper-writing-and-polishing/SKILL.md) | 防弱结果粉饰、缺失证据双占位符、中译英六要素重排、结果章节瘦身与**图表文字一致性收口** | [章节写法与去 AI 味手册](skills/paper-writing-and-polishing/references/section_and_tone.md) · [投稿声明与排版清单](skills/paper-writing-and-polishing/references/submission_and_layout.md) |
| **`06` 返修** | [**投稿前模拟审稿与互盲返修**](skills/mock-review-and-rebuttal/SKILL.md) | 投稿前 3 路隔离模拟审稿与互盲逐条 `.tex` 返修打包（含防编造验证标签） | [模拟审稿与返修手册](skills/mock-review-and-rebuttal/references/review_and_rebuttal_playbook.md) · [回复信与标红版模板](skills/mock-review-and-rebuttal/templates) |

---

## 🛡️ 五枚零依赖体检脚本

全部基于 Python 标准库编写，无需 `pip install` 第三方科研包，均支持 `--json` 严格有限输出（`allow_nan=False`）：

| 脚本名称 | 核心检查能力 | 适用场景 |
| :--- | :--- | :--- |
| [**精读卡定位检查** (`audit_paper_card.py`)](skills/research-novelty-and-framing-audit/scripts/audit_paper_card.py) | 精读卡页码/结构定位分级与漏图漏表机审 | 开题精读质量 |
| [**数据集与盲测隔离审计** (`audit_dataset.py`)](skills/experiment-redline-audit/scripts/audit_dataset.py) | 样本重复 ID、跨切分泄露、平行对齐与 `.research/holdout_access.jsonl` 盲测零污染校验 | 数据隔离与封存 |
| [**统计功效与置信度审计** (`audit_stats.py`)](skills/experiment-redline-audit/scripts/audit_stats.py) | McNemar 精确检验、`power`（Connor 1987）、`null-check`（Rademacher + Clopper-Pearson）与按 `item_id` 聚类 Bootstrap | 显著性与缺臂拦截 |
| [**论文、图表与一致性审计** (`audit_paper.py`)](skills/experiment-redline-audit/scripts/audit_paper.py) | `tex-sync`（JSON → `.tex` 宏防漂移）、`bib-check`（+ DOI 核验）、**`svg-check` / `svg-layout-check` / `pdf-text-check` / `fig-lint`**、`consistency-sweep`、`claim-hygiene` | **可视化成图质量**与图文一致 |
| [**返修一致性与防编造审计** (`audit_rebuttal.py`)](skills/mock-review-and-rebuttal/scripts/audit_rebuttal.py) | 返修 `\RevisedExcerpt` / `\revtext` 与正稿逐字等价性、逐条数量对齐及标红版一致性校验 | 投稿返修打包 |

<details>
<summary>📌 展开查看：规则文件分工与本地全量自测命令</summary>

- **全局防口嗨规则（[`global-rules/epistemic-discipline.md`](global-rules/epistemic-discipline.md)，`2,120 B`）**：安装至 `~/.gemini/config/rules/epistemic-discipline.md`，所有对话常驻约束“看清原貌核原件、先测再报完成、先通最小闭环、遇错直说、去自嗨、三成数据七成白话、防以偏概全与强阴性 `>= 5–6` 互异方向闸（串行单最优选＋后验重规划＋完一方向无论成败必兵分两路）”。
- **科研专属规则与技能正文预算（[`rules/AGENTS.md`](rules/AGENTS.md)，`v0.14.1`）**：总规保持 `7,678 B`（`~7.5 KB`，相比早期 `9,829 B` 缩减 `21.9%`），完整保留立题六准则、实验五原则（含负向对称限域）、对抗审查八铁律（含 `>= 5–6` 互异方向失败前置反事实分诊、`[底座/任务]` 停卡切换区隔、串行单最优选后验重规划与完一方向无论成败兵分两路）、`reviews/` 只读隔离与省 Token 防空转硬规；`6` 份 `SKILL.md` 正文总计 `44,167 B`（累计较 `57,775 B` `-23.6%`：`multi-session` `9,416 B`、`redline` `8,450 B`、`colab` `8,007 B`、`novelty` `7,653 B`、`writing` `6,378 B`、`mock-review` `4,263 B`）。
- **`PreToolUse` / `PreInvocation` 硬锁钩子（[`scripts/pretool_guardrails.py`](scripts/pretool_guardrails.py)）**：纯标准库、CWD 无关且 fail-open：① `schedule` 区分主控/盲审与 GPU 执行角色，禁用 `IsDaemon`/`< 20 分钟` cron 与 `< 1200s` `DurationSeconds` 高频抢卡/保活/轮询（放行 GPU `>= 20 分钟` 保活/`PRE_EVICTION_DRAIN` 与用户显式 `/schedule`）；② `run_command` 拦截 `ConversationService/DeleteConversation` 调用并提示改用 `UpdateConversation` 归档，并拦截偷看子智能体 `transcript.jsonl`/`task-*.log`（放行 `pytest`/`git diff`/`git log`/`git show`/`ls` 与用户明确授权）；③ `write_file`/`edit_file`/`apply_edits` 对覆写或非盲审新建 `reviews/*.md` 弹窗 `ask` 确认（放行 `*_response.md` 与盲审新报告）；④ `PreInvocation` 在 `< 1 ms` 内跳过子智能体并检测主窗三档膨胀（`400 KB`/`750 KB`/`1.1 MB`）或插件启动后升级并按档一次性注入轮换提醒。
- **P0 运维三件套（[`scripts/session_rotate.py`](scripts/session_rotate.py)、[`scripts/code_sha_gate.py`](scripts/code_sha_gate.py)、[`scripts/cu_ledger.py`](scripts/cu_ledger.py)）**：`session_rotate.py` 提供 `inspect`/`verify-ids`/`archive`/`anchor` 安全换窗与 UUID 核验；`code_sha_gate.py` 提供 `verify`（干净工作区＋`reviews/*.md` 签发 SHA 与 `HEAD` 对齐）与 `ast-scan`；`cu_ledger.py` 提供原子 `.research/cu_ledger.jsonl` 追加、`10 分钟` 空载 `IDLE_HOLD_STOPLOSS_ALERT` 与 `21.5h` `PRE_EVICTION_DRAIN` 汇总。
- **全仓单测（15 个测试模块，290 项用例）**：
  ```bash
  env -u PYTHONPATH PYTHONDONTWRITEBYTECODE=1 pytest -v
  ```

</details>

---

## 🚀 一分钟安装与升级

```bash
git clone https://github.com/Robin9989Law/llm-research.git
cd llm-research
bash ./scripts/install.sh
```

`install.sh` 会自动完成：`① 同步插件至 ~/.gemini/config/plugins/llm-research` → `② 备份并更新 ~/.gemini/config/rules/epistemic-discipline.md` → `③ 写入安装元数据并运行 agy plugin validate --strict 严格校验`。根目录 [hooks.json](hooks.json) 亦会在会话启动时自动补齐缺失的全局规则，并**无阻塞后台检测 `main` 分支新提交**（3600s 周期 / 300s 防抖，不拖慢启动；设 `LLM_RESEARCH_UPDATE_CHECK=0` 可关闭）。

- **检测到更新后一键安全升级**（经用户确认后执行，绝不静默覆盖；若目标为软链或 `.git` 开发目录则安全拒绝并提示手动 `git pull`；若本地基于尚未 `git push` 的开发提交通过 `install.sh` 安装，`--check` 会因本地 SHA 与远端 `origin/main` 不等而提示更新，建议先 `git push` 再重装）：
  ```bash
  # 先在临时目录拉取 main 并执行 agy plugin validate --strict，校验通过后再安全同步（失败不触碰原目录）与备份全局规则
  python3 ~/.gemini/config/plugins/llm-research/scripts/update_plugin.py --apply

  # 其他常用子命令：查看状态 / 立即联网检查 / 忽略当前远端提交提示
  python3 ~/.gemini/config/plugins/llm-research/scripts/update_plugin.py --status
  python3 ~/.gemini/config/plugins/llm-research/scripts/update_plugin.py --check
  python3 ~/.gemini/config/plugins/llm-research/scripts/update_plugin.py --dismiss
  ```

> [!TIP]
> - **升级后热刷新看板**：若在已打开的 Antigravity 窗口中升级本插件，请在 **MCP Servers** 设置页刷新重连 `llm-research_dashboard`。
> - **纯工程项目一键静默**：非科研仓库如需临时屏蔽全部科研规则与技能注入，运行 `agy plugin disable llm-research`（恢复用 `agy plugin enable llm-research`）。
> - **IDE / 桌面端 vs `agy` CLI 兼容**：规则、`6` 个技能、`5` 枚体检脚本与全局钩子在 **Antigravity 2.0 / IDE 与 `agy` CLI 下完全通用**；差异仅在于 `agy` CLI 终端不渲染图形网页版看板，调用 `open_research_dashboard` 时自动返回 `3` 行中文摘要＋结构化 JSON（多窗口并行盯卡也推荐在 Antigravity 2.0 / IDE 下使用）。

---

## 📖 手把手实战教程：从开题到投稿一步不踩坑

平时**直接按正常节奏写代码、做实验**，只在下面几个关键节点对 AI 说一句自然语言（或跑对应脚本），插件就会自动按阶段接入：

### 第一步：按标准六步科研流转使用（直接照着分工与口令走）

> 铁律：**先拉起三会话完整框架，再聊立题**。每一个关键产物（立题、方案、数据、可视化、大纲与论文章节）都经过 **主控 → 独立盲审** 双重过筛，才进下一步或交给用户拍板。

| 阶段 | 三方真实分工（谁做什么、谁把关） | 在主控直接怎么说 / 怎么触发 |
| :--- | :--- | :--- |
| **0. 开启框架** | **主控 / 评审 / 实验三方立好**：后续换新窗说“更换所有会话”即可一键接力 | “按 `multi-session-research-ops` 拉起三会话闭环”（老窗太重则说 **“更换所有会话”**） |
| **1. 立题阶段** | **主控说想法 → 评审验证**：主控转达你的直觉；**评审**按 `@skill:research-novelty-and-framing-audit` 做先查后断、撞车对照与反证审查 | “我想做 `XXX` 问题，核心直觉是 `YYY`，请转交独立盲审用我们的方法论严格验证可行性” |
| **2. 设计阶段** | **主控定大概范围（做什么 / 不做什么）并出实验设计方案 → 评审通过（`GO_PLAN`）后 → 才交实验会话** | “先锁定本项目做什么、不做什么的范围边界，起草实验设计方案送盲审签 `GO_PLAN`” |
| **3. 实验过程** | **主控 — 评审 — 实验三方循环**：实验跑卡并做 `*/25` 保活（`HOLD` 期间仅做隔离指纹预计算）→ 产出经评审签 `GO_SMOKE` / `GO_FULL` 或打回 `STOP & FIX` | “执行 `0` 算力检查后送盲审申领 `GO_SMOKE`；等待期间让实验会话防空转预计算” |
| **4. 数据整理** | **主控整理完交评审 → 评审判定重做与补测**：主控跑 `audit_dataset` / `audit_stats` 汇齐数据交评审，**评审指出哪些必须重做、哪些要补实验** | “派子智能体汇总本轮全量指标与统计检验证据，送盲审裁定哪些要重做、哪些需要补测” |
| **5. 可视化阶段** | **主控出方案 → 评审过 → 再给用户审核**：主控出构图配色方案并跑 `fig-lint` / `svg-check` / `pdf-text-check`；评审过口径红线后**才呈交用户审定** | “基于锁定数据出可视化绘图方案，自检字号与矢量输出后先过盲审，再发我终审” |
| **6. 写论文阶段** | **主控先写大纲 → 评审通过 → 逐块写、逐块评**：大纲过审锁定主张边界后，启用写作技能逐节起草、逐块送评，定稿前跑 `3` 路模拟审稿与 `audit_rebuttal` | “先出论文各节大纲与证据映射送盲审过线；过线后按‘逐块写、逐块评’推进 `.tex` 与返修” |

> 随时想看进度：在右侧辅助栏 `+` 点击**「科研看板」**，或对主控说 **“打开科研看板”**。

### 第二步：五个关键关口自己就能跑的体检命令示例

```bash
# 1. 开题：校验精读卡是否真实标注到原文页码与图表公式
python3 ~/.gemini/config/plugins/llm-research/skills/research-novelty-and-framing-audit/scripts/audit_paper_card.py \
  --note literature/paper_card_01.md --mode page-grounded --strict

# 2. 数据与盲测隔离：检查 train/dev/test 无重叠，并核查 Holdout 封存账本零污染
python3 ~/.gemini/config/plugins/llm-research/skills/experiment-redline-audit/scripts/audit_dataset.py \
  --splits data/train.jsonl data/dev.jsonl --check-holdout --dataset-file data/holdout.jsonl --holdout-ledger .research/holdout_access.jsonl

# 3. 统计红线：做 0 算力零假设假阳性检验；出总表前做按 item_id 分层的聚类 Bootstrap
python3 ~/.gemini/config/plugins/llm-research/skills/experiment-redline-audit/scripts/audit_stats.py null-check --help
python3 ~/.gemini/config/plugins/llm-research/skills/experiment-redline-audit/scripts/audit_stats.py cluster-bootstrap --help

# 4. 论文与插图：从 metrics.json 自动生成 .tex 宏防抄错，并审计绘图脚本与矢量字号
python3 ~/.gemini/config/plugins/llm-research/skills/experiment-redline-audit/scripts/audit_paper.py tex-sync --help
python3 ~/.gemini/config/plugins/llm-research/skills/experiment-redline-audit/scripts/audit_paper.py fig-lint --py-files scripts/plot_main.py --strict

# 5. 投稿返修：核验正文与回应信中 \revtext 修改摘录逐字一致、数量不漏条
python3 ~/.gemini/config/plugins/llm-research/skills/mock-review-and-rebuttal/scripts/audit_rebuttal.py --help
```

### 第三步：已经在跑半路的老项目怎么无痛接入？

如果你的项目已经运行到一半（根目录散着 `src/`、`tests/`、`scripts/`、`experiments/`、`outputs/`、`reviews/`），**千万不要在三会话并发跑卡中途强行大规模搬文件夹**：
1. **保持原有目录继续跑**：`v0.14.1` 不设强制目录检查，现有目录不会报错打断你；
2. **只先立住两根地基**：① 把真正的盲测评估登记到 `.research/holdout_access.jsonl`；② 坚持盲审写 `reviews/*.md`（只读）、整改回复另写 `*_response.md`；
3. **等闲置窗口期再参考整理**：需要规整文件夹或开新仓库时，按需对照 [推荐工作区排布模板](skills/multi-session-research-ops/references/recommended_workspace_layout.md) 整理即可。

---

## ⚙️ 日常维护与扩展

- **更新科研规则**：编辑 [rules/AGENTS.md](rules/AGENTS.md)（严格保持 `<= 10240 B`）。
- **新增技能 / 修改钩子**：在 `skills/<skill-name>/SKILL.md` 新增技能，或编辑 [hooks.json](hooks.json) / [mcp_config.json](mcp_config.json)。
- **发版核验**：同步更新 [plugin.json](plugin.json) 与 [dashboard/__init__.py](dashboard/__init__.py) 版本号，跑通全量 `pytest` 与 `agy plugin validate --strict`。

---

## 📄 开源协议与第三方署名

`llm-research` 在立题审视、精读卡校验、图表/PDF/BibTeX/数字一致性体检、返修模板与实验日志规范等方面参考并适配了以下开源项目与前端依赖库，均完整保留对应协议与声明：

- **`innovation-proposition-hunting`**：为立题反证查新、冲突文献审视与可证伪命题收敛流程提供早期方法论来源。
- **[Yuan1z0825/nature-skills](https://github.com/Yuan1z0825/nature-skills)**（commit `3f036d8`）：
  - **Apache License 2.0**（[nature-skills-Apache-2.0.txt](THIRD_PARTY_LICENSES/nature-skills-Apache-2.0.txt)）：适配用于 `audit_paper_card.py`、`_paper_ext/`（`bib_doi.py`、`consistency.py`、`figure_audit.py`）、`audit_rebuttal.py` 与 `skills/mock-review-and-rebuttal/templates/`（`cover-letter.tex`、`response-to-reviewers.tex`、`revised-manuscript-redline.tex`），并参考了 Apache-2.0 协议的 `academic-figure-skill` 图表质检流程。
  - **MIT License**（[nature-skills-MIT-notices.txt](THIRD_PARTY_LICENSES/nature-skills-MIT-notices.txt)）：适配了 `skills/nature-proposal-writer`（`MIT`）至 `proposal_and_antislop.md`，以及 `skills/nature-experiment-log`（`MIT`, `author: Jiahao8595`）至 `notion_workspace_blueprint.md`、`colab-gpu-experiment-ops/SKILL.md` 与 `handoff_templates.md`。
- **MCP App 看板前端预打包依赖**（[mcp-app-frontend-notices.txt](THIRD_PARTY_LICENSES/mcp-app-frontend-notices.txt)）：`@modelcontextprotocol/ext-apps`、`@modelcontextprotocol/client`、`@modelcontextprotocol/core`（Apache-2.0 / MIT 过渡协议），以及 `zod`、`@standard-schema/spec`、`content-type`、`@cfworker/json-schema`（MIT License）。
