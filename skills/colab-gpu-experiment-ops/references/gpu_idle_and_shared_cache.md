# 评审等待期防空转、共享缓存快测与异常台账细则

本文档承载 `colab-gpu-experiment-ops`（及 `multi-session-research-ops` Step 3）的等待期可复用预计算、闲置测试卡共享缓存 `N<=32` 快测、CPU/GPU 异步叠跑与 7 字段 `Anomaly Log` 完整细则。

## 1. 评审等待期防空转与“可复用指纹隔离预计算”（Avoid GPU Idle During Review Waits / 评审等待期防空转）

> **开卡后第一顺位默认动作（不等指令、抢卡即预拉）**：**任何一张 GPU 卡（含主卡、接力卡、备用测试卡）一抢到手，不管后续运行指令或盲审签发是否已到，第一时间就地预拉当前项目所需模型权重、分词器与非 Holdout 公开底座缓存至本地磁盘，绝不干等空载被系统回收**（**仅限已敲定的已知底座模型，未敲定前仍按 `rules/AGENTS.md` 追问不猜填**）——预拉启动或落盘后，再无缝衔接下方等待期显存/吞吐探针与安全隔离预计算（全程严禁触碰 Holdout 或在无签发时擅跑 `N>32` 正式任务）。

与 `@skill:multi-session-research-ops` 对齐：当显卡已经开着、而待审分支正在等待盲审签字（`HOLD` 状态）或预判后续可能因代码小 Bug / 样本量不足补跑时，**不要让显卡干等空转**，但必须把计算严格锁在**与未审批代码、作废目录和 Holdout 测试集彻底隔离**的可复用预计算范围内：

1. **允许的基础硬件热身与冻结基线**：
   - 把模型权重与分词器预拉到本地 `cache`（抢卡后第一顺位默认动作即已触发，此处核验并补齐非 Holdout 公开底座缓存）；
   - 用合成/公开虚拟输入实测显存与吞吐探针（确认峰值 `<= 0.88 * VRAM`、KV-cache 合理且 OOM 减半兜底生效）；
   - 跑 **already-frozen, `GO`-locked** 解耦基线或上游映射器：**MUST execute inside a separate isolated directory checked out at the `GO`-locked frozen commit SHA**（在独立隔离目录中检出至 `GO`-locked 冻结 commit SHA，严禁在刚同步了未过审 `<commit_sha>` 的同一目录运行），或仅在通过 `git diff <frozen_sha> <commit_sha>` 证明 `zero shared loader/util/config changes`（loader/util/config 零共享改动）后才允许运行。
2. **三大可复用预计算优先项（绝不碰 Holdout 测试集或未定稿分支逻辑）**：
   - **(a) 原始生成直存（`raw_generations.jsonl`）**：只要推理提示词与解码配置已锁定，所有 GPU 推理**必须优先逐题保存未解析的原始输出 `raw_generations.jsonl`**（按 `item_id` 存原始生成文本、`logprobs`、`tokens`、`finish_reason`）。这样后续哪怕发现 CPU 解析或计分脚本有 Bug，**只需几秒在 CPU 上重跑评分，不必重跑整轮显卡推理**；
   - **(b) 仅依赖输入的共享缓存**：预计算与待审算法改动完全无关的共享中间产物，包括 `GO`-locked 冻结 SHA 下的固定基线原始生成、检索向量与 `FAISS` 索引、以及固定 system prompt 的 KV-cache 前缀；
   - **(c) 已审批扩样本池的增量分片**：若预估后续需要扩充样本量，可先对**已获批的扩样本池**按 `item_id` 分片并开启幂等 `--resume` 预跑新增样本，后续扩表时直接复用已完成分片，避免重复计算已跑过的题目。
3. **硬性缓存卫生防火墙（`input_fingerprint` 自动失效机制）**：
   - 每一份预计算产物与缓存目录**必须**显式绑定并写入 `input_fingerprint`（由 `git SHA + prompt_template_hash + model_weights_sha + decode_params_sha` 联合哈希构成），且存放在独立隔离目录；
   - **只要输入样本、提示词模板、模型权重或解码参数发生任何改动，`input_fingerprint` 必须自动判定失效并触发重算——严禁静默复用过期脏缓存！**
4. **抢占切换与止损停卡**：
   - 严禁在等待期偷跑 Holdout 评测或未过审分支评估（违者报 `HOLDOUT_CONTAMINATION` 与 `STOP & FIX`）；一旦 `GO_SMOKE` / `GO_FULL` 到达，立即优雅结束当前原子批次并马上切回 `P0` 主线实验；
   - 若等待时间很长且已无安全的预计算可跑，立即停掉临时兜底卡（如 `40GB` `A100`）止损 `CU`。

## 2. 闲置测试卡：共享缓存与串行单最优选快测（Shared-Cache Fast Prototyping）

