# 实验对抗红线、五维泛化披露表与 CLI 参数全解

本文档配合 `experiment-redline-audit/SKILL.md` 使用，集中承载第 3 步 `RED->GREEN` 10 条对抗单测写法、第 4 步结构化交付与五维泛化披露完整表格，以及第 5 步 `audit_stats.py` / `audit_paper.py` 全部 CLI 参数明细。

## 1. 第 3 步：十条轻量“先红后绿（RED->GREEN）”反例测试指南

**不要**另造测试框架，直接用项目原生运行器（`pytest`、`unittest` 等）新增精简测试文件（如 `test_adversarial_redlines.py`，参考 `../examples/test_redlines_template.py` 改写）：

1. **读取埋点陷阱（防偷看答案）**：把参考答案/gold 字段包进记录任何读取或成员检查的代理对象（免疫宽泛 `except Exception`），端到端跑在线流程，断言读取次数为 0。
2. **语义破坏反例**：篡改正常样本关键语义字段，断言在线校验器和离线评分器都必须拒绝。
3. **基线提示词与可控因素断言**：调用每个基线/消融输入构造器，断言原始关键上下文保留且输出随 `template_id`/配置变化。
4. **缺失依赖立即报错检查**：用 monkeypatch 遮蔽关键评分库，断言抛出 `ImportError`/`RuntimeError`。
5. **汇总指标红旗扫描器**：扫描汇总 JSON 中的低于随机任务、合成与公开集背离、截断飙升或切分 ID 重叠。
6. **指标与门禁双反例模拟**：上 GPU 前拿真实标签跑 1 秒合成测试，验 (a) **极端阳性用例**（100% 纯效应/偏置必检出）与 (b) **带翻转噪声的配对零假设**（预注册门禁假阳性率受控，如 `<= 5–10%`），并测数据 ID 唯一性与解析器格式/截断反例（全角冒号、Markdown 加粗、未闭合 `<think>`）。
7. **评估集 ID 全等与逐题 `.jsonl` 契约**：断言加载 ID 等于冻结主集（`unique_src` 与 SHA-256 吻合）、退役加载器不可静默选中、模拟/真实运行器写出的逐题 `.jsonl` 非空且行数等于 `n_eval`。
8. **汇总器往返校验与键集合全等**：主 JSON 字段逐一核对原始模式键（如 `gen_only` vs `full_text`），算差值前验证共有任务键集合相等。
9. **提示词零泄露、内嵌 JSON、生成器零假设与续跑一致性**：用 `../examples/test_redlines_template.py` 扫渲染提示词无答案/最优值泄露、验证内嵌 JSON 可解析、测嵌套 `<think>` 边界、测生成器零假设 FP 上限，并验证 `--resume` 幂等。
10. **理论四证人与真实调用守卫**：
    - **四项可证伪理论证人（`check_theory_four_witnesses`）**：理论宣称须用平实非套话证齐四项：(1) `minimal_positive`（最小非平凡用例通过）；(2) `nonzero_nuisance` + `sensitivity_control`（施加真非零干扰并证非零灵敏度差值，禁零噪声混过）；(3) `boundary_or_limit`（极端/边界表现正确）；(4) `premise_removal` + `mechanism`（撤前提必败并写清失败机理，禁“恒真”/`tautology`/`always true` 空话）。
    - **真实调用核验（`check_tests_reference_symbols` 与 `ImplementationCallGuard`）**：用 `check_tests_reference_symbols`（AST 可达调用检查，忽略 `if False:` 死分支与局部桩）及运行时 `ImplementationCallGuard` / `ImplementationCallGuard.patch(...)`（动态模块或 `assert_called(min_calls=1)`），防测试调空壳 mock 却没测到真代码。

**先红后绿原则**：每次为疑似或刚修的缺陷补反例测试，须先亲眼看到它在故障代码上**跑出红灯（FAIL）**，再认可修好后的绿灯。

## 2. 第 4 步：结构化放行 / 拦截交付物与五维泛化性披露表

