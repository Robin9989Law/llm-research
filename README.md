# LLM 科研全流程严选 (`llm-research`)

面向机器学习与大模型（ML/LLM）科研的端到端防坑、审计与执行工具包：把**全局防口嗨认知纪律**、**开题查新与精读审计**、**上卡前实验红线与统计图表体检**、**多账号 Colab GPU 运维与指纹隔离预计算**、**三会话闭环科研编排**、**右侧栏中文科研看板（MCP App）**、**`.tex` 论文写作润色**以及**投稿前 3 路模拟审稿与互盲返修打包**整合成一套可直接落地的规范流水线。

---

## 四大核心理念

1. **全程大白话，写稿再切学术腔**：所有开题讨论、方案评审、代码体检与问题汇报默认使用平实、直白的简体中文，把数学符号、指标含义和代码缺陷翻成人话；只有在进入正式 `.tex` 论文稿撰写与学术润色阶段，才切换为规范学术用语。
2. **三成关键数据在前 + 七成白话洞察在后**：汇报实验结果与问题排查时，先用完整句讲清关键数值、样本量与口径含义（约 30%，禁止干堆数字），再用 70% 篇幅讲透因果机制、实际影响与边界条件。
3. **显卡指纹隔离预计算（等待盲审不空转）**：在等待独立盲审放行（`HOLD`）且 GPU 在线时，不让显卡干等空转，也绝不偷跑未过审代码或 Holdout 盲测集；而是在独立隔离目录按 `input_fingerprint`（联合哈希代码版本、提示词模板、模型权重与解码参数）优先预计算可复用的原始生成（`raw_generations.jsonl`）、共享缓存与增量分片，输入一改自动作废重算。
4. **按科研阶段按需加载，不撑爆上下文**：依托渐进式披露（Progressive Disclosure），只按当前所处科研阶段读取对应技能文档与参考手册，严禁在早期立题或跑实验时把后续写稿、返修长文档一股脑灌入上下文。

---

## v0.12.0 新增：右侧栏中文科研看板（MCP App）

`v0.12.0` 内置纯 Python 标准库驱动的 MCP App 科研驾驶舱看板（`dashboard/server.py` + `dashboard/assets/dashboard.html`），无需安装额外依赖即可实时透视科研项目进度与红线健康度。

- **两处快捷入口**：
  1. **右侧栏 `+` 菜单入口**：通过 MCP 工具的 `aux_pane` 扩展点，直接在 Antigravity 右侧辅助栏打开**「科研看板」**；
  2. **任意对话一问即开**：在对话中直接让助手“打开科研看板”或“刷新科研驾驶舱”，即可调用 `open_research_dashboard` 弹出面板并返回 3 行中文摘要。
- **五大功能分页与核心视图**：
  - **4 阶段 + 12 里程碑交付物门禁**：在「总览」与「阶段进度」页实时追踪**「1 立题查新」「2 跑卡实验」「3 写 .tex 稿」「4 模拟审稿」**四大阶段及对应的 12 项核心交付物/门禁状态（覆盖查新台账、精读卡审计、方案门禁、数据零泄露审计、显卡指纹预计算台账、统计功效与对比审计、双格式异常记录、`.tex` 同步与引用/DOI 体检、插图字号/SVG 与数字一致性校验、待人工补填清零、3 路模拟审稿与互盲返修包 `audit_rebuttal` 校验）。状态严格依据仓内真实产物与审计报告判定，未检测到文件一律标为「未开始」。
  - **显卡预计算热力矩阵**：支持在**「实验臂 × 分片预计算矩阵」**与**「红线检查热力格」**之间一键切换——前者只比对输入指纹、文件体积、行数与修改时间；后者集中展示数据隔离、统计功效、引用/DOI、图字号/SVG、数字一致性、精读卡与 Rebuttal 七大红线状态。
  - **工具健康时间线**：在**「红线体检健康时间线」**中按运行时间展示 5 个体检脚本的历史通过率与逐次运行摘要，方便定位最近一次拦截或回退原因。
  - **只读安全白名单**：看板采集器严格校验项目根路径（硬拦截 `/`、用户主目录、`.ssh`/`.aws`/`.config`/`.gnupg` 与系统目录），遍历采用 `followlinks=False`、深度 `<= 6`、单文件上限 `2 MiB`，自动跳过 `.env*`、私钥、凭证与 `colab_*.json`；看板内置的 `app_run_cpu_audit` 仅放行 5 个本地体检脚本的只读参数白名单，强制 `--json`、禁用 `--record-holdout` / `--write-macros` 及无离线 fixture 的联网 `--verify-doi`、限制抽样与 Bootstrap 上限 `<= 20000`、防 `-` 开头参数注入、并发 `<= 2` 且单次超时 `<= 30s`。
  - **Holdout 零泄露隔离**：看板采集器与本地体检运行器永远不读取 Holdout / blind_test / final_test / private_test 数据正文或标签，仅读取 `.research/holdout_access.jsonl` 账本元信息，并在发现探索期与确认期混用时立即标红 `HOLDOUT_CONTAMINATION`。
  - **用户侧零 Node 依赖**：前端页面已预先离线打包进 `dashboard/assets/dashboard.html`，仓库不存放 `node_modules/`；`mcp_config.json` 仅通过系统自带 `python3` 启动 `dashboard/server.py`，普通用户零 Node.js 环境即可开箱使用。

