"""Tests for rules/AGENTS.md constraints and plain-Chinese research-novelty-and-framing-audit."""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
RULES_PATH = REPO_ROOT / "rules" / "AGENTS.md"
GLOBAL_RULE_PATH = REPO_ROOT / "global-rules" / "epistemic-discipline.md"
NOVELTY_SKILL_PATH = REPO_ROOT / "skills" / "research-novelty-and-framing-audit" / "SKILL.md"
AUDIT_TEMPLATES_PATH = (
    REPO_ROOT / "skills" / "research-novelty-and-framing-audit" / "references" / "audit_templates.md"
)


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# 1. rules/AGENTS.md budget, plain-Chinese hygiene, language & core guardrails
# ---------------------------------------------------------------------------


def test_rules_agents_byte_budget():
    raw = RULES_PATH.read_bytes()
    assert len(raw) <= 10240, f"rules/AGENTS.md exceeded 10240 bytes: {len(raw)}"
    assert RULES_PATH.stat().st_size == len(raw)


def test_no_cryptic_iph_jargon_codes_anywhere():
    """Ensure rules/AGENTS.md, SKILL.md, and audit_templates.md are free of cryptic IPH codes."""
    forbidden_exact = [
        "POSTHOC_LABEL",
        "SCHEMA_EXTENSION",
        "RENAME",
        "K->U->Δ",
        "K→U→Δ",
        "K → U → Δ",
        "Route × Form",
        "S0-SCREEN",
        "ONE_MAIN_M",
        "THREE_ORGANIC_A_B_C",
        "PREPRINT THREAT",
    ]
    forbidden_patterns = [
        r"\bL[123]\b",
        r"\bQ[1-6]\b",
        r"\bR[1-3]\b",
        r"\bF[1-4]\b",
        r"\bN0-[1-4]C?\b",
    ]

    for path in (RULES_PATH, NOVELTY_SKILL_PATH, AUDIT_TEMPLATES_PATH):
        text = _read(path)
        for token in forbidden_exact:
            assert token not in text, f"Cryptic IPH jargon '{token}' found in {path.name}"
        for pattern in forbidden_patterns:
            assert not re.search(pattern, text), f"Cryptic IPH code pattern {pattern} found in {path.name}"


def test_rules_agents_working_language_and_core_guardrails():
    text = _read(RULES_PATH)
    # Default working language & plain-speech throughout until final paper writing
    assert "简体中文" in text
    assert "跨会话消息" in text
    assert "评审报告" in text
    assert "用户汇报" in text
    assert "通俗易懂的大白话" in text
    assert "正式论文稿件" in text and ".tex" in text and "学术术语" in text

    # Novelty/framing guardrails in plain Chinese
    assert "研究纲领" in text and "微观领域" in text and "可证伪命题" in text
    assert "代偿" in text
    assert "机制边界" in text
    assert "阴性拒稿" in text and "阳性立项" in text and "同等严密" in text
    assert "主动证伪" in text

    # Experiment guardrails in plain Chinese
    assert "非零干扰项" in text
    assert "撤除前提" in text and "反例证人" in text
    assert "探索期具体数值" in text
    assert "定理级措辞" in text


# ---------------------------------------------------------------------------
# 2. research-novelty-and-framing-audit SKILL.md & audit_templates.md (plain Chinese)
# ---------------------------------------------------------------------------


def test_novelty_skill_and_templates_three_layers_and_route_form_in_plain_chinese():
    skill = _read(NOVELTY_SKILL_PATH)
    templates = _read(AUDIT_TEMPLATES_PATH)

    for doc in (skill, templates):
        # Three layers & non-compensation
        assert "研究大方向" in doc
        assert "具体小问题" in doc
        assert "核心待验证命题" in doc
        assert "已知条件 → 未解决瓶颈 → 我的核心改进" in doc
        assert "互不代偿" in doc or "不能代偿" in doc

        # Deliverable types
        assert "期刊/会议论文" in doc and "单一核心贡献" in doc
        assert "博士学位论文" in doc and "三个有机" in doc

        # Route x Form in plain Chinese + domain-swap anti-triviality
        for term in ("填补空白", "纵深突破", "新问题落地", "新理论", "成熟理论迁移", "新算法", "算法深化"):
            assert term in doc
        assert "领域词回代" in doc

        # Zero-numeric pre-pilot screen
        assert "立项前零数值初筛" in doc

    assert "experiment-redline-audit" in skill
    assert "零数值" in skill


def test_novelty_skill_and_templates_reading_depth_caliber_and_retraction():
    skill = _read(NOVELTY_SKILL_PATH)
    templates = _read(AUDIT_TEMPLATES_PATH)

    for doc in (skill, templates):
        assert "危险撞车论文表" in doc
        assert "结果口径核对表" in doc
        assert "撤稿" in doc and "勘误" in doc
        assert "预印本" in doc and "正式发表" in doc
        assert "先证据" in doc and "再推理" in doc and "后结论" in doc

    # 3-column dangerous-neighbor table headers
    assert "对手实际做到了哪一步" in templates
    assert "他已经把哪种浅层想法堵死了" in templates
    assert "吸收它之后露出了什么更深的问题" in templates

    # 4-column result-caliber table headers
    assert "正式定义" in templates
    assert "实际实验条件" in templates
    assert "对比基线与分母" in templates
    assert "原表重算 vs 作者摘要" in templates


