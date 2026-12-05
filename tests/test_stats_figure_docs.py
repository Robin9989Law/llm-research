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
        COLAB_SKILL,
        GPU_CACHE_DOC,
        SESSION_LIFECYCLE_DOC,
        HANDOFF_PATH,
    ):
        content = path.read_text(encoding="utf-8")
        for forbidden in FORBIDDEN_BLOAT:
            assert forbidden not in content, f"Forbidden bloat '{forbidden}' found in {path}"