---

## 套装内容总览

### 1. 全局防口嗨与科研规则
- **全局防口嗨规则（`global-rules/epistemic-discipline.md`）**：安装到 `~/.gemini/config/rules/epistemic-discipline.md`，在所有会话常驻生效，约定 6 条硬纪律：
  1. **看清原貌再开口**：引用路径、符号、参数或报错前必先实读，未核实直说未知；
  2. **先跑实测再报完成**：末次修改后必须亲跑验证并如实汇报通过/失败/跳过数；
  3. **先通最小闭环，拒空头大话**：先踩实可运行接口与边界检查再扩展；
  4. **遇错前提直白指出，绝不凑数**：区分已证实事实、证据推断与未知项；
  5. **去自嗨、少套话、说人话**：禁用虚词吹嘘，评估必列前提、短板与风险；
  6. **三成关键数据在前、七成白话讲透在后**：完整句报数，重点讲透因果与边界。
- **科研专属规则（`rules/AGENTS.md`，`v0.12.1` 瘦身版 `~3.8 KB`）**：相比早期 `~10 KB` 版本精简约 60% 常驻上下文，随插件开关启停，保留文献查新六项准则、LLM 实验设计五项原则、实验实现八项铁律与 `reviews/` 只读隔离等全部核心防线；配套可选无门禁排布参考见 `skills/multi-session-research-ops/references/recommended_workspace_layout.md`。

### 2. 六个分阶段专职技能
1. **`research-novelty-and-framing-audit`（立题查新与精读审计）**
   - 强制执行「先查后断」门禁，提供 Notion 多库启动蓝图、三层立题拆解（`研究大方向 → 具体小问题 → 核心待验证命题`）、撞车文献六问边界核查、领域术语回代零数值初筛、三类缝合式伪创新反证、精读卡定位核验与降承诺三档（`可交付主线` / `审慎探索` / `边界确认`）校准。
   - 配套手册：`references/audit_templates.md`、`references/proposal_and_antislop.md`、`references/notion_workspace_blueprint.md`。
2. **`experiment-redline-audit`（实验红线、统计与图表审计）**
   - 围绕代码、数据、基线、指标、门禁五轴执行红线审计，提供开发前左移自检清单（Prompt 零泄露扫描、JSON 示例合法性、双极点/零假设校验、显存与 KV-Cache 核算、幂等 `--resume` 等）、对抗式反例单测模板（`examples/test_redlines_template.py`）与五维泛化性披露表。
   - 配套手册：`references/builder_preflight_checklist.md`、`references/figure_and_reporting_stats.md`。
3. **`colab-gpu-experiment-ops`（多账号 Colab GPU 运维与指纹预计算）**
   - 规范 MCP 与 `colab` CLI 多账号状态隔离（`--auth=adc --config`、`COLAB_CLI_ASSIGN_RETRIES=0`）、`G4/A100/H100` 选型分流（`G4` FP64 与 `A100` TTFT 硬件隔离）、`>=80%` 利用率调优、`*/25` 守护保活与 24 小时抢占前备份撤离，以及审查等待期三类可复用指纹预计算方案。
4. **`multi-session-research-ops`（三会话闭环科研编排）**
   - 在新科研项目启动时引导搭建「主控窗口 + 独立盲审会话 + GPU 执行会话」三方协作闭环，落实 `GO_PLAN` / `GO_SMOKE` / `GO_FULL` / `GO_CLOSEOUT` / `HOLD` / `STOP & FIX` 门禁流转、2 轮僵局破冰《分歧对照单》、四问实质签字与优先级调度（`P0 > P1 > P2`）。
   - **省 Token 三档分级流**：按改动风险自动分流——**快车道（免盲审）**处理纯 UI/文案/非核心单测；**轻审车道（省前审）**处理边界明确的小补丁与局部修 Bug；**全套双盲（必走全门禁）**覆盖核心算法、防泄露、主跑与统计口径改动；同时坚持“动笔前先核真源码参数”、锚点交接短模板（`references/handoff_templates.md`）与 ~150k Token 主动压缩换窗。
