---
name: colab-gpu-experiment-ops
description: >-
  执行 LLM-research 多账号 Google Colab GPU 实验流：含 G4/A100/H100 调度、>=80% 利用率调优、同路线 CPU/GPU 异步叠跑与共享缓存串行快测、25 分钟保活、24 小时防回收备份及跨会话交接。适用于远程跑卡、监控与交接。
---

# Colab 显卡与实验执行操作手册

本手册绑定 `LLM-research` 红线与多账号 Colab GPU 流水线，严禁明文记录密钥（从环境变量或 `~/.cache/huggingface/token` 读取）。工作语言（30%/70% 大白话）、模型分级与一任务一弃、`~80k–100k` 换窗归档、极简 `send_message` 及 `schedule` 禁轮询见 `rules/AGENTS.md`；等待期缓存、`N<=32`、7 字段 `Anomaly Log` 与 `scratch/` 7 项交接见 [gpu_idle_and_shared_cache.md](./references/gpu_idle_and_shared_cache.md)，异常模板见 [handoff_templates.md](../multi-session-research-ops/references/handoff_templates.md) `(g)`。

## 场景 1：刚抢到任何一张 GPU 卡（开卡预拉与账号隔离）

- [ ] **开卡第一顺位铁律（不等指令、抢卡即预拉）**：**任何一张 GPU 卡**（主卡/接力卡/备用测试卡）**一抢到手**，**不管后续运行指令或盲审签发是否已到**，**第一时间就地预拉**当前已敲定已知底座模型权重、分词器与非 Holdout 公开缓存，**绝不干等空载被系统回收**（**仅限已敲定的已知底座模型，未敲定前仍按 `rules/AGENTS.md` 追问不猜填**；**严禁触碰 Holdout** 或无签发跑 `N>32` -> `./references/gpu_idle_and_shared_cache.md` §1）。
- [ ] **多账号状态隔离与防静默重分配**：Account A（主账号）走 `colab__*` MCP 或 `--auth=oauth2`（`colab__get_subscription` 查配额）；Account B（备用 CLI Ultra）每个账号/智能体独传 `--auth=adc --config /tmp/colab_<label>.json`（用对应 `--config ... usage` 查余量），绝不覆盖 `~/.config/colab-cli/sessions.json`。已分配运行时命令（`exec`/`upload`/`download`/`ls`/`status`/`stop`）必加前缀 `COLAB_CLI_ASSIGN_RETRIES=0`。
- [ ] **IPython 后台脱壳执行**：`colab exec` 运行在 IPython 而非裸 bash，长任务必用 Python `subprocess.Popen(["bash", "-c", "nohup python3 -u ... > /tmp/run.log 2>&1; echo $? > /tmp/run.rc"], start_new_session=True)` 脱壳并持久化退出码与日志。
- [ ] **大显存卡轮换与 `40GB` 兜底止损**：按 `G4 -> A100 --high-mem -> A100 -> H100` 轮换（`colab --auth=adc --config /tmp/colab_<label>.json new -s <session_name> --gpu G4`）；`40GB` `A100` 仅作临时兜底，拿到 `80GB/96GB` 卡并同步完数据后立即 `COLAB_CLI_ASSIGN_RETRIES=0 colab ... stop -s <name>` 停卡止损 CU。

## 场景 2：上卡前与等待期调度（参数确认与串行快测）

- [ ] **模糊参数/超参不猜填，先追问确认**：学习率、batch size、采样/温度、生成长度、随机种子、切分路径或卡型有缺失或歧义时，先追问用户或预注册文档。
- [ ] **外部基线锁 SHA 与烟雾先行**：复现 SOTA 必核对原论文与官方源码（锁精确 commit SHA）并与我方严格隔离；先主线后扩展，上卡前必过 `0` 算力（`pytest`、`--dry-run-scan-only`）与 `--smoke-test`/`--smoke-n`（零泄露、零 `NaN/Inf`）。
- [ ] **等待期防空转与共享缓存 `N<=32` 串行快测**：待审 `HOLD` 仅做隔离预计算（`raw_generations`、`input_fingerprint`、`FAISS`、冻结 SHA 探针）及 `N<=32` 串行单最优选快测与**同路线 CPU/GPU 异步叠跑**（**跨方向路线串行推进** -> `./references/gpu_idle_and_shared_cache.md` §1–§2）；**严禁碰 Holdout**，**探索期具体数值严禁入冻结正文**，`N>32` 或正式结论必先签 `GO_SMOKE` / `GO_FULL`。
- [ ] **正式跑卡 SHA 门禁**：启动 `N>32` 正式任务前跑 `python3 scripts/code_sha_gate.py verify --repo .`（`ast-scan --path <dir>` 查吞错/截断陷阱），确认工作区干净且 `reviews/*.md` 签发 SHA 对齐 `HEAD`。

## 场景 3：跑卡监控与“完一报一”门控

