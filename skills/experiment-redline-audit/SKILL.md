---
name: experiment-redline-audit
description: >-
  在烧卡跑实验或写论文前，对 ML/LLM 代码、统计口径、数据集（含 Holdout 隔离）、理论反例证人及 LaTeX/BibTeX/SVG/PDF 一致性做对抗式红线审查，严防泄露、伪基线与过拟合。
---

# 实验红线、统计与图表审计

用挑刺的独立审稿人眼光审查实验，绝不能把“代码能跑通”或“正常单元测试全过”当成科学结论成立。通用工作语言、独立零先验 `invoke_subagent` 盲审、省 Token 与“模糊参数不猜填”遵循 `rules/AGENTS.md`。

> 8 项 0 算力自检与探针自研细节见 [references/builder_preflight_checklist.md](./references/builder_preflight_checklist.md)；第 2 步数据/基线/同口径执行细则（§4）、第 3–5 步 `RED->GREEN` 细则、五维泛化披露完整表格、全量 CLI 参数与阴性结果四维反事实分诊检查表（§5）见 [references/redlines_and_cli_guide.md](./references/redlines_and_cli_guide.md)；统计与图表规范见 [references/figure_and_reporting_stats.md](./references/figure_and_reporting_stats.md)；测试模板见 [examples/test_redlines_template.py](./examples/test_redlines_template.py)。

## 第 0 步：开发前移自检与新方案盲区四问

将分支送交独立审查前，作者须先跑完 `./references/builder_preflight_checklist.md` 全套 8 项 0 算力自检（零泄露扫描、JSON/Schema、双求解器与零假设压测、`<think>` 嵌套解析、显存/KV 预算、原子续跑、缺臂拦截、正负冒烟对照、确定性二值早停及只追加保留集账本；不能替代第 1 步独立盲审）。

### 新方案前瞻性盲区四问自检与即时诊断灯（改版/上卡前必做）

每次改版堵住旧漏洞后，写代码/上卡前必须先书面立界以下 **4 类新隐患**（细节见 `builder_preflight_checklist.md` §9.1）：
1. **粒度匹配**：表征或对齐损失是否过粗，把局部事实、数值/实体或稀疏关键词元“糊成均值”？
2. **读写协议匹配**：若接收端权重冻结，它是否从未见过新形态软前缀/注入特征，出现“只写不读”拒读死锁？
3. **无路标外推断层**：带显式路标/固定模板的合成任务过关后，能否无降级迁移至无路标、变长且噪声混杂的真实任务？
4. **主副梯度与性价比**：新增正则/辅助损失是否碾压弱任务主梯度造成高熵噪点，且推理精度/延迟能否打平同预算文本摘要基线？

**即时诊断灯强制随附**：每个改版方案合入与上卡前必须自带并落盘 4 项轻量 **即时诊断灯**——**分项梯度范数比**、**表征塌缩余弦相似度（`cos`）**、**接收端前缀注意力占比**、**同预算基线对比差（含 `doc_headroom`）**，做到**首格落地即判病因**。

## 第 1 步：打破自查盲区

1. **全新零先验独立盲审**：触发盲审或大改后，按 `rules/AGENTS.md` 新派 `1` 个全新零先验只读 `invoke_subagent`（`research`）直查原始数据流、提示词、校验器与指标汇总（严禁复用旧子智能体或主窗直审）。
2. **按真实实现核对名字**：绝不看函数、基线或指标名字就轻信，须逐行核对构造输入、分支路由、打分和制表代码。

## 第 2 步：五条必查对抗红线（写明 `file:line` 证据；执行契约细则见 `./references/redlines_and_cli_guide.md` §4）

1. **信息隔离与零泄露**：
   - 在线推理、校验、重试与路由绝不读取标准答案/参考规范/`oracle`；校准切分与评估集严格互斥。
   - 扫描全部最终渲染提示词确认无答案原样泄露，用 `json.loads`/Schema 校验内嵌示例（占位符仅留骨架）。
   - **评估集 ID 全等门禁**：烧卡前断言 `set(baseline_eval_ids) == set(frozen_main_eval_ids)` 与 `unique_src`/SHA-256 一致；不符即抛异常中止（禁返回 `None`），废除退役加载器。
