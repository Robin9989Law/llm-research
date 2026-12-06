---
name: experiment-redline-audit
description: >-
  在烧卡跑实验或写论文前，对 ML/LLM 代码、统计口径、数据集（含 Holdout 隔离）、理论反例证人及 LaTeX/BibTeX/SVG/PDF 一致性做对抗式红线审查，严防泄露、伪基线与过拟合。
---

# 实验红线、统计与图表审计

以独立审稿人眼光审查实验，忌把“跑通/单测全过”当结论成立。工作语言、零先验盲审、省 Token 与参数不猜填见 `rules/AGENTS.md`。

> 0 算力自检与探针自研见 [references/builder_preflight_checklist.md](./references/builder_preflight_checklist.md)；第 2–5 步细则（§4）、五维披露表（§2）、CLI 参数（§3）与四维反事实分诊及方向计数表（§5）见 [references/redlines_and_cli_guide.md](./references/redlines_and_cli_guide.md)；统计图表规范见 [references/figure_and_reporting_stats.md](./references/figure_and_reporting_stats.md)；测试模板见 [examples/test_redlines_template.py](./examples/test_redlines_template.py)。

## 第 0 步：开发前移自检与新方案盲区四问

送交独立审查前须先跑完 `./references/builder_preflight_checklist.md` 全套 8 项 0 算力自检（零泄露、Schema、双求解器/零假设压测、`<think>` 嵌套、显存/KV、续跑/缺臂、正负冒烟、二值早停与保留集账本；不能替代第 1 步独立盲审）。

### 新方案前瞻性盲区四问自检与即时诊断灯（改版/上卡前必做）

写代码/上卡前必须先书面立界以下 **4 类新隐患**（细则见 `builder_preflight_checklist.md` §9.1）：
1. **粒度匹配**：表征或对齐损失是否过粗，把实体/数值或关键词“糊成均值”？
2. **读写协议匹配**：接收端权重冻结时，是否出现新形态软前缀“只写不读”拒读死锁？
3. **无路标外推断层**：带路标/模板合成任务过关后，能否无降级迁移至无路标变长噪声真任务？
4. **主副梯度与性价比**：辅助损失是否碾压弱任务主梯度，且精度/延迟能否打平同预算文本基线？

**即时诊断灯强制随附**：每个改版方案上卡前须落盘 4 项轻量 **即时诊断灯**——**分项梯度范数比**、**表征塌缩余弦相似度（`cos`）**、**接收端前缀注意力占比**、**同预算基线对比差（含 `doc_headroom`）**，**首格落地即判病因**。

## 第 1 步：打破自查盲区

1. **全新零先验独立盲审**：触发盲审或大改后，按 `rules/AGENTS.md` 新派 `1` 个全新零先验只读 `invoke_subagent`（`research`）直查原始数据流、提示词、校验器与指标汇总（严禁复用旧子智能体或主窗直审）。
2. **按真实实现核对名字**：绝不看函数、基线或指标名字就轻信，须逐行核对构造输入、分支路由、打分和制表代码。

## 第 2 步：五条必查对抗红线（写明 `file:line` 证据；执行契约细则见 `./references/redlines_and_cli_guide.md` §4）

1. **信息隔离与零泄露**：
   - 在线推理、校验、重试与路由绝不读取标准答案/参考规范/`oracle`；校准切分与评估集严格互斥。
   - 扫描全部最终渲染提示词确认无答案原样泄露，用 `json.loads`/Schema 校验内嵌示例（占位符仅留骨架）。
   - **评估集 ID 全等**：烧卡前断言 `set(baseline_eval_ids) == set(frozen_main_eval_ids)` 与 `unique_src`/SHA-256 一致，不符抛错中止（禁静默返回 `None`），废退役加载器。
2. **校验器与评分器可靠性**：
   - 拿篡改输出测校验盲区；`<think>...</think>` 按嵌套深度（`depth >= 1`）剥离并拦截未闭合截断（含全角/加粗），两阶段 `gen→score` 先剥已输出答案行。
   - 合成基准用第二精确求解器交叉核对，`audit_dataset.py` 查重/跨切分泄露/对齐；GPU 评测落盘逐题 `*.jsonl`（非空且等于 `n_eval`）；禁宽泛吞错或静默降级。
3. **基线公平性与忠实度**：
   - 核对各基线**最终提示词**上下文与约束；白盒探针须比同次前向免费基线（logits/熵/margin）并查维度兼容；代数核查安慰剂减法；SOTA 锁官方 SHA（并列汇报）。
   - 多阶段/重试基线须披露 `any_stage_truncation_rate`、分阶段截断率与总 Token 倍率；紧上限下截断率 `> 10%` 禁归因于方法失效。
4. **切分纪律、保留集账本与事后分析隔离**：
   - 禁偷看测试集调参冒充主结果；事后修补须“修前 vs 修后”并列标探索性并在新切分重验。
   - **保留集账本**：读写须跑 `audit_dataset.py --record-holdout` 记入 `.research/holdout_access.jsonl`，`confirm`/`final_eval` 前先 `--check-holdout`（防 `HOLDOUT_CONTAMINATION`）。
   - **探索期防火墙**：探索期数字禁入冻结主表/正文结论（除非显式标探索性，可用 `audit_paper.py claim-hygiene` 排查）。
