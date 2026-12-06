"""Tests for Phase 1C stats/figure reporting docs, GPU precompute hygiene, and handoff templates."""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
STATS_FIG_DOC = (
    REPO_ROOT
    / "skills"
    / "experiment-redline-audit"
    / "references"
    / "figure_and_reporting_stats.md"
)
REDLINE_SKILL = REPO_ROOT / "skills" / "experiment-redline-audit" / "SKILL.md"
REDLINES_CLI_DOC = (
    REPO_ROOT
    / "skills"
    / "experiment-redline-audit"
    / "references"
    / "redlines_and_cli_guide.md"
)
BUILDER_PREFLIGHT_DOC = (
    REPO_ROOT
    / "skills"
    / "experiment-redline-audit"
    / "references"
    / "builder_preflight_checklist.md"
)
NOVELTY_SKILL = REPO_ROOT / "skills" / "research-novelty-and-framing-audit" / "SKILL.md"
AUDIT_TEMPLATES_DOC = (
    REPO_ROOT
    / "skills"
    / "research-novelty-and-framing-audit"
    / "references"
    / "audit_templates.md"
)
COLAB_SKILL = REPO_ROOT / "skills" / "colab-gpu-experiment-ops" / "SKILL.md"
GPU_CACHE_DOC = (
    REPO_ROOT
    / "skills"
    / "colab-gpu-experiment-ops"
    / "references"
    / "gpu_idle_and_shared_cache.md"
)
SESSION_LIFECYCLE_DOC = (
    REPO_ROOT
    / "skills"
    / "multi-session-research-ops"
    / "references"
    / "session_lifecycle_ops.md"
)
HANDOFF_PATH = (
    REPO_ROOT
    / "skills"
    / "multi-session-research-ops"
    / "references"
    / "handoff_templates.md"
)

FORBIDDEN_BLOAT = (
    "马弗炉",
    "刚玉坩埚",
    "ARRIVE",
    "CONSORT",
    "Feishu",
    "飞书",
    "Obsidian",
)


def test_figure_and_reporting_stats_doc_covers_all_required_concepts():
    text = STATS_FIG_DOC.read_text(encoding="utf-8")

    for required in (
        "交互作用",
        "A 显著",
        "B 不显著",
        "CI",
        "PI",
        "重叠",
        "AUTHOR_INPUT_NEEDED",
        "小样本",
        "偏态",
        "异常值",
        "一图只说清一件事",
        "差值图",
        "闭环",
        "色盲友好",
        "5pt",
    ):
        assert required in text, f"Missing required concept '{required}' in {STATS_FIG_DOC.name}"

    # Per-chart checklist coverage
    for chart_type in ("柱状图", "箱线图", "小提琴图", "热图", "散点图"):
        assert chart_type in text, f"Missing chart type '{chart_type}' in {STATS_FIG_DOC.name}"


def test_experiment_redline_audit_skill_links_stats_and_five_audit_paper_cmds():
    skill_text = REDLINE_SKILL.read_text(encoding="utf-8")
    assert "references/figure_and_reporting_stats.md" in skill_text
    assert "references/redlines_and_cli_guide.md" in skill_text
    for subcmd in ("bib-check", "svg-layout-check", "pdf-text-check", "fig-lint", "consistency-sweep"):
        assert subcmd in skill_text, f"Missing CLI subcommand '{subcmd}' in {REDLINE_SKILL.name}"

    cli_doc_text = REDLINES_CLI_DOC.read_text(encoding="utf-8")
    for cmd_or_flag in (
        "bib-check",
        "--verify-doi",
        "--timeout",
        "--offline-fixture",
        "svg-layout-check",
        "--svg-files",
        "--max-width-mm",
        "--min-font-pt",
        "--max-font-pt",
        "pdf-text-check",
        "--pdf-files",
        "--check-spacing",
        "fig-lint",
        "--py-files",
        "consistency-sweep",
        "--files",
        "--strict",
    ):
        assert cmd_or_flag in cli_doc_text, f"Missing CLI token '{cmd_or_flag}' in {REDLINES_CLI_DOC.name}"


def test_colab_gpu_experiment_ops_anomaly_log_and_fingerprint_precompute():
    skill_text = COLAB_SKILL.read_text(encoding="utf-8")
    assert "references/gpu_idle_and_shared_cache.md" in skill_text
    assert "模糊参数/超参不猜填" in skill_text
    assert "Anomaly Log" in skill_text
    assert "input_fingerprint" in skill_text
    assert "raw_generations" in skill_text
    assert "item_id" in skill_text
    assert "--resume" in skill_text
    assert "Holdout" in skill_text

    ref_text = GPU_CACHE_DOC.read_text(encoding="utf-8")
    assert "Anomaly Log" in ref_text
    assert "异常与翻车记录单" in ref_text
    for field in (
        "timestamp",
        "step_or_arm",
        "symptom",
        "vram_or_exit_code",
        "suspected_cause",
        "action_taken",
        "invalidated_outputs",
    ):
        assert field in ref_text, f"Missing Anomaly Log field '{field}' in {GPU_CACHE_DOC.name}"

    assert "input_fingerprint" in ref_text
    assert "raw_generations" in ref_text
    assert "FAISS" in ref_text
    assert "item_id" in ref_text
    assert "--resume" in ref_text
    assert "Holdout" in ref_text
    assert "自动判定失效并触发重算" in ref_text