2. **校验器与评分器可靠性**：
   - 拿“故意改坏的有效输出”测校验器盲区；`<think>...</think>` 按嵌套深度（`depth >= 1`）剥离并拦截未闭合截断，覆盖全角标点与加粗，两阶段 `gen→score` 先剥已输出答案行。
   - 合成基准须用独立第二精确求解器交叉核对，并跑 `python3 ./scripts/audit_dataset.py` 查重复、跨切分泄露与平行对齐；每份 GPU 评测原子落盘逐题 `*.jsonl`（非空且行数等于 `n_eval`）；严禁 `except Exception` 吞 Bug 或缺依赖静默降级。
3. **基线公平性与忠实度**：
   - 抓取各基线与消融**最终完整提示词**核对上下文与约束；白盒表征探针须对比同次前向免费配对基线（logits/熵/margin）并查维度兼容；代数核查安慰剂减法防虚高；SOTA 基线须锁官方仓库 commit SHA（旧代理与忠实复现并列汇报）。
   - 多阶段/重试基线须披露 `any_stage_truncation_rate`、分阶段截断率与总 Token 倍率；紧上限下截断率 `> 10%` 禁归因于方法失效。
4. **切分纪律、保留集账本与事后分析隔离**：
   - 禁偷看测试集调参冒充主结果；事后修补须“修前 vs 修后”并列标探索性并在新切分重验。
   - **只追加不篡改的保留集访问账本**：读写切分须跑 `audit_dataset.py --record-holdout` 记入 `.research/holdout_access.jsonl`，跑 `confirm`/`final_eval` 前先跑 `--check-holdout`（曾以 `explore`/`smoke`/`tune` 碰过即报 `HOLDOUT_CONTAMINATION` 退出码 `1` 拦截）。
   - **探索期防火墙**：探索期数字禁入冻结主表/正文结论（除非显式标探索性，可用 `audit_paper.py claim-hygiene` 排查）。
5. **结果合理性与统计严谨性**：
   - **算前指标、功效与聚类 Bootstrap**：上卡前用 `./scripts/audit_stats.py` 跑 `mcnemar`、`power`、`null-check`（零假设假阳性受控）与按 `item_id` 抽样的 `cluster-bootstrap`（严分 `beat >` 与 `non_inferior >=` + TOST；缺臂报 `INCOMPLETE_MISSING_ARMS` 退出码 `2`）；对比前先断言任务键集合全等并做汇总往返校验。
   - **冒烟正负对照与二值无望早停**：拆互斥正向对照（`effect >= min`）与负向对照（`|effect| <= max < min`）；仅允许确定性二值通过率满足 `(s + (N - n)) / N < q` 时提前止损，**严禁偷看 p 值提前停跑**。
   - **显存/KV 预算与 Colab 衔接**：核对 `<= 0.88 * VRAM`、OOM 减半、原子 `--resume`，多账号 Colab 执行按 `@skill:colab-gpu-experiment-ops`；按实际服务栈核实全网格吞吐。
   - **“一次带回全部失败定位信息”内置探针（零二轮补探原则）**：审核实验脚本须核查单次运行内置轻量探针并落盘 `summary*.json`（分段保真、坍塌/熵、分项损失、接收端敏感度；**缺关键埋点不得放行上卡**），且 **测病灶必须自研自验**（位置对齐、底座同源、防捷径穿透、逐例交叉证伪 4 项同级反例核查详见 `./references/builder_preflight_checklist.md` §9.2）。
   - **标红可疑现象与图表规范**：低基线、合成/公开背离、高截断、伪重复、未校正多重比较、无 TOST 乱写打平；汇报陷阱（`A sig vs B ns`、CI/PI、误差棒重叠、`AUTHOR_INPUT_NEEDED`）与发表级图表标准见 `./references/figure_and_reporting_stats.md`。
   - **阴性结果反事实分诊与反包装门禁**：遇 `0%` 命中、塌缩或掉点时，未补齐**层位、容量、对齐目标、优化配方**四类反事实对照且实测至少 **`5–6` 个互异方向性探索**（跨层位/容量/对齐目标/优化配方/架构变体/跨社区替代路线中 `>= 5` 个独立方向，各自排净工程假阴性）全部失败前，禁贴“本质不可行/天然排斥/信息论死结”标签或宣称方法论失败；`< 5` 个方向严禁收工，强制按 **`已观测事实 / 待排工程假阴性 / 缺失对照`** 三栏汇报、限定 `[实现/超参/规模]` 作用域并给出下一互异方向方案。探索须**串行单最优选与后验动态重规划**（每次只立并执行当前后验胜算最高的 `1` 个方向，完结复盘后再依真实数据重规划后续备选，禁止并发盲铺或僵化照旧清单连跑），**每方向完结（无论成败）后验复盘必兵分两路**：一路盘点至今全部真实数据与结论、深挖凝练最深刻有创新价值的科学问题深入探索，另一路基于最新后验开辟新互异试错方向（落卡仍坚持每次只跑最有把握的 `1` 条）；且**严禁拆行凑数**（同一维度内仅微调多组学习率或更换多个随机种子仅计 `1` 个方向，严禁拆行凑成 `>= 5` 个独立方向；检查表、方向计数表与模板见 `./references/redlines_and_cli_guide.md` §5）。