5. **结果合理性与统计严谨性**：
   - **功效与聚类 Bootstrap**：上卡前用 `./scripts/audit_stats.py` 跑 `mcnemar`/`power`/`null-check` 与按 `item_id` `cluster-bootstrap`（严分 `beat >` 与 `non_inferior >=` + TOST；缺臂报 `INCOMPLETE_MISSING_ARMS`），比前断言键集全等并汇总往返校验。
   - **冒烟正负对照与二值无望早停**：拆互斥正向（`effect >= min`）与负向（`|effect| <= max < min`）对照；仅确定性二值通过率 `(s + (N - n)) / N < q` 可早停，**禁偷看 p 值停跑**。
   - **显存/KV 与 Colab 衔接**：核对 `<= 0.88 * VRAM`、OOM 减半、原子 `--resume`，Colab 执行按 `@skill:colab-gpu-experiment-ops`，按真服务栈核实吞吐。
   - **“一次带回全部失败定位信息”内置探针（零二轮补探原则）**：审核须查单次运行内置探针并落盘 `summary*.json`（**缺关键埋点不得放行上卡**），且 **测病灶必须自研自验**（4 项同级反例核查见 `./references/builder_preflight_checklist.md` §9.2）。
   - **标红现象与图表规范**：低基线、合成/公开背离、高截断、伪重复、多重比较、无 TOST 乱写打平；汇报陷阱与发表级图表见 `./references/figure_and_reporting_stats.md`。
   - **阴性结果反事实分诊与反包装门禁**：遇塌缩/掉点/`0%` 命中，未过**层位、容量、对齐目标、优化配方**四维对照与 `>= 5–6` 个互异方向性探索全败前，禁贴“本质不可行/信息论死结”或推冻结/换题；`< 5` 禁收工，须按 **`已观测事实 / 待排工程假阴性 / 缺失对照`** 三栏报 `[实现/超参/规模]` 与下一互异方向方案。须**串行单最优选**＋**后验动态重规划**（每次 `1` 个方向，禁并发盲铺或照旧清单连跑；同维调参/换种子仅计 `1` 个方向），**每方向完结（无论成败）**必**兵分两路**（深挖科学问题 vs 新试错方向），完整表见 `./references/redlines_and_cli_guide.md` §5 与 `rules/AGENTS.md`。

## 第 3 步：轻量“先红后绿（RED->GREEN）”反例测试

直接用原生 `pytest`/`unittest` 编写对抗测试（如 `test_adversarial_redlines.py`，改自 `./examples/test_redlines_template.py`），涵盖偷看埋点、语义破坏、基线控制、缺依赖报错、红旗扫描、极阳/零假设模拟、ID 全等与逐题 `.jsonl`、汇总往返、零泄露与 `--resume` 幂等，及 **理论四证人（`check_theory_four_witnesses`）** 与 **真实调用守卫（`check_tests_reference_symbols`、`ImplementationCallGuard`）**。**先红后绿**：新测试须先在故障代码跑出 `FAIL` 红灯再验绿灯。10 条细则见 `./references/redlines_and_cli_guide.md` §1。

## 第 4 步：结构化放行 / 拦截交付物

按 `./references/redlines_and_cli_guide.md` §2 简明交付（签发前按 `rules/AGENTS.md` 经全新零先验只读 `invoke_subagent` 核查）：
1. **结论**：`GO`、`CONDITIONAL (reframe claims)` 或 `STOP & FIX`（冻结/换题前必附四维分诊、**`已实测互异方向探索计数 >= 5–6`** 核验、三栏＋**双路规划栏（深挖科学问题 vs 新试错方向）**；`< 5` 禁收工）；2. **P0/P1 清单**（`file:line` 与主张影响）；3. **实测命令与输出**；4. **0 算力修复顺序**；5. **`五维泛化性披露表`**（`model_family`、`architecture`、`scale`、`task`、`deployment`，未测标 `未知 (unknown)`；**正负结论双向适用**，阴性须标 `[实现/超参/规模]`）；6. **Notion 同步**（如已配置）。

## 第 5 步：成稿与产出收口门禁

收稿放行前须跑通 `./scripts/audit_paper.py --json` 全部门禁（各子命令与全量 CLI 参数明细见 `./references/redlines_and_cli_guide.md` §3）：
- `tex-sync`（由核验 JSON 生成宏，拦截撤回数字与 `TODO`/`pending`/`TBD`）；
- `bib-check`（离线括号/缺重引检查及 `--verify-doi` CrossRef 校验）；
- `svg-check`、`svg-layout-check`、`pdf-text-check`、`fig-lint`（对照 `./references/figure_and_reporting_stats.md` 查数值容差、字号与排版）；
- `consistency-sweep`、`claim-hygiene`（探索期防火墙、探索标签与模糊词）及核对稿件含 **`五维泛化性披露表`**；
- 人工盲审包 `--check-status`/`--score` 问责 + 纯 `pytest`（无 `PYTHONPATH`）全仓 CPU 通过。
