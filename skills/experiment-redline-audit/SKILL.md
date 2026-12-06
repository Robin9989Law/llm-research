---
name: experiment-redline-audit
description: >-
  在烧卡跑实验或写论文前，对 ML/LLM 代码、统计口径、数据集（含 Holdout 隔离）、理论反例证人及 LaTeX/BibTeX/SVG/PDF 一致性做对抗式红线审查，严防泄露、伪基线与过拟合。
---

# 实验红线、统计与图表审计

以独立审稿人眼光审查实验，忌把“跑通/单测全过”当结论成立。工作语言、零先验盲审、省 Token 与“模糊参数不猜填”见 `rules/AGENTS.md`；细则见 [builder_preflight_checklist.md](./references/builder_preflight_checklist.md)、[redlines_and_cli_guide.md](./references/redlines_and_cli_guide.md)、[figure_and_reporting_stats.md](./references/figure_and_reporting_stats.md) 与 [test_redlines_template.py](./examples/test_redlines_template.py)。

## 场景 1：改版 / 立项前瞻性体检（0 算力自检与盲区四问）

- [ ] **跑完 8 项 0 算力预检**：送审前先自检零泄露、Schema、双求解器/零假设压测、`<think>` 嵌套、显存/KV、续跑/缺臂、正负冒烟、二值早停与保留集账本（不能替代独立盲审 -> `./references/builder_preflight_checklist.md`）。

### 新方案前瞻性盲区四问自检与即时诊断灯

- [ ] **1. 粒度匹配**：书面核验表征或对齐损失是否过粗，把实体/数值或关键词“糊成均值”（-> `builder_preflight_checklist.md` §9.1）。
- [ ] **2. 读写协议匹配**：书面核验接收端权重冻结时，是否出现新形态软前缀“只写不读”拒读死锁。
- [ ] **3. 无路标外推断层**：书面核验带路标/模板合成任务过关后，能否无降级迁移至无路标变长噪声真任务。
- [ ] **4. 主副梯度与性价比**：书面核验辅助损失是否碾压弱任务主梯度，且精度/延迟能否打平同预算文本基线。
- [ ] **即时诊断灯强制随附**：每个改版方案上卡前须落盘 4 项轻量 **即时诊断灯**——**分项梯度范数比**、**表征塌缩余弦相似度（`cos`）**、**接收端前缀注意力占比**、**同预算基线对比差（含 `doc_headroom`）**，**首格落地即判病因**。

## 场景 2：写码与上卡前工程预检（零泄露、基线与账本）

- [ ] **新派全新零先验独立盲审**：大改或触发门禁时按 `rules/AGENTS.md` 新派 `1` 个全新零先验只读 `invoke_subagent`（`research`）直查数据流、提示词、校验器与制表代码（禁复用旧子智能体或主窗直审）。
- [ ] **按真实实现逐行核对名字**：绝不轻信函数、基线或指标名称，须核对构造输入、分支路由、打分与制表代码（写明 `file:line` 证据 -> `./references/redlines_and_cli_guide.md` §4）。
- [ ] **信息隔离与零泄露**：推理/校验/重试/路由绝不读取标准答案/参考规范/`oracle`；校准切分与评估集互斥；扫描最终渲染提示词无答案泄露并 `json.loads` 校验内嵌示例；烧卡前断言 `set(baseline_eval_ids) == set(frozen_main_eval_ids)` 与 `unique_src`/SHA-256 一致，不符抛错中止（禁静默 `None`）。
- [ ] **校验器与双求解器核对**：用篡改输出测盲区；`<think>...</think>` 按嵌套深度（`depth >= 1`）剥离并拦截未闭合截断（含全角/加粗），两阶段 `gen→score` 先剥已输出答案行；合成基准用第二精确求解器交叉核对，`audit_dataset.py` 查重/跨切分泄露/对齐；上卡前跑 `python3 scripts/code_sha_gate.py verify --repo .` 与 `python3 scripts/code_sha_gate.py ast-scan --path <dir>`；GPU 评测落盘逐题 `*.jsonl`（非空且等于 `n_eval`）；禁宽泛吞错或静默降级。
- [ ] **基线公平与截断披露**：核对各基线最终提示词与上下文；白盒探针比同次前向免费基线（logits/熵/margin）并查维度兼容；代数核查安慰剂减法；SOTA 锁官方 SHA 并列汇报；多阶段/重试基线披露 `any_stage_truncation_rate`、分阶段截断率与总 Token 倍率（紧上限截断率 `> 10%` 禁归因方法失效 -> `./references/redlines_and_cli_guide.md` §4）。
- [ ] **保留集账本与探索期防火墙**：禁偷看测试集调参；事后修补须“修前 vs 修后”并列标探索性并在新切分重验；读写盲测须 `audit_dataset.py --record-holdout` 记入 `.research/holdout_access.jsonl`，`confirm`/`final_eval` 前先 `--check-holdout`（防 `HOLDOUT_CONTAMINATION`）；探索期数字禁入冻结主表（`audit_paper.py claim-hygiene` 排查）。
- [ ] **显存/KV 与内置全链路探针**：核对 `<= 0.88 * VRAM`、OOM 减半、原子 `--resume`，Colab 按 `@skill:colab-gpu-experiment-ops` 核实真实吞吐；审核确认内置“**一次带回全部失败定位信息**”探针（**零二轮补探原则**）并落盘 `summary*.json`（**缺关键埋点不得放行上卡**），且**测病灶必须自研自验**（4 项同级反例核查 -> `./references/builder_preflight_checklist.md` §9.2）。