def test_novelty_skill_and_templates_six_boundary_questions_wiring_kill_and_drop_parity():
    skill = _read(NOVELTY_SKILL_PATH)
    templates = _read(AUDIT_TEMPLATES_PATH)

    for doc in (skill, templates):
        # 6 boundary probes in plain Chinese
        assert "6 个边界问题" in doc
        for probe in ("隐含前提", "覆盖范围", "逆命题失效点", "极端退化情况", "核心引理极限", "本质限制"):
            assert probe in doc

        # Falsification ledger & 3 plain-Chinese wiring kills with whole-mapping separation
        assert "证伪优先台账" in doc or "主动证伪台账" in doc
        assert "事后贴标签" in doc
        assert "仅扩字段格式" in doc
        assert "换个名字重包装" in doc
        assert "整体输入输出映射" in doc

        # Negative terminal parity
        assert "彻底否决" in doc and "同等严密" in doc
        assert "直接覆盖" in doc and "机械推导" in doc


def test_novelty_audit_scope_hygiene_and_no_state_machine_bloat():
    skill = _read(NOVELTY_SKILL_PATH)
    templates = _read(AUDIT_TEMPLATES_PATH)

    # No post-run 5-dim disclosure table (only planned scope / out-of-scope belongs here)
    assert "| `model_family`" not in skill and "| `model_family`" not in templates
    assert "计划内范围与排除边界" in templates

    # No bureaucratic JSON state machine / iph CLI bloat
    for doc in (skill, templates):
        assert "iph advance" not in doc
        assert "workflow_state.json" not in doc
        assert ".workflow_stop.lock" not in doc


def test_global_rule_and_agents_anti_overgeneralization_triage_and_fact_fields():
    global_rule = _read(GLOBAL_RULE_PATH)
    rules_text = _read(RULES_PATH)

    # global-rules/epistemic-discipline.md budget & 4 hard guardrails
    assert len(GLOBAL_RULE_PATH.read_bytes()) <= 2200
    for token in (
        "会话 ID",
        "commit SHA",
        "模型名称",
        "文件实测数值",
        "原件",
        "[具体实现/超参/规模]",
        "普遍规律/信息论死结/天然壁垒/必然瓶颈",
        "可修工程假阴性",
        "全线冻结/换新题",
        "已观测事实 / 待排工程假阴性 / 缺失对照",
    ):
        assert token in global_rule, f"Missing '{token}' in global-rules/epistemic-discipline.md"

    # rules/AGENTS.md symmetric negative scoping, counterfactual triage gate & fact-field verification
    assert len(RULES_PATH.read_bytes()) <= 10240
    for token in (
        "负向结论对称限域",
        "[实现/超参/规模]",
        "冻结/换题前置反事实分诊闸",
        "层位、容量、对齐目标、优化配方",
        "已观测事实 / 待排工程假阴性 / 缺失对照",
        "本质不可行",
        "全线冻结/换新题",
        "会话 ID",
        "commit SHA",
        "模型名",
        "文件实测数值",
    ):
        assert token in rules_text, f"Missing '{token}' in rules/AGENTS.md"


def test_novelty_skill_counterfactual_triage_before_freeze_or_pivot():
    skill = _read(NOVELTY_SKILL_PATH)
    assert "### 2.1b" in skill
    assert "## 第三步" in skill
    assert "## 第四步" in skill
    for token in (
        "experiment-redline-audit",
        "层位/容量/对齐目标/优化配方",
        "已观测事实 / 待排工程假阴性 / 缺失对照",
        "全线冻结 / 换新题",
        "天然壁垒 / 信息论死结",
        "[实现/超参/规模]",
    ):
        assert token in skill, f"Missing '{token}' in research-novelty-and-framing-audit/SKILL.md"