def test_handoff_templates_precompute_and_anomaly_log_preserve_fences():
    text = HANDOFF_PATH.read_text(encoding="utf-8")

    # Preserve strict fence invariants
    bash_blocks = re.findall(r"```bash\n(.*?)\n```", text, flags=re.DOTALL)
    python_fences = re.findall(r"```python\n(.*?)\n```", text, flags=re.DOTALL)
    assert len(bash_blocks) == 3
    assert len(python_fences) == 0

    text_blocks = re.findall(r"```text\n(.*?)\n```", text, flags=re.DOTALL)
    joined_text_blocks = "\n".join(text_blocks)
    for token in (
        "input_fingerprint",
        "raw_generations",
        "ANOMALY LOG",
        "timestamp",
        "step_or_arm",
        "symptom",
        "vram_or_exit_code",
        "suspected_cause",
        "action_taken",
        "invalidated_outputs",
    ):
        assert token in joined_text_blocks, f"Missing '{token}' inside ```text block of handoff_templates.md"


def test_zero_wetlab_or_unwanted_tool_bloat():
    for path in (
        STATS_FIG_DOC,
        REDLINE_SKILL,
        REDLINES_CLI_DOC,
        BUILDER_PREFLIGHT_DOC,
        COLAB_SKILL,
        GPU_CACHE_DOC,
        SESSION_LIFECYCLE_DOC,
        HANDOFF_PATH,
    ):
        content = path.read_text(encoding="utf-8")
        for forbidden in FORBIDDEN_BLOAT:
            assert forbidden not in content, f"Forbidden bloat '{forbidden}' found in {path}"


def test_ssot_layer3_contracts_for_redline_novelty_and_colab_handoff():
    # F-01: experiment-redline-audit Layer 3 contracts + SKILL.md pointer
    redline_skill = REDLINE_SKILL.read_text(encoding="utf-8")
    redlines_cli = REDLINES_CLI_DOC.read_text(encoding="utf-8")
    assert "redlines_and_cli_guide.md" in redline_skill and "§4" in redline_skill
    for token in (
        "预测器信号独立于目标好坏/成败标签",
        "item_id",
        "task",
        "raw_output",
        "parsed_answer",
        "correct",
        "truncated",
        "tokens",
        "latency_ms",
        "n_eval",
        "D(s) - D(P0)",
        "中性基线",
        "长度/格式对齐",
        "any_stage_truncation_rate",
        "actual_eval_cost - target_budget",
        "set(A.by_task.keys()) == set(B.by_task.keys())",
        "按任务严格交集重算",
    ):
        assert token in redlines_cli, f"Missing F-01 token '{token}' in {REDLINES_CLI_DOC.name}"

    # F-04: unified script path convention in redlines_and_cli_guide.md
    assert "./scripts/" not in redlines_cli
    assert "../scripts/" not in redlines_cli
    assert "skills/experiment-redline-audit/scripts/audit_stats.py" in redlines_cli
    assert "skills/experiment-redline-audit/scripts/audit_paper.py" in redlines_cli

    # F-02: research-novelty-and-framing-audit 7-class validation gates + SKILL.md pointer
    novelty_skill = NOVELTY_SKILL.read_text(encoding="utf-8")
    audit_templates = AUDIT_TEMPLATES_DOC.read_text(encoding="utf-8")
    assert "audit_templates.md" in novelty_skill and "§1.2" in novelty_skill
    for token in (
        "填补空白",
        "我没搜到",
        "纵深突破",
        "普通调参不算",
        "新问题落地",
        "新理论",
        "正反例证人",
        "成熟理论迁移",
        "新算法",
        "复杂度合同",
        "算法深化",
    ):
        assert token in audit_templates, f"Missing F-02 token '{token}' in {AUDIT_TEMPLATES_DOC.name}"

    # F-03: colab-gpu-experiment-ops scratch/ 7-item GPU handoff checklist + SKILL.md pointer
    colab_skill = COLAB_SKILL.read_text(encoding="utf-8")
    gpu_cache = GPU_CACHE_DOC.read_text(encoding="utf-8")
    assert "gpu_idle_and_shared_cache.md" in colab_skill and "§4" in colab_skill
    assert "scratch/" in colab_skill and "scratch/" in gpu_cache
    for token in (
        "在线显卡",
        "vm_uptime_h",
        "账号 CLI 参数",
        "CU 余额",
        "本地备份路径",
        "精简任务队列",
        "停跑清单",
    ):
        assert token in gpu_cache, f"Missing F-03 token '{token}' in {GPU_CACHE_DOC.name}"