## 场景 3：编写对抗单测与统计脚本（`RED->GREEN`）

- [ ] **先红后绿反例测试**：用原生 `pytest`/`unittest` 编写对抗测试（如 `test_adversarial_redlines.py`，改自 `./examples/test_redlines_template.py`），涵盖偷看埋点、语义破坏、基线控制、缺依赖报错、红旗扫描、极阳/零假设模拟、ID 全等与逐题 `.jsonl`、汇总往返、零泄露、`--resume` 幂等、**理论四证人（`check_theory_four_witnesses`）** 与 **真实调用守卫（`check_tests_reference_symbols`、`ImplementationCallGuard`）**；须先在故障代码跑出 `FAIL` 红灯再验绿灯（10 条细则 -> `./references/redlines_and_cli_guide.md` §1）。
- [ ] **功效检验与聚类 Bootstrap**：上卡前跑 `./scripts/audit_stats.py`（`mcnemar`/`power`/`null-check` 与按 `item_id` `cluster-bootstrap`）及 `python3 scripts/code_sha_gate.py verify --repo .`（+ `ast-scan`），严分 `beat >` 与 `non_inferior >=` + TOST、缺臂报 `INCOMPLETE_MISSING_ARMS`、比前断言键集全等并汇总往返校验。
- [ ] **冒烟正负对照与二值无望早停**：拆互斥正向（`effect >= min`）与负向（`|effect| <= max < min`）对照；仅确定性二值通过率 `(s + (N - n)) / N < q` 可早停，禁偷看 p 值停跑。

## 场景 4：跑出结果后判定成败与防偏斜复盘

- [ ] **标红现象与统计图表规范核查**：排查低基线、合成/公开背离、高截断、伪重复、多重比较及无 TOST 乱写打平（-> `./references/figure_and_reporting_stats.md`）。
- [ ] **阴性结果反事实分诊与反包装门禁**：遇塌缩/掉点/`0%` 命中，未过**层位、容量、对齐目标、优化配方**四维对照与 `>= 5–6` 个互异方向性探索全败前，禁贴“本质不可行/信息论死结”或推冻结/换题；`< 5` 禁收工，须按 **`已观测事实 / 待排工程假阴性 / 缺失对照`** 三栏报 `[实现/超参/规模]` 与**下一互异方向方案**。坚持**串行单最优选**＋**后验动态重规划**（每次只跑 `1` 个方向，禁**并发盲铺**或**照旧清单连跑**；**同维调参/换种子仅计 `1` 个方向**），且**每方向完结（无论成败）**必**兵分两路**（深挖科学问题 vs 新试错方向 -> `./references/redlines_and_cli_guide.md` §5 与 `rules/AGENTS.md`）。
- [ ] **结构化放行 / 拦截交付物**：经全新零先验只读 `invoke_subagent` 核查后按 `./references/redlines_and_cli_guide.md` §2 交付：① **结论**（`GO` / `CONDITIONAL (reframe claims)` / `STOP & FIX`；冻结/换题附四维分诊、**`已实测互异方向探索计数 >= 5–6`**、三栏与**双路规划栏（深挖科学问题 vs 新试错方向）**；`< 5` 禁收工）；② **P0/P1 清单**（`file:line`）；③ **实测命令与输出**；④ **0 算力修复顺序**；⑤ **`五维泛化性披露表`**（`model_family`、`architecture`、`scale`、`task`、`deployment`，未测标 `未知 (unknown)`；**正负结论双向适用**，阴性标 `[实现/超参/规模]`）；⑥ **Notion 同步**（如已配置）。

## 场景 5：投稿前图/文一致性与工具核验

- [ ] **跑通 `./scripts/audit_paper.py --json` 全部门禁**：依次核验 `tex-sync`、`bib-check`（含 `--verify-doi`）、`svg-check`、`svg-layout-check`、`pdf-text-check`、`fig-lint`、`consistency-sweep`、`claim-hygiene` 与稿件 **`五维泛化性披露表`**（参数明细见 `./references/redlines_and_cli_guide.md` §3，绘图规范见 `./references/figure_and_reporting_stats.md`）。
- [ ] **盲审问责与无 `PYTHONPATH` 全测**：完成人工盲审包 `--check-status`/`--score` 问责，并确认纯 `pytest`（无 `PYTHONPATH`）全仓 CPU 通过。