## 第 3 步：轻量“先红后绿（RED->GREEN）”反例测试

直接用原生 `pytest`/`unittest` 编写对抗测试（如 `test_adversarial_redlines.py`，改写自 `./examples/test_redlines_template.py`），涵盖读取埋点防偷看、语义破坏、基线可控因素、缺失依赖报错、汇总红旗扫描、极阳/零假设双模拟、ID 全等与逐题 `.jsonl`、汇总往返、提示词零泄露与 `--resume` 幂等，以及 **理论四证人（`check_theory_four_witnesses`）** 与 **真实调用守卫（`check_tests_reference_symbols`、`ImplementationCallGuard`）**。**先红后绿原则**：新补反例测试必须先在故障代码上跑出 `FAIL` 红灯，再认可修好后的绿灯。10 条细则与写法见 `./references/redlines_and_cli_guide.md` §1。

## 第 4 步：结构化放行 / 拦截交付物

按 `./references/redlines_and_cli_guide.md` §2 简明交付（签发前须按 `rules/AGENTS.md` 经全新零先验只读 `invoke_subagent` 独立核查）：
1. **结论**：`GO`、`CONDITIONAL (reframe claims)` 或 `STOP & FIX`（遇受挫/阴性结果建议冻结或换题前，必附四维反事实分诊、**`已实测互异方向探索计数 >= 5–6`** 核验与 **`已观测事实 / 待排工程假阴性 / 缺失对照`** 三栏＋**双路规划栏（深挖科学问题 vs 新试错方向）**；`< 5` 个方向强制列下一互异方向方案，禁止收工）；2. **P0/P1 清单**（含 `file:line` 与对主张影响）；3. **实测命令与输出**；4. **0 算力优先修复顺序**；5. **`五维泛化性披露表`**（`model_family`、`architecture`、`scale`、`task`、`deployment`，未测一律标 `未知 (unknown)`；**正负结论双向适用**，阴性/失败结论亦须标 `[实现/超参/规模]`）；6. **Notion 同步**（如已配置）。

## 第 5 步：成稿与产出收口门禁

收稿放行前须跑通 `./scripts/audit_paper.py --json` 全部门禁（各子命令与全量 CLI 参数明细见 `./references/redlines_and_cli_guide.md` §3）：
- `tex-sync`（由核验 JSON 生成宏，拦截撤回数字与 `TODO`/`pending`/`TBD`）；
- `bib-check`（离线括号/缺重引检查及 `--verify-doi` CrossRef 校验）；
- `svg-check`、`svg-layout-check`、`pdf-text-check`、`fig-lint`（对照 `./references/figure_and_reporting_stats.md` 查数值容差、字号与排版）；
- `consistency-sweep`、`claim-hygiene`（探索期防火墙、探索标签与模糊词）及核对稿件含 **`五维泛化性披露表`**；
- 人工盲审包 `--check-status`/`--score` 问责 + 纯 `pytest`（无 `PYTHONPATH`）全仓 CPU 通过。