5. **`paper-writing-and-polishing`（正式 `.tex` 写稿与学术润色）**
   - 仅在实验收敛并进入正式论文撰写阶段启用，提供防弱结果粉饰规则（无预注册非劣边际不得宣称“相当”）、`[Evidence needed: ...]` / `[AUTHOR_INPUT_NEEDED: ...]` 双占位符机制、中译英六要素重排、Results 八类瘦身与交付矩阵检查。
   - 配套手册：`references/section_and_tone.md`、`references/submission_and_layout.md`。
6. **`mock-review-and-rebuttal`（投稿前模拟审稿与互盲返修）**
   - 仅用于投稿前模拟同行评议与正式返修（绝不替代实验期独立盲审）。组织 3 路隔离视角基于同一不可变材料包独立审稿并汇总定级，返修阶段为每位审稿人生成互盲 `.tex` 回复与防编造防火墙（严格区分 `VERIFIED_DONE` 与 `REPORTED_DONE_UNVERIFIED`），并联动 `templates/`（`cover-letter.tex`、`response-to-reviewers.tex`、`revised-manuscript-redline.tex`）。
   - 配套手册：`references/review_and_rebuttal_playbook.md`。

### 3. 五个零依赖 Python 标准库体检脚本
全部脚本仅依赖 Python 标准库，无第三方包安装门槛，均支持 `--json` 输出：
1. **`audit_paper_card.py`**（`skills/research-novelty-and-framing-audit/scripts/audit_paper_card.py`）：校验精读笔记与论文卡片的页码/结构定位（`page-grounded` / `structure-grounded` / `source-limited`）与图表公式覆盖率。
2. **`audit_dataset.py`**（`skills/experiment-redline-audit/scripts/audit_dataset.py`）：检查 JSONL 重复 ID、跨切分泄露、平行对齐与标签分布，并通过 `.research/holdout_access.jsonl` 账本封存并校验 Holdout 零污染（`--record-holdout` / `--check-holdout`）。
3. **`audit_stats.py`**（`skills/experiment-redline-audit/scripts/audit_stats.py`）：提供 McNemar 精确配对检验（`mcnemar`）、Connor 1987 统计功效与样本量估算（`power`）、Rademacher 符号翻转 + Clopper-Pearson 上界零假设检验（`null-check`），以及按 `item_id` 分层的聚类 Bootstrap（`cluster-bootstrap`，支持 Phipson–Smyth p 值、非劣边际与缺臂拦截 `INCOMPLETE_MISSING_ARMS`）。
4. **`audit_paper.py`**（`skills/experiment-redline-audit/scripts/audit_paper.py`）：涵盖 `tex-sync`、`bib-check`、`svg-check`、`claim-hygiene`，并集成 `_paper_ext/` 五项扩展：`bib-check --verify-doi`（`bib_doi.py`）、`svg-layout-check`、`pdf-text-check`、`fig-lint`（`figure_audit.py`）与 `consistency-sweep`（`consistency.py`）。
5. **`audit_rebuttal.py`**（`skills/mock-review-and-rebuttal/scripts/audit_rebuttal.py`）：校验返修文稿中 `\RevisedExcerpt` / `\revtext` 与正稿的逐字一致性、逐条意见/回复数量匹配，以及修订标红版（`--redline`）与干净正稿的等价性。

### 4. 本地自测套件
在仓库根目录运行（不写入字节码，隔离外部 `PYTHONPATH`）：
```bash
env -u PYTHONPATH PYTHONDONTWRITEBYTECODE=1 pytest -v
```
覆盖 `tests/` 下全部 12 个测试模块（包含 `test_dashboard_mcp.py`、`test_llm_research_redlines.py`、`test_novelty_nature_ext.py` 等）。

---

## 上下文防膨胀与整包开关

1. **Progressive Disclosure（按阶段按需加载）**：Antigravity 启动时仅加载各技能的简短描述；`SKILL.md` 正文与 `references/` 均按四阶段按需读取：
   - **立题查新阶段**：仅读 `research-novelty-and-framing-audit`；
   - **实验、跑卡与多会话评审阶段**：按需读 `experiment-redline-audit`、`colab-gpu-experiment-ops`、`multi-session-research-ops`；
   - **正式 `.tex` 写稿阶段**：实验收敛后再启用 `paper-writing-and-polishing`；
   - **模拟审稿与返修阶段**：成稿审校或收到审稿意见后启用 `mock-review-and-rebuttal`。
