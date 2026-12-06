---
name: colab-gpu-experiment-ops
description: >-
  执行 LLM-research 多账号 Google Colab GPU 实验流：含 G4/A100/H100 调度、>=80% 利用率调优、同路线 CPU/GPU 异步叠跑与共享缓存串行快测、25 分钟保活、24 小时防回收备份及跨会话交接。适用于远程跑卡、监控与交接。
---

# Colab 显卡与实验执行操作手册

本手册绑定 `LLM-research` 红线与多账号 Colab GPU 流水线，**严禁**明文记录密钥（从环境变量或 `~/.cache/huggingface/token` 读取）。工作语言（30%/70% 大白话）、模型分级（`research`/`flash_lite`/`flash`）与一任务一弃、`~80k–100k` 换窗归档（`UpdateConversation` `"archived": true`，禁 `DeleteConversation`）、极简 `send_message` 及 `schedule` 禁轮询见 `rules/AGENTS.md`。

> 评审等待期防空转、共享缓存 `N<=32` 快测、CPU/GPU 异步叠跑、7 字段 `Anomaly Log` 与 `scratch/` 7 项交接细则见 [references/gpu_idle_and_shared_cache.md](./references/gpu_idle_and_shared_cache.md)；异常模板见 [handoff_templates.md](../multi-session-research-ops/references/handoff_templates.md) `(g)`。

## 1. 实验执行核心纪律

> **开卡第一顺位铁律（不等指令、抢卡即预拉）**：**任何一张 GPU 卡（含主卡、接力卡、备用测试卡）一抢到手，不管后续运行指令或盲审签发是否已到，第一时间就地预拉当前已敲定已知底座模型权重、分词器与非 Holdout 公开缓存，绝不干等空载被系统回收**（**仅限已敲定的已知底座模型，未敲定前仍按 `rules/AGENTS.md` 追问不猜填**；严禁触碰 Holdout 或无签发跑 `N>32`；细则见 `./references/gpu_idle_and_shared_cache.md` §1）。

1. **外部基线与源码双向核对**：复现 SOTA 必须核对原论文与官方源码（锁精确 commit SHA），与我方方法严格隔离。
2. **主线优先 + 烟雾先行 + 模糊参数不猜填**：
   - 先主线后扩展；上卡前过 `0` 算力（`pytest`、`--dry-run-scan-only`）与 `--smoke-test`/`--smoke-n`（零泄露、零 `NaN/Inf`）；
   - **模糊参数/超参不猜填，先追问确认**：关键参数（学习率、batch size、采样/温度、生成长度、种子、切分路径或卡型）缺失或有歧义时，先追问用户或预注册文档。
3. **每次上卡必内置“失败即定位”全链路诊断探针（绝不做完一次再补探一次）**：
   耗卡实验（含 Pilot/新方案）须同次运行自带 `<= 1%–2%` 开销轻量探针并原子写入 `summary*.json`：
   - **分段保真探针（严防泄露：仅用训练集拟合、在测试集只读评估）**：逐段定位“源端写入 → 隐槽位瓶颈 → 目标端读取”保留率；
   - **退化坍塌与分项监控**：记录隐状态/输出**余弦相似度**、注意力**归一化熵**与峰值、答案词 vs 模板词分项损失、训测差与安慰剂一致率；
   - **接收端敏感度探针**：记录迁移前缀注意力占比与替换对照 **logits 偏移量**。
4. **多臂消融与快筛执行“完一报一”门控（严禁同一超参无门控连跑）**：
   严格执行**“完一报一”逐格门控**：每完 1 格立即回传梯度比、表征塌缩（`cos`）、注意力占比、基线差与 `doc_headroom`；**未获主控门控确认前，禁止自动用同一超参连跑下一臂**（杜绝无门控连跑 `C1→C2→C3`）。若底座 `doc_headroom < 10 pp` 或梯度反伤，**立即停表止损并转切高余量任务**（标 `[底座/任务]`）；跨方向路线串行推进、完一方向无论成败兵分两路（深挖科学问题 vs 开辟新试错方向）、同卡并发与同路线 CPU/GPU 异步叠跑边界，以及 `>= 5–6` 个互异方向分诊铁律见 `./references/gpu_idle_and_shared_cache.md` §2 与 `rules/AGENTS.md`。
5. **盲审、`/goal` 自律与异常台账（Anomaly Log）**：
   正式及 `N>32` 须经独立盲审签 `GO_SMOKE` / `GO_FULL`；`/goal` 按队列报 ETA 与 CU。遇 OOM/CUDA/高截断/指纹失败/`STOP & FIX`，按 `./references/gpu_idle_and_shared_cache.md` §3 与 `handoff_templates.md` `(g)` 记入 7 字段 `Anomaly Log` 并隔离标废（**严禁在作废目录 `--resume`**）。

## 2. 多账号 Google Colab 状态隔离与 CLI 护栏