- [ ] **每次上卡必内置“失败即定位”全链路诊断探针（绝不做完一次再补探一次）**：耗卡实验与 Pilot 须自带 `<= 1%–2%` 开销轻量探针并原子写入 `summary*.json`：① **分段保真探针（仅用训练集拟合、在测试集只读评估）**定位“源端写入 → 隐槽位瓶颈 → 目标端读取”；② **退化坍塌与分项监控**（隐状态/输出**余弦相似度**、注意力**归一化熵**与峰值、答案词 vs 模板词分项损失、训测差与安慰剂一致率）；③ **接收端敏感度探针**（前缀注意力占比与替换对照 **logits 偏移量**）。
- [ ] **多臂消融与快筛执行“完一报一”门控（严禁同一超参无门控连跑）**：严格执行**“完一报一”逐格门控**——每完 1 格立即回传梯度比、表征塌缩（`cos`）、注意力占比、基线差与 `doc_headroom`；**未获主控门控确认前，禁止自动用同一超参连跑下一臂**（杜绝无门控连跑 `C1→C2→C3`）。若底座 `doc_headroom < 10 pp` 或梯度反伤，**立即停表止损并转切高余量任务**（标 `[底座/任务]`）；**跨方向路线串行推进**、**完一方向无论成败兵分两路**（深挖科学问题 vs 开辟新试错方向）及 `>= 5–6` 个互异方向分诊铁律见 `./references/gpu_idle_and_shared_cache.md` §2 与 `rules/AGENTS.md`。
- [ ] **目标 `>= 80%` 利用率与 `G4`/`A100` 硬件隔离**：剩余显存充裕（如 `>= 24 GiB`）时保持 KV-cache 常驻显存并配 OOM 自动减半 batch size（不默认退化成慢速 CPU 卸载）；`G4`（`RTX PRO 6000 96GB`）FP64 极慢（`1:64`），绝不在 `G4` 重复跑 FP64 求解（加载 `A100` 拟合好的 `--mapper-ckpt` / `.pt`），在 `G4` 跑准确率评测必加 `--skip-ttft` 防污染 `A100-SXM4-80GB` TTFT 基准表。
- [ ] **单格/单元完即全量拉回（严禁攒多格再拉）**：独立单元完成（`summary*.json` 或退出码 `0`），须在**当次 `*/25` 巡检内**立即将 `summary*.json`、`per_item*.jsonl`、`raw_generations*.jsonl`、日志及 `ckpt_lora_*` / `*.pt` 全量拉回本地双备份并核验非空；长任务按 `item_id` 逐条原子写入 `.jsonl` 并支持幂等 `--resume`。
- [ ] **CU 与卡状态变更程序记账**：每次卡状态变更或计费节点用 `python3 scripts/cu_ledger.py append --account <acct> --gpu <gpu> --status <status>` 记入 `.research/cu_ledger.jsonl` 替代手改 `.md` 宽表。

## 场景 4：防回收撤离、异常处理与换窗交接

- [ ] **25 分钟保活与 VM 计时（`schedule` 唯一用途）**：接管立即读 `/proc/uptime`（或 `uptime -s`）记 `vm_uptime_h`（禁按 `PID` 误判），建 `*/25 * * * *` `IsDaemon=true` 探针（`nvidia-smi` + `torch.randn(512, 512, device="cuda", dtype=torch.bfloat16)` + 检查日志/进程/`vm_uptime_h`），完成后 `manage_task(Action="kill")`；等待回传禁设 `schedule` 轮询。
- [ ] **22 小时强制预撤离（`PRE_EVICTION_DRAIN`）**：每次 `*/25` 核对 `vm_uptime_h`：一旦 **`vm_uptime_h >= 21.5h` 启动撤离（`22.0h` 硬死线）**，立即拉回增量 `.jsonl`、`summary*.json`、日志、`*.pt`/`ckpt_lora_*` 与 `/tmp/*_sync.tar.gz`；无法在 `23.0h` 前完结则优雅停跑切新卡 `--resume`，禁赌到 `23h+` 遭 `pruned`。
- [ ] **异常台账与作废隔离**：`/goal` 按队列报 ETA 与 CU；CU/空载（连续 `>10 分钟` 报 `IDLE_HOLD_STOPLOSS_ALERT`）用 `scripts/cu_ledger.py` 记入 `.research/cu_ledger.jsonl`；遇 OOM/CUDA/高截断/指纹失败/`STOP & FIX`，按 `./references/gpu_idle_and_shared_cache.md` §3 与 `handoff_templates.md` `(g)` 记入 7 字段 `Anomaly Log` 并隔离标废（**严禁在作废目录 `--resume`**）。
- [ ] **无损换窗交接与老会话归档**：主窗达 `~80k–100k` 即在 `scratch/` 写齐交接单 7 要素（在线显卡/`vm_uptime_h`/CLI 参数/CU/备份/队列/停跑清单 -> `./references/gpu_idle_and_shared_cache.md` §4），`CreateConversation` `"model": "gemini-4-hydrogen-high"` 接管并建保活后停旧任务，立即 `UpdateConversation` 设 `"archived": true` **归档对应老会话**（禁 `DeleteConversation`），极简 `send_message` 汇报锚点。