当拥有独立测试卡（或主线与测试卡分工隔离）且处于小规模探索阶段（配合 `@skill:multi-session-research-ops`“先测后评、有问题再测”）时，**仅限非 Holdout `N<=32` 小样本诊断快测**：**跨方向未验证候选路线必须串行单最优选推进**，利用**只读共享底座缓存**免去前后串行轮次重复计算，严禁同时并发多条跨方向候选路线：

1. **只读共享重资产缓存，强制绑定 `input_fingerprint` 与隔离 Holdout**：
   - 固定小样本探索种子（如 `seed=1042`）、非 Holdout 题目切分、本地模型权重缓存、目标侧适配器（如已收敛 `LoRA_B`）、已校准映射器（如 `mappers_cal2048/*.pt`）以及冻结基线小样本预测全部以**只读**方式跨**前后串行轮次**共享，且必须显式绑定 **`input_fingerprint`** 防混读错版本；**严禁读取或接触 Holdout**；
   - **共享磁盘缓存只用于前后串行轮次免重算**：每次仅运行当前后验胜算最高的 `1` 条候选路线，只训练或运行该轮差异模块，复用公共底座与特征提取缓存省去数十分钟重算（不再要求对不同辅助损失权重、注入层位或表示空间等跨方向候选路线同卡并发执行）。
2. **严格目录与溯源隔离，禁止污染基线与冻结正文**：
   - 每个方案必须写入独立隔离变体目录并绑定 `src_ckpt_dir` / 变体指纹到元数据；**严禁覆写冻结基线、严禁复用 `STOP & FIX` 污染目录**；**探索期具体数值严禁写入冻结正文**（须在独立新样本重新验证）。
3. **同卡并发硬边界（仅限已锁定单一当前路线内部）**：
   - **严禁跨方向同卡并发**：未锁定的跨方向候选路线一律串行单最优选推进（完一方向再依后验重规划），禁止借“显存有余量”同时并发多条跨方向候选路线；
   - **允许同卡并发的唯一范围**：仅限**已锁定单一当前路线内部**的配对基线对照、互斥数据分片、`0.88 * VRAM` 缓存预热或已获批 `GO` 确认臂；并发前必核各自峰值显存之和 `<= 0.85 * VRAM` 且端口与输出路径完全隔离；若联合评测阶段需同时常驻双模型或单路已 `> 50% VRAM`，则切换为高显存队列顺序共享同一套常驻缓存，避免双进程互挤触发 OOM。
4. **“完一报一”逐格门控、止损转切与扩样本签发**：
   - 小样本快测与多臂消融严格执行**“完一报一”门控**：每跑完 1 格立刻回传分项梯度比、表征塌缩指标（`cos`）、注意力占比、基线差与 `doc_headroom`；**未获主控门控确认前，禁止自动用同一超参连跑下一臂**（杜绝无门控连跑 `C1→C2→C3`）。
   - 若诊断灯显示中间截断/未写入，结合探针读数调参发起下一组配对对比；若发现目标底座 `doc_headroom` 不达门槛（如 `< 10 pp`）或梯度严重反伤，**立即停表止损并转切高余量任务**（仅标 `[底座/任务]` 作用域；停卡切换后不可跳过 `experiment-redline-audit` `§5` 四维反事实分诊与 `>= 5–6` 个互异方向探索直接判方法论死刑或收工）。此外，跨方向未验证候选路线必须串行推进（每次只做当前最有把握的 `1` 条路线，做完依最新后验动态重规划，禁并行铺开多路线或照旧表跑满；微调学习率/换种子仅计 `1` 个方向），**每方向完结（无论成败）后验复盘必兵分两路**（深挖科学问题 vs 开辟新互异试错方向）。**调参收敛后若要扩样本（`N>32`）或作为正式结论，必须打包原始日志送盲审先签 `GO_SMOKE` / `GO_FULL`**。
5. **已锁定单一当前路线内部的 CPU 与 GPU 阶段解耦与异步叠跑**：
   - **进入长耗时 CPU 阶段前必清光 GPU**：凡脚本包含“GPU 抽特征/前向推理 -> 移至 CPU 跑长耗时回归、MLP、Bootstrap 或置换检验”，一旦张量拷贝回 CPU 内存，**必须立即 `del` 模型/优化器/映射器引用并执行 `gc.collect(); torch.cuda.empty_cache()`**，把 GPU 显存降回 `~0 MiB`，严禁在几十分钟 CPU 循环期间死占几十 GB 显存；
   - **同路线内部异步叠跑（严禁借 CPU 空档偷跑跨方向候选路线）**：只要前序任务切入纯 CPU 阶段且显卡利用率归零、空闲显存满足要求，调度方仅限在**已锁定单一当前路线内部**异步叠跑同路线的配对基线对照、数据分片、`0.88 * VRAM` 缓存预热或已获批 `GO` 确认臂，不要在同路线内让 GPU 干等纯 CPU 拟合完结；
   - **CPU 限核防饥饿 + 探索模式降采样**：CPU 重负载与 GPU 训练同机叠跑时，必须为 CPU 进程设置线程上限（如 `--cpu-threads`、`OMP_NUM_THREADS` / `MKL_NUM_THREADS` / `torch.set_num_threads` 保留核心余量给 DataLoader 与 Python 主循环），避免 `4800%` 满核拖慢 GPU 吞吐；小样本探索阶段优先配合轻量开关（如降低置换次数、跳过重型控制组重算），把诊断耗时从数十分钟压缩至数分钟。