> 签发交付物前，独立盲审必须按 `rules/AGENTS.md` 新派 `1` 个全新零先验只读 `invoke_subagent` 完成核查（禁复用旧子智能体或主窗直审）。

简明汇报结果，零吹嘘、零含糊兜底：

1. **最终结论（Verdict）**：明确给出 `GO`、`CONDITIONAL (reframe claims)` 或 `STOP & FIX`。
2. **P0 / P1 问题清单表**：列出严重级别、根本问题、精确 `file:line` 引用及对论文主张的具体影响。
3. **已实测的测试与扫描证据**：列出实跑命令与观察到的输出（如 `8 failed, 1 passed` -> `9 passed`）。
4. **最小化修复顺序**：先排**0 算力修复**（修 Bug、重划互斥切分、重评分、诚实命名、收窄宣称），再决定是否重跑 GPU。
5. **五维泛化性披露表（`五维泛化性披露表`）**：每份 `GO` / `CONDITIONAL` 交付物（对应 `rules/AGENTS.md` 评估原则 5）须如实披露实测范围与未测边界，禁把未测格子吹成普遍成立：

   | 维度（Dimension） | 状态（`已实测 (run_id)` / `未知 (unknown)`） | 已测范围或未测边界说明 |
   | :--- | :--- | :--- |
   | `model_family`（模型家族） | 例如 `已实测 (run_20261203)` 或 `未知 (unknown)` | 列出已测模型家族，并写明未测家族 |
   | `architecture`（架构） | 例如 `已实测 (...)` 或 `未知 (unknown)` | 写清已测与未测架构（Dense/MoE/encoder-decoder） |
   | `scale`（参数规模） | 例如 `已实测 (...)` 或 `未知 (unknown)` | 写清已测参数范围与未测规模区间 |
   | `task`（任务类型） | 例如 `已实测 (...)` 或 `未知 (unknown)` | 写清已测任务领域/题型与未验证领域 |
   | `deployment`（部署与推理条件） | 例如 `已实测 (...)` 或 `未知 (unknown)` | 写清推理引擎、量化、提示词/预算区间与未测配置 |

6. **Notion 同步（如已配置）**：若启用了 Notion 科研笔记本（见 `../../research-novelty-and-framing-audit/references/notion_workspace_blueprint.md`），在 `研究工作日志与成果库` 追加带 `YYYY-MM-DD HH:mm` 时间戳的编号行，记录结论、P0/P1 摘要与实跑输出（Smoke/Pilot/Full 同步记入 `实验与消融记录库`）。

## 3. 第 5 步：`audit_stats.py` 与 `audit_paper.py` 全量 CLI 参数明细

### 3.1 零依赖统计与门禁压测（`../scripts/audit_stats.py`）
- `mcnemar`：精确配对 McNemar 二项检验（`--b01`/`--b10` 或 `--input` JSONL，可选 `--correction bonferroni --n-tests K`、`--require-significant`）。
- `power`：Connor (1987) 配对双侧样本量估算（`--p01`、`--p10`、`--alpha`、`--power`）。
- `null-check`：平衡 Rademacher 符号翻转蒙特卡洛 + 精确 Clopper-Pearson 上置信区间（`--input` 或 `--diffs`、`--draws`、`--min-draws`、`--max-fpr`、`--seed`）。
- `cluster-bootstrap`：`python3 ./scripts/audit_stats.py cluster-bootstrap --input <JSONL> --treatment <ARM> --control <ARM> --expected-arms <LIST> [--non-inferiority-margin <M>]`（按 `item_id` 重采样，Phipson–Smyth (2010) p 值 `(k + 1) / (n_boot + 1)`，缺臂或题集不齐报 `INCOMPLETE_MISSING_ARMS` 退出码 `2`）。

### 3.2 成稿与产出收口（`../scripts/audit_paper.py`）
显式加 `--json` 返回有限值 `allow_nan=False` JSON；退出码：`0` 通过或仅警告，`1` 违规或 `--strict` 下有警告（`bib-check`、`svg-layout-check`、`pdf-text-check`、`fig-lint`、`consistency-sweep` 支持 `--strict`，`tex-sync` 用 `--strict-table-numbers`），`2` 为输入或网络错误：

