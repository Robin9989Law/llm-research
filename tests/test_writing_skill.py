"""Tests for skills/paper-writing-and-polishing (Phase 1D)."""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = REPO_ROOT / "skills" / "paper-writing-and-polishing"
SKILL_PATH = SKILL_DIR / "SKILL.md"
SECTION_TONE_PATH = SKILL_DIR / "references" / "section_and_tone.md"
SUBMISSION_LAYOUT_PATH = SKILL_DIR / "references" / "submission_and_layout.md"


def _read(path: Path) -> str:
    assert path.is_file(), f"Missing expected file: {path}"
    return path.read_text(encoding="utf-8")


def _parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    lines = text.splitlines()
    assert len(lines) >= 3 and lines[0].strip() == "---", "SKILL.md must start with YAML frontmatter ---"
    end_idx = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    assert end_idx is not None, "SKILL.md frontmatter closing --- not found"

    fm_lines = lines[1:end_idx]
    body = "\n".join(lines[end_idx + 1 :])

    data: dict[str, str] = {}
    current_key: str | None = None
    buf: list[str] = []
    for line in fm_lines:
        if re.match(r"^[A-Za-z0-9_-]+:", line):
            if current_key is not None:
                data[current_key] = " ".join(buf).strip()
            key, val = line.split(":", 1)
            current_key = key.strip()
            val_s = val.strip()
            buf = [] if val_s in (">-", "|", ">", "|-") else [val_s.strip('"').strip("'")]
        elif current_key is not None and (line.startswith(" ") or line.startswith("\t")):
            buf.append(line.strip())
    if current_key is not None:
        data[current_key] = " ".join(buf).strip()
    return data, body


# ---------------------------------------------------------------------------
# 1. SKILL.md frontmatter, line budget, and description length budget
# ---------------------------------------------------------------------------


def test_skill_frontmatter_line_count_and_description_budget():
    text = _read(SKILL_PATH)
    lines = text.splitlines()
    assert len(lines) <= 180, f"SKILL.md exceeded 180 lines: {len(lines)}"

    fm, _ = _parse_frontmatter(text)
    assert fm.get("name") == "paper-writing-and-polishing"
    desc = fm.get("description", "")
    assert desc, "Frontmatter description must not be empty"

    cjk_chars = len(re.findall(r"[\u4e00-\u9fff]", desc))
    total_chars = len(desc)
    en_words = len(re.findall(r"[A-Za-z0-9_.-]+", desc))
    # Must satisfy <= 150 ZH chars (when Chinese-led) or <= 60 EN words (when English-led)
    if cjk_chars > 0:
        assert total_chars <= 150, f"ZH description exceeded 150 chars ({total_chars}): {desc}"
    else:
        assert en_words <= 60, f"EN description exceeded 60 words ({en_words}): {desc}"


# ---------------------------------------------------------------------------
# 2. Stage gate, hard redlines, and placeholder gates
# ---------------------------------------------------------------------------


def test_stage_activation_gate_and_plain_zh_boundary():
    skill = _read(SKILL_PATH)
    assert "Stage Gate" in skill or "阶段激活" in skill
    assert ".tex" in skill
    assert "rules/AGENTS.md" in skill
    assert "大白话" in skill
    # Progressive disclosure pointers to both reference files
    assert "references/section_and_tone.md" in skill
    assert "references/submission_and_layout.md" in skill


def test_comparable_tost_guard_and_placeholder_gates():
    skill = _read(SKILL_PATH)
    section_tone = _read(SECTION_TONE_PATH)
    submission = _read(SUBMISSION_LAYOUT_PATH)

    for doc in (skill, section_tone):
        assert "comparable" in doc
        assert "TOST" in doc
        assert "non-inferiority" in doc or "非劣效" in doc

    assert "AUTHOR_INPUT_NEEDED" in skill
    assert "Evidence needed" in skill
    assert "AUTHOR_INPUT_NEEDED" in submission


# ---------------------------------------------------------------------------
# 3. Distilled methodology in section_and_tone.md
# ---------------------------------------------------------------------------