def test_strong_negative_five_to_six_directional_exploration_gate():
    global_rule = _read(GLOBAL_RULE_PATH)
    rules_text = _read(RULES_PATH)
    novelty_skill = _read(NOVELTY_SKILL_PATH)

    # Slice item 7 in global-rules/epistemic-discipline.md
    m_global = re.search(r"7\.\s+\*\*.*$", global_rule, flags=re.MULTILINE | re.DOTALL)
    assert m_global is not None
    global_item7 = m_global.group(0)
    for token in ("5–6", "互异方向", "5` 个独立方向", "可修工程假阴性", "不足 `5` 个方向", "窄设定局部观测", "下一互异方向"):
        assert token in global_item7, f"Missing '{token}' in global rule item 7"

    # Slice item 8 in rules/AGENTS.md (F-01 base-task switch vs methodology freeze/pivot)
    m_rule8 = re.search(r"8\.\s+\*\*.*?(?=\n- |\Z)", rules_text, flags=re.MULTILINE | re.DOTALL)
    assert m_rule8 is not None
    rule8 = m_rule8.group(0)
    for token in (
        "5–6",
        "互异方向性探索失败",
        "5` 个独立方向",
        "< 5",
        "[底座/任务]",
        "doc_headroom < 10 pp",
        "方法论失败定性",
        "窄设定局部观测",
        "下一互异方向探索",
    ):
        assert token in rule8, f"Missing '{token}' in rules/AGENTS.md item 8"

    # Slice ### 2.1b and ## 第三步 in research-novelty-and-framing-audit/SKILL.md (concise gate + SSOT pointers)
    m_21b = re.search(r"### 2\.1b.*?(?=### 2\.2|\Z)", novelty_skill, flags=re.DOTALL)
    m_step3 = re.search(r"## 第三步.*?(?=## 第四步|\Z)", novelty_skill, flags=re.DOTALL)
    assert m_21b is not None and m_step3 is not None
    for sec_name, sec in (("2.1b", m_21b.group(0)), ("第三步", m_step3.group(0))):
        assert "5–6" in sec and "互异方向" in sec, sec_name
        assert "1–4 个方向" in sec, sec_name
        assert "rules/AGENTS.md" in sec and "experiment-redline-audit" in sec and "§5" in sec, sec_name
    assert "否决整套方法论" in m_step3.group(0)
    assert "天然壁垒 / 信息论死结" in m_21b.group(0)


def test_sequential_single_best_route_posterior_replan_and_anti_gaming():
    global_rule = _read(GLOBAL_RULE_PATH)
    rules_text = _read(RULES_PATH)
    novelty_skill = _read(NOVELTY_SKILL_PATH)

    m_global = re.search(r"7\.\s+\*\*.*$", global_rule, flags=re.MULTILINE | re.DOTALL)
    assert m_global is not None
    global_item7 = m_global.group(0)
    for token in ("串行单最优选", "后验重规划", "1` 个方向", "并发盲铺", "照旧表硬跑"):
        assert token in global_item7, f"Missing '{token}' in global rule item 7"

    m_rule8 = re.search(r"8\.\s+\*\*.*?(?=\n- |\Z)", rules_text, flags=re.MULTILINE | re.DOTALL)
    assert m_rule8 is not None
    rule8 = m_rule8.group(0)
    for token in ("串行单最优选", "后验动态重规划", "1` 条路线", "并行盲铺", "照旧表跑满"):
        assert token in rule8, f"Missing '{token}' in rules/AGENTS.md item 8"

    m_21b = re.search(r"### 2\.1b.*?(?=### 2\.2|\Z)", novelty_skill, flags=re.DOTALL)
    m_step3 = re.search(r"## 第三步.*?(?=## 第四步|\Z)", novelty_skill, flags=re.DOTALL)
    assert m_21b is not None and m_step3 is not None
    for sec_name, sec in (("2.1b", m_21b.group(0)), ("第三步", m_step3.group(0))):
        for token in ("串行", "后验", "rules/AGENTS.md", "experiment-redline-audit"):
            assert token in sec, f"Missing '{token}' in novelty {sec_name}"
    assert "1` 条路线" in m_step3.group(0)


def test_post_route_two_pronged_deep_dive_and_new_trial_across_rules_and_novelty():
    global_rule = _read(GLOBAL_RULE_PATH)
    rules_text = _read(RULES_PATH)
    novelty_skill = _read(NOVELTY_SKILL_PATH)

    assert len(GLOBAL_RULE_PATH.read_bytes()) <= 2150

    m_global = re.search(r"7\.\s+\*\*.*$", global_rule, flags=re.MULTILINE | re.DOTALL)
    assert m_global is not None
    for token in ("无论成败", "兵分两路", "深挖科学问题", "开辟新试错路", "最有把握的 `1` 个方向"):
        assert token in m_global.group(0), f"Missing '{token}' in global rule item 7"

    m_rule8 = re.search(r"8\.\s+\*\*.*?(?=\n- |\Z)", rules_text, flags=re.MULTILINE | re.DOTALL)
    assert m_rule8 is not None
    for token in ("无论成败", "兵分两路", "深挖凝练最有创新价值的科学问题", "开辟新试错方向"):
        assert token in m_rule8.group(0), f"Missing '{token}' in rules/AGENTS.md item 8"

    m_21b = re.search(r"### 2\.1b.*?(?=### 2\.2|\Z)", novelty_skill, flags=re.DOTALL)
    m_step3 = re.search(r"## 第三步.*?(?=## 第四步|\Z)", novelty_skill, flags=re.DOTALL)
    assert m_21b is not None and m_step3 is not None
    for sec_name, sec in (("2.1b", m_21b.group(0)), ("第三步", m_step3.group(0))):
        for token in ("无论成败", "兵分两路", "rules/AGENTS.md", "experiment-redline-audit"):
            assert token in sec, f"Missing '{token}' in novelty {sec_name}"