def test_redline_audit_negative_counterfactual_triage_and_bidirectional_disclosure():
    redline_skill = REDLINE_SKILL.read_text(encoding="utf-8")
    redlines_cli = REDLINES_CLI_DOC.read_text(encoding="utf-8")

    for token in (
        "阴性结果反事实分诊与反包装门禁",
        "层位、容量、对齐目标、优化配方",
        "已观测事实 / 待排工程假阴性 / 缺失对照",
        "正负结论双向适用",
        "[实现/超参/规模]",
        "./references/redlines_and_cli_guide.md",
        "§5",
    ):
        assert token in redline_skill, f"Missing '{token}' in {REDLINE_SKILL.name}"

    for token in (
        "阴性结果四维反事实分诊检查表与三栏汇报模板",
        "正负结论双向适用",
        "[实现/超参/规模]",
        "层位（Layer）",
        "容量（Capacity）",
        "对齐目标（Alignment Objective）",
        "优化配方（Optimization Recipe）",
        "已观测事实",
        "待排工程假阴性",
        "缺失对照",
        "全线冻结 / 换新题",
    ):
        assert token in redlines_cli, f"Missing '{token}' in {REDLINES_CLI_DOC.name}"


def test_redline_audit_five_to_six_directional_exploration_gate():
    redline_skill = REDLINE_SKILL.read_text(encoding="utf-8")
    redlines_cli = REDLINES_CLI_DOC.read_text(encoding="utf-8")

    for token in (
        "5–6` 个互异方向性探索",
        "已实测互异方向探索计数 >= 5–6",
        "< 5` 禁收工",
        "下一互异方向方案",
        "./references/redlines_and_cli_guide.md",
        "§5",
    ):
        assert token in redline_skill, f"Missing '{token}' in {REDLINE_SKILL.name}"

    sec_5 = re.search(r"## 5\. 阴性结果四维反事实分诊检查表.*$", redlines_cli, flags=re.DOTALL)
    assert sec_5 is not None
    sec_5_text = sec_5.group(0)
    for token in (
        "5–6` 个互异方向性探索",
        "已实测互异方向探索计数表",
        "已实测互异方向探索计数",
        "下一互异方向探索方案",
        "禁止收工",
        "窄设定局部观测",
    ):
        assert token in sec_5_text, f"Missing '{token}' in redlines_and_cli_guide.md §5"


def test_redline_audit_sequential_single_best_and_f03_anti_gaming():
    redline_skill = REDLINE_SKILL.read_text(encoding="utf-8")
    redlines_cli = REDLINES_CLI_DOC.read_text(encoding="utf-8")

    for token in (
        "串行单最优选",
        "后验动态重规划",
        "1` 个方向",
        "并发盲铺",
        "照旧清单连跑",
        "同维调参/换种子仅计 `1` 个方向",
        "./references/redlines_and_cli_guide.md",
        "§5",
    ):
        assert token in redline_skill, f"Missing '{token}' in {REDLINE_SKILL.name}"

    sec_5 = re.search(r"## 5\. 阴性结果四维反事实分诊检查表.*$", redlines_cli, flags=re.DOTALL)
    assert sec_5 is not None
    sec_5_text = sec_5.group(0)
    for token in (
        "串行单最优选",
        "后验动态重规划",
        "1` 个方向",
        "并发盲铺",
        "照旧清单连跑",
        "同一维度内仅微调多组学习率或更换多个随机种子仅计 `1` 个方向",
        "同维调学习率/换种子合并计 1 行",
        "单最优互异方向",
    ):
        assert token in sec_5_text, f"Missing '{token}' in redlines_and_cli_guide.md §5"


def test_redline_audit_and_colab_cache_two_pronged_and_f01_boundary():
    redline_skill = REDLINE_SKILL.read_text(encoding="utf-8")
    redlines_cli = REDLINES_CLI_DOC.read_text(encoding="utf-8")
    gpu_cache = GPU_CACHE_DOC.read_text(encoding="utf-8")

    for token in ("每方向完结（无论成败）", "兵分两路", "双路规划栏（深挖科学问题 vs 新试错方向）"):
        assert token in redline_skill, f"Missing '{token}' in {REDLINE_SKILL.name}"

    sec_5 = re.search(r"## 5\. 阴性结果四维反事实分诊检查表.*$", redlines_cli, flags=re.DOTALL)
    assert sec_5 is not None
    sec_5_text = sec_5.group(0)
    for token in ("完一方向无论成败必兵分两路", "双路规划栏", "深挖科学问题路", "开辟新试错路"):
        assert token in sec_5_text, f"Missing '{token}' in redlines_and_cli_guide.md §5"

    assert "多方案并行快测" not in gpu_cache
    assert "拒绝无意义串行排队" not in gpu_cache
    assert "严禁跨方向同卡并发" in gpu_cache
    assert "已锁定单一当前路线内部" in gpu_cache