## 3. 结构化异常与翻车记录单（Anomaly Log / 异常与翻车记录单）

一旦发生 OOM、CUDA 报错、截断率飙升、指纹校验失败、静默崩溃或意外掉卡，必须立即按下列 7 个固定字段结构化记入实验异常台账（交接模板见 `../../multi-session-research-ops/references/handoff_templates.md` `(g)`），并把受影响产物隔离标废（**严禁在作废目录上直接 `--resume`**）：

- `timestamp`: 异常发生时间（`YYYY-MM-DD HH:mm`）
- `step_or_arm`: 所属阶段与实验臂/模型名（如 `smoke / qwen3-8b-ours`）
- `symptom`: 客观异常现象（不写主观猜测）
- `vram_or_exit_code`: 峰值显存占用或进程退出码（如 `94.2/96 GiB, exit=137`）
- `suspected_cause`: 初步排查定位（需附日志或 `file:line` 线索）
- `action_taken`: 当场采取的止损/修复动作
- `invalidated_outputs`: 已隔离或作废的输出路径与区间（明确标明不可复用）

## 4. 无损跨会话 GPU 交接单路径与 7 项必含要素

当 GPU 执行主窗口达 **`~80k–100k Token`（或 ~12–15 轮 / ~120 KB 转录）** 触发换窗接力时，**必须在 `scratch/` 目录下写清完整交接单**（再用 `CreateConversation` 起新会话接管保活与首轮探针，确认接管后按 `rules/AGENTS.md` 归档老会话），交接单须逐项列齐以下 **7 项 GPU 交接必含要素**（其余通用旋转交接模板见 `../../multi-session-research-ops/references/handoff_templates.md` `(h)`）：

1. **在线显卡**：当前仍在运行的 Colab 会话名与 GPU 型号（如 `G4` / `A100` / `H100`）；
2. **`vm_uptime_h`**：通过 `/proc/uptime`（或 `uptime -s`）实测的 VM 真实已运行时长（用于判断距 `21.5h–22.0h` `PRE_EVICTION_DRAIN` 死线的余量）；
3. **账号 CLI 参数**：各账号对应的 `--auth` 与独立 `--config /tmp/colab_<label>.json` 参数（防串号覆盖）；
4. **CU 余额**：各账号最近一次查询的 Compute Units 剩余配额；
5. **本地备份路径**：已完成单元及增量断点拉回本地的双备份绝对路径（含已核验非空的文件清单）；
6. **精简任务队列**：待跑/续跑任务列表、对应 `--resume` 命令与隔离目标输出目录（排除已污染/作废目录）；
7. **停跑清单**：已释放或必须立即 `stop` 止损的临时兜底卡（如 `40GB A100`）及待停旧 `*/25` 守护任务 ID。

## 5. CU 追加账本与 `10 分钟` 纯空载 `HOLD` 止损（`scripts/cu_ledger.py`）

严禁在对话或交接期反复重写 40 KB Markdown 宽表；改用纯标准库 CLI `python3 scripts/cu_ledger.py` 原子追加紧凑 JSONL（默认 `.research/cu_ledger.jsonl`）：

- **记录状态（`append`）**：
  `python3 scripts/cu_ledger.py append --account <acct> --gpu <G4|A100|H100> --status <running|idle|hold|reclaimed|stopped|grab_failed_503> --task <name> --cu-delta <val> --cu-remaining <val> --vm-uptime-h <h> --commit-sha <sha> --note "<brief>" --json`
- **汇总与风控告警（`summary`）**：
  `python3 scripts/cu_ledger.py summary --ledger .research/cu_ledger.jsonl --render-md --json`
  - 自动统计总消耗 CU、各账号 `grab_failed_503` 次数；
  - **连续 `10 分钟` 纯空载 `HOLD` 止损**：若某卡连续处于 `idle` / `hold` 超过 `10 分钟` 且无合理预拉/预计算任务，立即触发 `IDLE_HOLD_STOPLOSS_ALERT`（立即 `stop` 兜底卡或切出）；
  - **21.5h 强撤离预警**：活跃卡 `vm_uptime_h >= 21.5` 即触发 `PRE_EVICTION_DRAIN` 预警。
