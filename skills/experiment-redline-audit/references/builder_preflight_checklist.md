# Builder Shift-Left Preflight Checklist (0-Compute Gate)

Execute this general 8-point preflight **before** handing any ML/LLM experiment
branch to an independent reviewer. Catching deterministic defects early avoids
multi-round `STOP & FIX` rework while keeping independent review as the final launch gate.

## 1. Rendered-Prompt Zero-Leak & Schema Example Validity
- Scan **100%** of rendered prompts across every condition/split to verify **zero**
  verbatim gold answers, oracle values, or secret reference strings appear in
  model inputs (dictionary-key traps alone do not catch prompt-formatting leaks).
- Parse **100%** of embedded structured-output examples (JSON/YAML/code blocks)
  with strict parsers (`json.loads` and schema/simplex validators) so malformed
  examples never induce artificial formatting failures.
- Keep deterministic format placeholders schematic (e.g., `"<integer>"` or
  `"<float>"` as valid JSON strings inside ```` ```json ```` fences) rather than
  concrete numbers that anchor model guesses or bare unquoted tokens that fail `json.loads`.

## 2. Generator Non-Degeneracy, Dual-Oracle Parity & Chance-Null FP Cap
- For parameterized or synthetic suites, cross-verify ground-truth labels or
  optimal values using an **independent second exact solver** (e.g., numerical LP
  primal/dual vs. exact rational arithmetic or brute-force search) with strict
  duality/agreement tolerances.
- Assert split key/parameter disjointness across calibration, validation, and
  held-out test splits, and exclude trivial or myopic endpoint degeneracies.
- Stress-test the evaluator under **uniform-random** and **trivial heuristic**
  baselines in 0-compute CPU simulation so chance-null false-positive pass rates
  stay strictly bounded below pre-registered decision margins.

## 3. Thinking-Model Parser Nesting & Truncation Rejection
- Strip reasoning blocks (`<think>...</think>`) using explicit **nesting-depth
  tracking** (`depth >= 1` when starting inside a prefilled reasoning block).
- Reject unclosed outer or nested reasoning truncations (`valid = False`,
  `truncated = True`) even if partial answer syntax appears inside unfinished prose.
- Verify tolerance boundaries (strict `<` vs `<=`) and formatting variants
  (full-width punctuation, Markdown emphasis) with explicit boundary unit tests.

## 4. Constrained-GPU VRAM/KV-Cache Budget & OOM Defense
- Pre-compute per-model worst-case memory before GPU allocation:
  `model_weights + kv_cache(batch_size, max_seq_len) + workspace <= 0.88 * VRAM`.
- Set conservative per-model `batch_size`, pin execution explicitly to target
  device(s) rather than silent CPU offload, implement automatic OOM batch-size
  halving retries, and ensure callers drop references cleanly before cache cleanup.

## 5. Incremental Atomic Flush, Idempotent `--resume` & Smoke-First Slicing
- Execute sequentially across conditions/arms with **atomic per-batch `.jsonl`
  flushing** so disconnects lose at most one batch.
- Support `--split`, `--models`, and `--modes` CLI slicing to run a fast
  small-sample hardware/sanity smoke probe (~15–20 min) before full grids.
- Prove in a CPU test that interrupting mid-run and restarting with `--resume`
  yields **zero duplicate keys** and byte/metric-identical output to a full run.

## 6. Incomplete-Arm Gate & Zero-Compute Reproduction Deliverable
- When required models, conditions, or arms are missing, gate aggregators must
  return `INCOMPLETE_MISSING_ARMS` instead of silently substituting partial data
  into `GO`/`STOP` flags.
- Attach to the review handoff: exact commit SHA, full 0-compute `pytest` output,
  and deterministic `--dry-run` reproduction command.

## 7. 冒烟运行的正/负对照分区与确定性单测无望早停门槛
- **正/负对照冒烟分区**：条件适用时，将小样本冒烟探针拆分为互不重叠的两个子集——**正对照子集**（预期存在真实效应，满足 `effect >= min`）与**安慰剂/负对照子集**（预期无效应，满足 `|effect| <= max`，且 `max < min`），并在扩大到全量评测网格前直接从原始输出重新计分核验。
- **确定性单测无望早停门槛**：仅适用于**二元确定性单测或可执行通过率门槛**（`0 <= s <= n <= N`、`N >= 1`、`0 < q <= 1`，其中 `s` 为已完成 `n` 条样本中的通过数，`N` 为总样本数，`q` 为最低目标通过率）。仅当即便剩余 `N - n` 条样本全部通过也无法达到 `q` 时，即满足：
  `(s + (N - n)) / N < q`
  才允许提前止损早停。**严禁将此公式或任何中途结果用于统计假设检验（偷看 p 值早停 / p-value peeking）**；未预先注册 alpha-spending 边界时，绝不可根据中途 p 值提前终止确证性实验。

## 8. 只追加不篡改的保留集访问账本
- 每次读取数据集切分时，必须在**只追加不篡改的保留集访问账本**（默认路径 `.research/holdout_access.jsonl`，每条记录字段 `{dataset_sha256, split, run_kind, timestamp, note}`，其中 `run_kind` 取值 `explore | smoke | tune | confirm | final_eval`）中登记：
  `python3 scripts/audit_dataset.py --record-holdout --dataset-file <PATH> --split <SPLIT> --run-kind <KIND>`
- 在运行任何确证性最终评测（`confirm` / `final_eval`）前，先用 `--check-holdout` 核验干净来源：
  `python3 scripts/audit_dataset.py --check-holdout --dataset-file <PATH> --run-kind confirm`
- 同一份数据指纹（`dataset_sha256`）只要此前曾以探索/冒烟/调参模式（`explore` / `smoke` / `tune`）访问过，再用于 `confirm` 或 `final_eval` 时，脚本会直接拦截并报 `HOLDOUT_CONTAMINATION`（退出码 `1`，且**拒绝追加写入**）。

## 9. 新方案盲区四问自检与内置诊断探针自研自验（防失真细节）

### 9.1 前瞻性盲区四问与即时诊断灯展开
1. **粒度匹配**：核查表征或对齐损失是否过粗，防止把局部事实、数值/实体或稀疏关键词元糊成均值。
2. **读写协议匹配**：若接收端权重冻结，验证其是否从未见过软前缀/注入特征而导致“只写不读”拒读死锁。
3. **无路标外推断层**：带显式路标/固定模板的合成任务过关后，验证能否无降级迁移到无路标、变长且噪声混杂的真实任务。
4. **主副梯度与性价比**：核查辅助/正则损失是否碾压主梯度造成高熵噪点，并确认在推理精度/延迟上能打平同预算文本摘要基线。
- **随附 4 项即时诊断灯**：`分项梯度范数比`（主任务 vs 辅助/正则项）、`表征塌缩余弦相似度（cos）`、`接收端前缀注意力占比`、`同预算基线对比差（含 doc_headroom）`，实现**首格落地即判病因**。

### 9.2 “一次带回全部失败定位信息”内置探针与 4 项自研核查
- **零二轮补探原则**：新 GPU 实验或 Pilot 脚本须在单次运行内自带约 `<= 1%–2%` 开销轻量探针并落盘至 `summary*.json`——含各中继阶段保真度探针（**仅用训练切分拟合、评估切分只读测**，严防泄露）、退化/坍塌与注意力熵监控、跨文档输入/输出余弦与一致率、分项损失拆解（语义答案词 vs 模板词）及**接收端注意力/logits 敏感度**；**缺关键埋点不得放行上卡**。
- **测病灶必须自研自验（同级反例核查 4 关）**：绝不依赖粗粒度汇总分或未经自验的第三方脚本，所有瓶颈定位探针须自建并接受**同级反例核查**：
  1. **位置对齐**：验证注意力/logits 探针盯在真实语义答案 token 而非固定模板首缀；
  2. **底座同源**：跨跑/跨卡对比必验同一 **Stage-0 权重哈希** 与同一子种子题集；
  3. **防捷径穿透**：并用 `train_subset` 中间推理一致性与终答准确率，拆穿“终答虚高但槽位/算术 `0%`”的死记硬背；
  4. **逐例交叉证伪**：抽检同文档异问题 vs 同问题异文档、**错配真值命中率**与严格正则原文回放，避免探针口径失之毫厘导致归因谬以千里。

### 9.3 受限显存与 KV-Cache 核算细则
- 上卡前逐模型核对：`weights + kv_cache(batch_size, max_seq_len) + headroom <= 0.88 * VRAM`；
- 显式锁卡防静默卸 CPU、OOM 自动减半批大小、清缓存前先解绑调用方引用再执行 `gc.collect(); torch.cuda.empty_cache()`，确保多账号 Google Colab GPU 操作与 `colab-gpu-experiment-ops` 衔接一致。