1. **`.tex` 同步与黑名单（`tex-sync`）**：
   `python3 ./scripts/audit_paper.py tex-sync --metrics <METRICS_JSON> --write-macros <MACROS_TEX> --tex-files <TEX...> --withdrawn-numbers <OLD...> --blacklist TODO,pending,TBD [--strict-table-numbers]`
   由核验 JSON 重生成宏；禁留 `TODO`/`pending`/`TBD`、撤回数字和未套宏手填单元格。
2. **参考文献与 CrossRef DOI（`bib-check`）**：
   - 离线：`python3 ./scripts/audit_paper.py bib-check --bib <REF_BIB> --tex-files <TEX...>`（查括号平衡、无重复/缺引，再跑 `biber` + `pdflatex`）。
   - 在线/夹具：`python3 ./scripts/audit_paper.py bib-check --bib <REF_BIB> [--tex-files <TEX...>] --verify-doi [--timeout 10] [--offline-fixture PATH.json] [--strict]`（配 `--verify-doi` 时 `--tex-files` 可省；剥离 `https://doi.org/`/`doi:`；跳过无 DOI 的 arXiv/OpenReview；404、标题/作者不符、年份差 `>= 2` 报错；`±1` 年警告）。
3. **图表、版式、PDF 字体与绘图 Lint**（见 `./figure_and_reporting_stats.md`）：
   - `svg-check --metrics <METRICS_JSON> --svg-files <SVG...> [--tol 1e-6]`：按 `1e-6` 容差核对图中标注数值与 `metrics.json`。
   - `svg-layout-check --svg-files <SVG...> [--max-width-mm 183] [--min-font-pt 5.0] [--max-font-pt 7.0] [--strict]`：拦截 `<!doctype`、`<script>`、`<foreignObject>`、外部引用、超宽（`> 183mm`）、小于 `5.0pt`（`min-font-pt`）字号及越界锚点；渐变、滤镜、空 `<text>`、大于 `7.0pt`（`max-font-pt`）及缺单位发警告。
   - `pdf-text-check --pdf-files <PDF...> [--min-font-pt 5.0] [--max-font-pt 7.0] [--check-spacing] [--strict]`：查普通流与 `FlateDecode` PDF 流的物理字号（`Tf`/`Tm`/`cm`，范围 `5.0pt`–`7.0pt`）。
   - `fig-lint --py-files <PY...> [--strict]`：AST 查语法、彩虹色图、不规范矢量字体、`< 300 DPI`、缺误差棒、未保护 `np.interp`、未记录丢弃及仅导 PNG。
4. **一致性与表述洁癖（`consistency-sweep`、`claim-hygiene` + `五维泛化性披露表`）**：
   - `consistency-sweep --files <TEX_OR_MD...> [--strict]`：查末尾补零漂移（`8.26` vs `8.260`）、`this study`/`this work` 或 `SD`/`Std` 混用、长度/时间单位混用（`8.26` vs `8.258` 警告）。
   - 跑 `./scripts/audit_paper.py claim-hygiene` 全部三种模式：
     - `--exploration-firewall --explore-files <EXPLORE...> --frozen-files <TEX...>`（可选 `--exempt-numbers`/`--bib-text`）：禁探索期 3+ 位有效数字漏入冻结正文；
     - `--check-exploratory-labels --draft-files <DRAFT...> --keys <KEY...>`：确保事后/探索键标明探索性（`探索性结果` / `标为探索性` / `exploratory`），禁冒充主结果；
     - `--check-vague-words --files <FILES...>`（按需）：标出无统计支撑的空泛词（`strong`/`weak`/`hard`/`easy` 或无依据 `显著提升`）。
   确认稿件/报告含与第 4 步一致的**五维泛化性披露表（`五维泛化性披露表`）**。
5. **人工盲审包问责与全仓 CPU `pytest`**：待审 CSV 配只读 `--check-status` 与严格报错 `--score`，防未填评分静默通过或猜填；最后用纯 `pytest`（禁手拼 `PYTHONPATH`）跑全仓 CPU 测试。