def test_section_and_tone_distilled_elements():
    skill = _read(SKILL_PATH)
    section_tone = _read(SECTION_TONE_PATH)

    # Terminology ledger & 6-step macro-to-micro workflow
    assert "术语台账" in skill or "Terminology Ledger" in skill
    assert "六步" in skill

    # 8-type Results trimming without hiding failures in appendix
    for cls_name in (
        "core_discovery",
        "necessary_support",
        "qualification",
        "robustness",
        "heterogeneity",
        "provenance_detail",
        "alternative_inference",
        "edge_case",
    ):
        assert cls_name in section_tone, f"Missing Results class {cls_name} in section_and_tone.md"
    assert "藏" in section_tone and "附录" in section_tone

    # EN-from-ZH 6-element restructuring
    for elem in ("Claim", "Evidence", "Condition", "Comparison", "Implication", "Limitation"):
        assert elem in section_tone

    # Modal verb calibration, anti-AI-slop, and 5-step Limitations chain
    for verb in ("shows", "demonstrates", "suggests", "indicates", "may", "could"):
        assert verb in section_tone
    assert "delve into" in section_tone and "unprecedented" in section_tone
    assert "5 步" in section_tone or "五步" in section_tone
    assert "Resolving test" in section_tone or "消除该不确定性" in section_tone


# ---------------------------------------------------------------------------
# 4. Data/Code Availability, LaTeX triage, submission checklist, audit_paper.py
# ---------------------------------------------------------------------------


def test_submission_data_code_availability_and_latex_triage():
    skill = _read(SKILL_PATH)
    submission = _read(SUBMISSION_LAYOUT_PATH)

    # Data & Code Availability rules forbidding "available upon request"
    assert "available upon request" in submission
    assert "Data availability" in submission and "Code availability" in submission
    assert "DOI" in submission

    # First-submission readiness & checklist
    for status in ("ready", "ready_with_author_checks", "blocked"):
        assert status in skill and status in submission
    assert "Cover Letter" in submission

    # LaTeX compile log triage
    assert "Float too large" in submission
    assert "Overfull" in submission
    assert "Reference ... undefined" in submission or "undefined" in submission
    assert "sidewaysfigure" in submission

    # audit_paper.py subcommands
    for doc in (skill, submission):
        assert "audit_paper.py" in doc
        assert "consistency-sweep" in doc
        assert "tex-sync" in doc
        assert "bib-check" in doc
        assert "claim-hygiene" in doc


# ---------------------------------------------------------------------------
# 5. Exclusion & hygiene checks (no spam, nat-comms-2025, CV/NeRF bloat, etc.)
# ---------------------------------------------------------------------------


def test_no_forbidden_corpus_spam_cv_bloat_or_forced_british_spelling():
    forbidden_exact = [
        "nat-comms-2025",
        "natureskills.cn",
        "apiciyuan.top",
        "mp.weixin.qq.com",
        "utm_source",
        "知识星球",
        "微信扫码",
        "Instant-NGP",
        "Neural Body",
        "use British spelling by default",
        "默认使用英式拼写",
        "assets/figures4papers",
        "assets/chart-atlas",
    ]
    forbidden_regex = [
        r"\bNeRF\b",
        r"\bR[1-3]\b",
        r"\bQ[1-6]\b",
        r"\bL[123]\b",
        r"\bF[1-4]\b",
    ]

    for path in (SKILL_PATH, SECTION_TONE_PATH, SUBMISSION_LAYOUT_PATH):
        text = _read(path)
        lowered = text.lower()
        for token in forbidden_exact:
            assert token.lower() not in lowered, f"Forbidden token {token!r} found in {path.name}"
        for pat in forbidden_regex:
            assert not re.search(pat, text), f"Forbidden pattern {pat!r} found in {path.name}"


# ---------------------------------------------------------------------------
# 6. Six-section structure & 5-figure (Fig. 1 mechanism diagram) spec
# ---------------------------------------------------------------------------


def test_six_section_manuscript_and_five_figure_spec():
    skill = _read(SKILL_PATH)
    section_tone = _read(SECTION_TONE_PATH)
    fig_guide = _read(REPO_ROOT / "skills" / "experiment-redline-audit" / "references" / "figure_and_reporting_stats.md")

    assert len(skill.splitlines()) <= 100
    fm_match = re.match(r"^---\n(.*?)\n---\n(.*)", skill, flags=re.DOTALL)
    assert fm_match is not None
    assert len(fm_match.group(2).encode("utf-8")) <= 8500

    for doc in (skill, section_tone):
        for sec in (
            "1. Introduction",
            "2. Related works",
            "3. Methodology",
            "4. Experiment results",
            "5. Discussion",
            "6. Conclusion",
        ):
            assert sec in doc, f"Missing section {sec!r}"
        assert "纯段落" in doc
        assert "严禁编号列表与项目符号" in doc
        assert "三七开" in doc
        assert "30%" in doc and "70%" in doc
        assert "Limitations" in doc and "Future works" in doc
        assert "5` 张图" in doc
        assert "Fig. 1" in doc and "全文机制图" in doc

    assert "5` 张图" in fig_guide
    assert "Fig. 1" in fig_guide and "全文机制图" in fig_guide