2. **长会话换窗与压缩**：单会话接近约 150k Token 时，优先执行 `/compact` 压缩上下文，或通过 `@skill:conversations` 另起新窗口并写入 `scratch/` 交接单继续推进。
3. **非科研项目整包关闭**：`llm-research` 作为全局插件安装于 `~/.gemini/config/plugins/llm-research`；在纯工程项目中若希望彻底关闭其规则与技能注入，请直接运行：
   ```bash
   agy plugin disable llm-research   # 停用插件
   agy plugin enable llm-research    # 恢复启用
   ```
   > 说明：项目级 `.agents/skills.json` 中的 `"exclude"` 仅用于过滤项目本地 `entries`，**不会**屏蔽已启用的全局插件。

---

## 新机器一键安装与升级刷新

```bash
git clone https://github.com/Robin9989Law/llm-research.git
cd llm-research
bash ./scripts/install.sh
```

`scripts/install.sh` 会自动完成三件事：
1. 将插件文件同步至 `~/.gemini/config/plugins/llm-research`；
2. 将 `global-rules/epistemic-discipline.md` 安装到 `~/.gemini/config/rules/epistemic-discipline.md`（若目标文件存在差异，会先备份到 `~/.gemini/config/rules-backups/`）；
3. 调用 `agy plugin validate "${PLUGIN_DST}" --strict` 执行严格校验。此外，插件根目录的 `hooks.json`（通过 `scripts/ensure_global_rules.py`）会在会话启动时自动检测并补齐缺失的全局规则。

> **升级热刷新提示**：如果在已打开的 Antigravity 会话中升级了本插件且看板服务端正在运行，请在 Antigravity 的 **MCP Servers** 设置页点击刷新，重启 `llm-research_dashboard` 使新版本生效。

---

## 开源协议与第三方署名

`llm-research`（`LLM-research-plugin`）在立题审视、精读卡校验、图表/PDF/BibTeX/数字一致性体检、返修模板与实验日志规范等方面，参考并适配了以下开源项目与前端运行库，并严格保留对应协议与署名：

- **`innovation-proposition-hunting`**：为立题反证查新、冲突文献审视与可证伪命题收敛流程提供早期方法论来源。
- **[Yuan1z0825/nature-skills](https://github.com/Yuan1z0825/nature-skills)**（commit `3f036d8`）：
  - **Apache License 2.0**（全文见 `THIRD_PARTY_LICENSES/nature-skills-Apache-2.0.txt`）：适配用于 `skills/research-novelty-and-framing-audit/scripts/audit_paper_card.py`、`skills/experiment-redline-audit/scripts/_paper_ext/`（`bib_doi.py`、`consistency.py`、`figure_audit.py`）、`skills/mock-review-and-rebuttal/scripts/audit_rebuttal.py` 与 `skills/mock-review-and-rebuttal/templates/`（`cover-letter.tex`、`response-to-reviewers.tex`、`revised-manuscript-redline.tex`），并参考了 Apache-2.0 协议的 `academic-figure-skill` 图表质检流程。
  - **MIT License**（声明见 `THIRD_PARTY_LICENSES/nature-skills-MIT-notices.txt`）：适配了 `skills/nature-proposal-writer`（`license: MIT`）至 `skills/research-novelty-and-framing-audit/references/proposal_and_antislop.md`，以及 `skills/nature-experiment-log`（`license: MIT`，`author: Jiahao8595`）至 `skills/research-novelty-and-framing-audit/references/notion_workspace_blueprint.md`、`skills/colab-gpu-experiment-ops/SKILL.md` 与 `skills/multi-session-research-ops/references/handoff_templates.md`。
- **MCP App 看板前端预打包依赖**（完整声明见 `THIRD_PARTY_LICENSES/mcp-app-frontend-notices.txt`）：
  - `@modelcontextprotocol/ext-apps`、`@modelcontextprotocol/client`、`@modelcontextprotocol/core`（Apache License 2.0 / MIT 过渡协议）
  - `zod`（MIT License）
  - `@standard-schema/spec`（MIT License）
  - `content-type`（MIT License）
  - `@cfworker/json-schema`（MIT License）

---

## 日常维护与扩展

- **更新科研规则**：直接编辑 `rules/AGENTS.md`（总大小保持 `<= 10240` 字节）。
- **新增专职技能**：在 `skills/<skill-name>/SKILL.md` 下新增技能目录。
- **修改钩子或 MCP 配置**：编辑根目录 `hooks.json` 或 `mcp_config.json`。
- **发布版本**：同步更新 `plugin.json` 与 `dashboard/__init__.py` 中的版本号，并通过 `agy plugin validate --strict` 与全量 `pytest`。