| 角色 | 接入方式 | 状态与配额检查约定 |
| :--- | :--- | :--- |
| **Account A（主账号 / MCP）** | Magpie `colab__*` MCP 工具或 `colab --auth=oauth2` | 使用默认 MCP/OAuth 状态；用 `colab__get_subscription` 查配额。 |
| **Account B（备用账号 / CLI Ultra）** | `colab --auth=adc --config /tmp/colab_<label>.json` | 每个账号/智能体单独传 `--config <scratch_json>`，不覆盖 `~/.config/colab-cli/sessions.json`；用对应 `--config ... usage` 查余量。 |

- **防静默重分配显卡**：针对已分配运行时的命令（`exec`/`upload`/`download`/`ls`/`status`/`stop`）必加前缀 `COLAB_CLI_ASSIGN_RETRIES=0`。
- **`colab exec` 跑的是 IPython，不是裸 bash**：长任务用 Python `subprocess` 后台脱壳并持久化退出码与日志：
  ```python
  import subprocess
  subprocess.Popen(
      ["bash", "-c", "nohup python3 -u ... > /tmp/run.log 2>&1; echo $? > /tmp/run.rc"],
      start_new_session=True,
  )
  ```
- **原子增量落盘**：长耗时 GPU 任务必须按 `item_id` 逐条原子写入 `.jsonl` 并支持幂等 `--resume`。

## 3. 算力调度、硬件隔离与高利用率

1. **大显存卡轮换（`G4 -> A100 -> H100`）**：
   ```bash
   colab --auth=adc --config /tmp/colab_<label>.json new -s <session_name> --gpu G4
   # 备选轮换: --gpu A100 --high-mem -> --gpu A100 -> --gpu H100
   ```
   `40GB` A100 仅作临时兜底卡：拿到 `80GB/96GB` 卡并同步完数据后立即 `COLAB_CLI_ASSIGN_RETRIES=0 colab ... stop -s <name>` 停卡止损 CU。
2. **目标 `>= 80%` 利用率**：剩余显存充裕（如 `>= 24 GiB`）时保持 KV-cache 常驻显存做批处理预填充/解码，并配好 OOM 自动将 batch size 减半的兜底逻辑，不默认退化成慢速 CPU 卸载。
3. **Blackwell `G4`（`RTX PRO 6000 96GB`）与 `A100` 硬件隔离**：`G4` 跑 BF16 极快但 **FP64 极慢（`1:64`）**，绝不在 `G4` 重复跑 FP64 求解（加载 `A100` 拟合好的 `--mapper-ckpt` / `.pt`）；在 `G4` 跑准确率评测务必加 `--skip-ttft`，防污染 `A100-SXM4-80GB` TTFT 基准表。

## 4. 等待期防空转、共享缓存快测与 24h 防回收交接

- **等待期防空转与共享缓存 `N<=32` 串行快测**：开卡先按 §1 铁律预拉；待审 `HOLD` 隔离预计算（`raw_generations`、`input_fingerprint`、`FAISS`、冻结 SHA 探针）及 `N<=32` 串行单最优选快测与同路线 CPU/GPU 异步叠跑细则见 `./references/gpu_idle_and_shared_cache.md`；**严禁碰 Holdout**，探索期具体数值严禁入冻结正文，`N>32` 必先签 `GO_SMOKE` / `GO_FULL`。
- **25 分钟保活与 VM 计时（`schedule` 唯一用途）**：接管立即读 `/proc/uptime`（或 `uptime -s`）记 `vm_uptime_h`（禁按 `PID` 误判），建 `*/25 * * * *` `IsDaemon=true` 探针（`nvidia-smi` + `torch.randn(512, 512, device="cuda", dtype=torch.bfloat16)` + 检查日志/进程/`vm_uptime_h`），完成后 `manage_task(Action="kill")`。等待回传禁设 `schedule` 轮询。
- **单格/单元完即全量拉回铁律（严禁攒多格再拉）**：独立单元完成（`summary*.json` 或退出码 `0`），必须在**当次 `*/25` 巡检内**立即把 `summary*.json`、`per_item*.jsonl`、`raw_generations*.jsonl`、日志及 `ckpt_lora_*` / `*.pt` 全量拉回本地双备份并核验非空。
- **22 小时强制预撤离（`PRE_EVICTION_DRAIN`）**：每次 `*/25` 核对 `vm_uptime_h`：一旦 **`vm_uptime_h >= 21.5h` 启动撤离（`22.0h` 硬死线）**，立即拉回增量 `.jsonl`、`summary*.json`、日志、`*.pt`/`ckpt_lora_*` 与 `/tmp/*_sync.tar.gz`；无法在 `23.0h` 前完结则优雅停跑切新卡 `--resume`，禁赌到 `23h+` 遭 `pruned`。
- **无损换窗交接**：主窗达 `~80k–100k` 即在 `scratch/` 写齐交接单 7 要素（细则见 `./references/gpu_idle_and_shared_cache.md` §4，含在线显卡/`vm_uptime_h`/CLI 参数/CU/备份/队列/停跑清单），`CreateConversation` `"model": "gemini-4-hydrogen-high"` 接管并保活后，停旧任务并 `UpdateConversation` 设 `"archived": true` 归档对应老会话（禁 `DeleteConversation`）。
