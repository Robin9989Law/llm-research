"""Self-tests for multi-session-research-ops protocol invariants and templates."""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILL_PATH = REPO_ROOT / "skills" / "multi-session-research-ops" / "SKILL.md"
SESSION_LIFECYCLE_PATH = (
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
COLAB_SKILL_PATH = REPO_ROOT / "skills" / "colab-gpu-experiment-ops" / "SKILL.md"
GPU_CACHE_PATH = (
    REPO_ROOT
    / "skills"
    / "colab-gpu-experiment-ops"
    / "references"
    / "gpu_idle_and_shared_cache.md"
)
REDLINE_SKILL_PATH = REPO_ROOT / "skills" / "experiment-redline-audit" / "SKILL.md"
PREFLIGHT_CHECKLIST_PATH = (
    REPO_ROOT
    / "skills"
    / "experiment-redline-audit"
    / "references"
    / "builder_preflight_checklist.md"
)
REDLINES_CLI_PATH = (
    REPO_ROOT
    / "skills"
    / "experiment-redline-audit"
    / "references"
    / "redlines_and_cli_guide.md"
)
NOVELTY_SKILL_PATH = REPO_ROOT / "skills" / "research-novelty-and-framing-audit" / "SKILL.md"
WRITING_SKILL_PATH = REPO_ROOT / "skills" / "paper-writing-and-polishing" / "SKILL.md"
MOCK_REVIEW_SKILL_PATH = REPO_ROOT / "skills" / "mock-review-and-rebuttal" / "SKILL.md"
RULES_PATH = REPO_ROOT / "rules" / "AGENTS.md"


def _extract_section(text: str, heading_prefix: str) -> str:
    pattern = re.compile(
        rf"^## {re.escape(heading_prefix)}.*?(?=^## |\Z)",
        flags=re.MULTILINE | re.DOTALL,
    )
    match = pattern.search(text)
    assert match is not None, f"Missing section starting with '## {heading_prefix}'"
    return match.group(0)


def test_handoff_templates_fence_invariants():
    text = HANDOFF_PATH.read_text(encoding="utf-8")
    bash_blocks = re.findall(r"```bash\n(.*?)\n```", text, flags=re.DOTALL)
    assert len(bash_blocks) == 3

    python_fences = re.findall(r"```python\n(.*?)\n```", text, flags=re.DOTALL)
    assert len(python_fences) == 0

    py_snippets: list[str] = []
    for block in bash_blocks:
        py_snippets.extend(re.findall(r"python3 -c '\n(.*?)\n'", block, flags=re.DOTALL))
    assert len(py_snippets) == 4


def test_handoff_templates_section_e_substantive_signoff():
    text = HANDOFF_PATH.read_text(encoding="utf-8")
    sec_e = _extract_section(text, "(e)")

    assert "```bash" not in sec_e
    assert "```python" not in sec_e
    text_blocks = re.findall(r"```text\n(.*?)\n```", sec_e, flags=re.DOTALL)
    assert len(text_blocks) == 1
    body = text_blocks[0]

    for gate_tag in (
        "GO_PLAN",
        "GO_SMOKE",
        "GO_FULL",
        "GO_CLOSEOUT",
        "CONDITIONAL",
        "STOP & FIX",
    ):
        assert gate_tag in body

    # 4 substantive sign-off questions + Stage-0 adaptation
    assert "Q1" in body and "数据与产物真实性" in body
    assert "Stage-0" in body and "前置输入与问题边界核对" in body
    assert "Q2" in body and "基线执行与参数等价性" in body
    assert "基线公平性与预算核对" in body
    assert "Q3" in body and "EXACT" in body and "NARROWER" in body
    assert "Q4" in body and ">= 1" in body and "file:line" in body and "SHA-256" in body

    # Scope Lock & User Ruling & artifact immutability & plain-language rule
    assert "通俗直白的简体中文大白话" in body
    assert "正式论文" in body
    assert "origin=missed_p0" in body
    assert "Non-Blocking Note" in body
    assert "user_quote" in body
    assert "scope_locked" in body
    assert "required_claim_disclosure" in body
    assert "*_response.md" in body


def test_handoff_templates_section_f_deadlock_and_user_ruling():
    text = HANDOFF_PATH.read_text(encoding="utf-8")
    sec_f = _extract_section(text, "(f)")

    assert "```bash" not in sec_f
    assert "```python" not in sec_f
    text_blocks = re.findall(r"```text\n(.*?)\n```", sec_f, flags=re.DOTALL)
    assert len(text_blocks) == 1
    body = text_blocks[0]

    assert "Finding ID" in body
    assert "2" in body and "STOP & FIX" in body
    assert "FROZEN" in body and "HOLD" in body

    # 4 mandatory Disagreement Sheet fields
    for field in ("核心分歧", "双方证据与复现输出", "影响边界", "三选一收口路径"):
        assert field in body
    assert "0-compute" in body
    assert "CONDITIONAL (NARROWER)" in body
    assert "User Ruling" in body

    # User Ruling integrity guardrails
    assert "user_quote" in body
    assert "继续推进" in body and "尽快" in body
    assert "scope_locked" in body
    assert "required_claim_disclosure" in body
    for redline in (
        "data leakage",
        "fabricated/altered metrics",
        "invalid statistical口径",
        "undisclosed truncation or limitations",
    ):
        assert redline in body


def test_skill_md_preserves_models_and_enforces_phase1d_rules():
    skill_text = SKILL_PATH.read_text(encoding="utf-8")
    lifecycle_text = SESSION_LIFECYCLE_PATH.read_text(encoding="utf-8")
    rules_text = RULES_PATH.read_text(encoding="utf-8")

    # Preserved model & dispatch invariants
    assert "gemini-4-hydrogen-high" in skill_text
    assert "Hydrogen High" in skill_text
    assert "gemini-4-neon-high" in skill_text
    assert "Neon High" in skill_text
    assert "优先级并行子智能体派发" in skill_text
    assert "P0" in skill_text and "P1" in skill_text and "P2" in skill_text

    # Single source of truth: working language & plain-language rule in rules/AGENTS.md, linked from SKILL.md
    assert "rules/AGENTS.md" in skill_text
    assert "references/session_lifecycle_ops.md" in skill_text
    assert "简体中文" in rules_text
    assert "通俗易懂的大白话" in rules_text
    assert "正式论文稿件" in rules_text and ".tex" in rules_text and "学术术语" in rules_text
    assert "简体中文" in skill_text and "大白话" in skill_text
    assert "reviews/*.md" in skill_text
    assert "严格只读" in skill_text
    assert "*_response.md" in skill_text

    # 4-question substantive sign-off gate
    for marker in ("Q1", "Q2", "Q3", "Q4", "EXACT", "NARROWER", "file:line", "SHA-256"):
        assert marker in skill_text
    assert "GO_PLAN" in skill_text
    assert "GO_SMOKE" in skill_text
    assert "GO_FULL" in skill_text
    assert "GO_CLOSEOUT" in skill_text

    # Scope Lock & 2-round Deadlock Breaker & User Ruling guardrails (core in SKILL.md, full expansion in session_lifecycle_ops.md)
    assert "origin=missed_p0" in skill_text
    assert "Non-Blocking Note" in skill_text
    assert "git diff" in skill_text
    assert "Finding ID" in skill_text
    assert "连续 2 轮 `STOP & FIX`" in skill_text
    assert "分歧对照单" in skill_text
    assert "user_quote" in skill_text
    for field in ("核心分歧", "双方证据与复现输出", "影响边界", "三选一收口路径"):
        assert field in lifecycle_text
    # Main Coordinator stays lightweight (message routing/scheduling; real work delegated to subagents)
    assert "保持主上下文极轻" in skill_text
    assert "专职收发 `send_message`" in skill_text
    assert "严禁在主上下文直接干重活" in skill_text
    # One-click full session rotation handoff protocol
    assert "更换所有会话" in skill_text
    assert "先新后旧" in skill_text
    handoff_text = HANDOFF_PATH.read_text(encoding="utf-8")
    assert "[SESSION ROTATION HANDOFF]" in handoff_text
    assert "*/25" in handoff_text
    assert "scope_locked" in lifecycle_text
    assert "required_claim_disclosure" in lifecycle_text
    assert "继续推进" in lifecycle_text and "尽快" in lifecycle_text
    for redline in (
        "data leakage",
        "fabricated/altered metrics",
        "invalid statistical口径",
        "undisclosed truncation or limitations",
    ):
        assert redline in skill_text
        assert redline in lifecycle_text


def test_safe_review_window_gpu_prep_rules():
    skill_text = SKILL_PATH.read_text(encoding="utf-8")
    sec_2 = _extract_section(skill_text, "2.")
    sec_4 = _extract_section(skill_text, "4.")

    # multi-session-research-ops/SKILL.md (Section 2 & Section 4 link to gpu_idle_and_shared_cache.md)
    for sec in (sec_2, sec_4):
        assert "评审等待期防显卡空转" in sec
        assert "GO_SMOKE" in sec and "GO_FULL" in sec
        assert "40GB" in sec and "A100" in sec

    assert "gpu_idle_and_shared_cache.md" in sec_2
    for marker in (
        "0.88 * VRAM",
        "HOLDOUT_CONTAMINATION",
        "STOP & FIX",
        "GO`-locked",
    ):
        assert marker in sec_2

    # handoff_templates.md (State 2 under (c))
    handoff_text = HANDOFF_PATH.read_text(encoding="utf-8")
    sec_c = _extract_section(handoff_text, "(c)")
    assert "```bash" not in sec_c
    assert "```python" not in sec_c
    assert "0-GPU Pre-Sync & Safe Review-Window GPU Prep" in sec_c
    assert "Safe GPU-Prep" in sec_c
    assert "评审等待期防显卡空转" in sec_c
    assert "0.88 * VRAM" in sec_c
    assert "HOLDOUT_CONTAMINATION" in sec_c
    assert "STOP & FIX" in sec_c
    assert "GO`-locked" in sec_c
    assert "40GB" in sec_c and "A100" in sec_c

    # colab-gpu-experiment-ops/SKILL.md links to authoritative references/gpu_idle_and_shared_cache.md
    colab_text = COLAB_SKILL_PATH.read_text(encoding="utf-8")
    assert "references/gpu_idle_and_shared_cache.md" in colab_text
    gpu_cache_text = GPU_CACHE_PATH.read_text(encoding="utf-8")
    assert "Avoid GPU Idle During Review Waits" in gpu_cache_text
    assert "评审等待期防空转" in gpu_cache_text
    assert "0.88 * VRAM" in gpu_cache_text
    assert "Holdout" in gpu_cache_text
    assert "already-frozen" in gpu_cache_text and "GO`-locked" in gpu_cache_text
    assert "GO_SMOKE" in gpu_cache_text and "GO_FULL" in gpu_cache_text
    assert "40GB" in gpu_cache_text and "A100" in gpu_cache_text
    assert "KV-cache" in gpu_cache_text

    # [F-06] Isolated frozen-SHA directory / zero-shared-diff guard in authoritative gpu_idle_and_shared_cache.md
    for token in (
        "独立隔离目录",
        "冻结 commit SHA",
        "<commit_sha>",
        "git diff",
        "loader/util/config 零共享改动",
        "separate isolated directory",
        "frozen commit SHA",
        "zero shared loader/util/config changes",
    ):
        assert token in gpu_cache_text, token
    for token in ("separate isolated directory", "frozen commit SHA", "<commit_sha>", "git diff", "zero shared loader/util/config changes"):
        assert token in sec_c, token


def test_handoff_templates_aligned_with_gates_prep_and_plain_chinese():
    text = HANDOFF_PATH.read_text(encoding="utf-8")
    sec_0 = _extract_section(text, "(0)")
    sec_b = _extract_section(text, "(b)")
    sec_d = _extract_section(text, "(d)")

    assert "gemini-4-neon-high" in sec_0
    assert "gemini-4-hydrogen-high" in sec_0
    assert "通俗直白的简体中文大白话" in sec_0
    for gate in ("GO_PLAN", "GO_SMOKE", "GO_FULL", "GO_CLOSEOUT", "CONDITIONAL", "STOP & FIX"):
        assert gate in sec_0
        assert gate in sec_b
    assert "template (e)" in sec_0 and "template (f)" in sec_0
    assert "template `(e)`" in sec_b and "template `(f)`" in sec_b
    assert "Safe Review-Window GPU Prep" in sec_0
    assert "Safe Review-Window GPU Prep" in sec_d
    assert "template `(e)`" in sec_d
    assert "CONDITIONAL" in sec_d


def test_blind_reviewer_strict_fresh_subagent_delegation_and_notes():
    skill_text = SKILL_PATH.read_text(encoding="utf-8")
    handoff_text = HANDOFF_PATH.read_text(encoding="utf-8")

    # Blind Reviewer strict invoke_subagent delegation & no heavy inline reads/checks
    assert "严禁在盲审主上下文直接承担重度读文件、全仓检索或批量跑测" in skill_text
    assert "否则视为无效非盲审" in skill_text
    assert "全新零先验只读 `invoke_subagent`" in skill_text
    assert "严禁复用旧子智能体" in skill_text
    assert "UpdateConversation" in skill_text and '"archived": true' in skill_text
    assert "从 Step 3 调起" in skill_text and "从 Stage 2 调起" not in skill_text
    assert "重型/核心改动须先就方案文档签发 `GO_PLAN` 再写代码" in skill_text

    sec_0 = _extract_section(handoff_text, "(0)")
    sec_b = _extract_section(handoff_text, "(b)")
    sec_i = _extract_section(handoff_text, "(i)")
    required_phrase = (
        "For EVERY deliverable, spawn a fresh zero-prior read-only"
    )
    for sec_name, sec in (("(0)", sec_0), ("(b)", sec_b), ("(i)", sec_i)):
        assert required_phrase in sec, sec_name
        assert "otherwise NOT blind review" in sec, sec_name
    for sec_name, sec in (("(0)", sec_0), ("(i)", sec_i)):
        assert "MANDATORILY delegate" in sec, sec_name
        assert "if helpful" not in sec.lower(), sec_name


def test_mandatory_archive_on_new_session_across_skill_templates_and_rules():
    skill_text = SKILL_PATH.read_text(encoding="utf-8")
    lifecycle_text = SESSION_LIFECYCLE_PATH.read_text(encoding="utf-8")
    handoff_text = HANDOFF_PATH.read_text(encoding="utf-8")
    colab_text = COLAB_SKILL_PATH.read_text(encoding="utf-8")
    rules_text = RULES_PATH.read_text(encoding="utf-8")

    # SKILL.md budgets & mandatory archive rule (no soft/optional wording)
    lines = skill_text.splitlines()
    assert len(lines) <= 180, f"multi-session SKILL.md exceeded 180 lines: {len(lines)}"
    fm_match = re.match(r"^---\n(.*?)\n---", skill_text, flags=re.DOTALL)
    assert fm_match is not None
    desc_match = re.search(r"description:\s*>-\s*\n((?:\s+.*\n?)+)", fm_match.group(1))
    assert desc_match is not None
    desc = " ".join(line.strip() for line in desc_match.group(1).splitlines())
    assert len(desc) <= 150, f"description exceeded 150 chars: {len(desc)}"

    assert "UpdateConversation" in skill_text and '"archived": true' in skill_text
    assert "DeleteConversation" in skill_text
    assert "可通过 `UpdateConversation`" not in skill_text
    assert "可安全关闭/归档" not in skill_text

    # Authoritative archive workflow in session_lifecycle_ops.md
    assert "必须立即调用 `UpdateConversation` 设置 `\"archived\": true`" in lifecycle_text
    assert "严禁把退役老对话继续留在活跃列表" in lifecycle_text
    assert "DeleteConversation" in lifecycle_text

    # handoff_templates.md (0) & (i) mandatory archive blocks
    sec_0 = _extract_section(handoff_text, "(0)")
    sec_i = _extract_section(handoff_text, "(i)")
    for sec_name, sec in (("(0)", sec_0), ("(i)", sec_i)):
        assert "[MANDATORY ARCHIVE ON NEW SESSION]" in sec, sec_name
        assert "UpdateConversation" in sec, sec_name
        assert '"archived": true' in sec, sec_name
        assert "DeleteConversation" in sec, sec_name
    assert "NEVER leave retired sessions unarchived" in sec_i
    assert "NEVER call `DeleteConversation`" in sec_i

    # colab-gpu-experiment-ops/SKILL.md alignment
    assert "UpdateConversation" in colab_text and '"archived": true' in colab_text
    assert "DeleteConversation" in colab_text
    assert "归档对应老会话" in colab_text

    # rules/AGENTS.md permanent authoritative rule
    assert "UpdateConversation" in rules_text
    assert '"archived": true' in rules_text
    assert "归档老会话" in rules_text
    assert "禁留未归档旧会话" in rules_text
    assert "DeleteConversation" in rules_text


def test_colab_per_unit_pullback_and_pre_eviction_drain_rules():
    colab_text = COLAB_SKILL_PATH.read_text(encoding="utf-8")
    skill_text = SKILL_PATH.read_text(encoding="utf-8")

    # Single-unit immediate full pull-back (forbid batching multiple cells)
    for token in (
        "单格/单元完即全量拉回",
        "严禁攒多格再拉",
        "summary*.json",
        "per_item*.jsonl",
        "raw_generations*.jsonl",
        "ckpt_lora_*",
        "*.pt",
    ):
        assert token in colab_text, token

    # VM uptime tracking + 21.5-22.0h PRE_EVICTION_DRAIN
    for token in (
        "/proc/uptime",
        "vm_uptime_h",
        "PRE_EVICTION_DRAIN",
        "21.5",
        "22.0",
        "23.0h",
        "pruned",
    ):
        assert token in colab_text, token

    # Concise alignment in multi-session-research-ops/SKILL.md
    assert "单格完成即全量回拉（禁攒多格）" in skill_text
    assert "21.5–22h" in skill_text
    assert "PRE_EVICTION_DRAIN" in skill_text


def test_four_lane_routing_shared_cache_guardrails_and_budgets():
    colab_text = COLAB_SKILL_PATH.read_text(encoding="utf-8")
    gpu_cache_text = GPU_CACHE_PATH.read_text(encoding="utf-8")
    skill_text = SKILL_PATH.read_text(encoding="utf-8")
    handoff_text = HANDOFF_PATH.read_text(encoding="utf-8")

    # [NB-02] colab-gpu-experiment-ops/SKILL.md line & description budgets
    colab_lines = colab_text.splitlines()
    assert len(colab_lines) <= 180, f"colab SKILL.md exceeded 180 lines: {len(colab_lines)}"
    fm_match = re.match(r"^---\n(.*?)\n---", colab_text, flags=re.DOTALL)
    assert fm_match is not None
    desc_match = re.search(r"description:\s*>-\s*\n((?:\s+.*\n?)+)", fm_match.group(1))
    assert desc_match is not None
    colab_desc = " ".join(line.strip() for line in desc_match.group(1).splitlines())
    assert len(colab_desc) <= 150, f"colab description exceeded 150 chars: {len(colab_desc)}"

    # Core entry guardrails in colab SKILL.md + authoritative Shared-Cache Fast Prototyping in gpu_idle_and_shared_cache.md
    for token in (
        "references/gpu_idle_and_shared_cache.md",
        "N<=32",
        "严禁碰 Holdout",
        "STOP & FIX",
        "input_fingerprint",
        "探索期具体数值严禁入冻结正文",
        "N>32",
        "GO_SMOKE",
        "GO_FULL",
        "21.5h` 启动撤离",
        "22.0h` 硬死线",
    ):
        assert token in colab_text, token

    for token in (
        "Shared-Cache Fast Prototyping",
        "N<=32",
        "严禁读取或接触 Holdout",
        "STOP & FIX",
        "input_fingerprint",
        "探索期具体数值严禁写入冻结正文",
        "N>32",
        "GO_SMOKE",
        "GO_FULL",
    ):
        assert token in gpu_cache_text, token

    # [F-01] + [F-02] multi-session-research-ops/SKILL.md 4-lane routing & role table alignment
    for token in (
        "四档车道分流",
        "探索小样本快测车道",
        "N<=32",
        "N>32",
        "HOLDOUT_CONTAMINATION",
        "STOP & FIX",
        "探索期具体数值严禁写入冻结正文",
        "仅允许按 §4 探索小样本快测车道跑非 Holdout `N<=32` 诊断，且严禁替代正式签发",
    ):
        assert token in skill_text, token

    # [F-02] + [NB-03] handoff_templates.md 4-lane brief & Step 3b drain reminder
    assert "Lane: <FAST_LOCAL | EXPLORE_SMALL_N | LIGHT_POST_CHECK | FULL_BLIND_GATE>" in handoff_text
    sec_0 = _extract_section(handoff_text, "(0)")
    assert "PRE_EVICTION_DRAIN at vm_uptime_h >= 21.5h" in sec_0
    assert "22.0h" in sec_0 and "hard deadline" in sec_0


def test_builtin_probes_self_verification_and_cross_route_retrieval():
    colab_text = COLAB_SKILL_PATH.read_text(encoding="utf-8")
    redline_text = REDLINE_SKILL_PATH.read_text(encoding="utf-8")
    checklist_text = PREFLIGHT_CHECKLIST_PATH.read_text(encoding="utf-8")
    novelty_text = NOVELTY_SKILL_PATH.read_text(encoding="utf-8")

    # colab-gpu-experiment-ops/SKILL.md: one-shot full-chain diagnostic probes
    for token in (
        "失败即定位”全链路诊断探针",
        "绝不做完一次再补探一次",
        "summary*.json",
        "分段保真探针",
        "仅用训练集拟合、在测试集只读评估",
        "退化坍塌与分项监控",
        "余弦相似度",
        "归一化熵",
        "接收端敏感度探针",
        "logits 偏移量",
    ):
        assert token in colab_text, f"Missing '{token}' in {COLAB_SKILL_PATH}"

    # experiment-redline-audit/SKILL.md core entry + authoritative 4-check self-verification in builder_preflight_checklist.md
    for token in (
        "一次带回全部失败定位信息",
        "零二轮补探原则",
        "缺关键埋点不得放行上卡",
        "测病灶必须自研自验",
        "references/builder_preflight_checklist.md",
    ):
        assert token in redline_text, f"Missing '{token}' in {REDLINE_SKILL_PATH}"

    for token in (
        "仅用训练切分拟合、评估切分只读测",
        "接收端注意力/logits 敏感度",
        "缺关键埋点不得放行上卡",
        "测病灶必须自研自验",
        "同级反例核查",
        "位置对齐",
        "底座同源",
        "Stage-0 权重哈希",
        "防捷径穿透",
        "train_subset",
        "逐例交叉证伪",
        "错配真值命中率",
    ):
        assert token in checklist_text, f"Missing '{token}' in {PREFLIGHT_CHECKLIST_PATH}"

    # research-novelty-and-framing-audit/SKILL.md (### 2.1b): cross-route literature inspiration & controlled check
    for token in (
        "### 2.1b",
        "跨路线文献灵感检索",
        "去路线化抽象问题",
        "跨 3–4 个邻近社区检索不同路线解法",
        "只借机制灵感、用自研探针验真",
        "单/少变量受控设计",
        "experiment-redline-audit",
        "反事实基线",
    ):
        assert token in novelty_text, f"Missing '{token}' in {NOVELTY_SKILL_PATH}"


def test_updated_skills_strict_line_body_bytes_and_description_budgets():
    per_skill_body_caps = {
        SKILL_PATH: 10500,
        REDLINE_SKILL_PATH: 10000,
        COLAB_SKILL_PATH: 9000,
        NOVELTY_SKILL_PATH: 8500,
        WRITING_SKILL_PATH: 8500,
        MOCK_REVIEW_SKILL_PATH: 6500,
    }
    for path, cap in per_skill_body_caps.items():
        text = path.read_text(encoding="utf-8")
        lines = text.splitlines()
        assert len(lines) <= 100, f"{path.name} exceeded 100 lines: {len(lines)}"

        fm_match = re.match(r"^---\n(.*?)\n---\n(.*)", text, flags=re.DOTALL)
        assert fm_match is not None, f"Missing frontmatter in {path}"
        fm, body = fm_match.group(1), fm_match.group(2)

        desc_match = re.search(r"description:\s*>-\s*\n((?:\s+.*\n?)+)", fm)
        assert desc_match is not None, f"Missing description in {path}"
        desc = " ".join(line.strip() for line in desc_match.group(1).splitlines())
        assert len(desc) <= 150, f"{path.name} description exceeded 150 chars: {len(desc)}"

        body_bytes = len(body.encode("utf-8"))
        assert body_bytes <= 10800, f"{path.name} body exceeded 10800 B: {body_bytes}"
        assert body_bytes <= cap, f"{path.name} body exceeded {cap} B: {body_bytes}"


def test_token_saving_hard_rules_across_rules_skills_and_templates():
    rules_text = RULES_PATH.read_text(encoding="utf-8")
    skill_text = SKILL_PATH.read_text(encoding="utf-8")
    colab_text = COLAB_SKILL_PATH.read_text(encoding="utf-8")
    handoff_text = HANDOFF_PATH.read_text(encoding="utf-8")

    # 1. Budget invariants
    assert len(RULES_PATH.read_bytes()) <= 10240
    fm_match = re.match(r"^---\n(.*?)\n---\n(.*)", skill_text, flags=re.DOTALL)
    assert fm_match is not None
    assert len(fm_match.group(2).encode("utf-8")) <= 10500

    # 2. Authoritative universal rules in rules/AGENTS.md
    for token in (
        "schedule",
        "自动唤醒",
        "*/25",
        "PRE_EVICTION_DRAIN",
        "research",
        "flash_lite",
        "flash",
        "inherit",
        "一任务一弃",
        "~80 行",
        "~100 KB",
        "80k–100k",
        "send_message",
        "file:line",
        "UpdateConversation",
        '"archived": true',
        "DeleteConversation",
        "模糊参数/配置严禁猜填",
    ):
        assert token in rules_text, f"Missing '{token}' in rules/AGENTS.md"

    # 3. Every SKILL.md references rules/AGENTS.md instead of duplicating prose
    for path in (
        SKILL_PATH,
        COLAB_SKILL_PATH,
        REDLINE_SKILL_PATH,
        NOVELTY_SKILL_PATH,
        WRITING_SKILL_PATH,
        MOCK_REVIEW_SKILL_PATH,
    ):
        assert "rules/AGENTS.md" in path.read_text(encoding="utf-8"), f"Missing rules/AGENTS.md pointer in {path}"

    # 4. Operational references preserved in multi-session & colab SKILL.md
    for doc_name, text in (
        ("multi-session-research-ops/SKILL.md", skill_text),
        ("colab-gpu-experiment-ops/SKILL.md", colab_text),
    ):
        assert "schedule" in text, doc_name
        assert "*/25" in text, doc_name
        assert "PRE_EVICTION_DRAIN" in text, doc_name
        assert "80k–100k" in text, doc_name
        assert "send_message" in text, doc_name

    assert "~150k" not in skill_text
    assert "零消耗盲审额度" in skill_text
    assert "快车道（免盲审）" in skill_text

    # 5. handoff_templates.md alignment in (0), (a), and (h) without breaking fences
    sec_0 = _extract_section(handoff_text, "(0)")
    sec_a = _extract_section(handoff_text, "(a)")
    sec_h = _extract_section(handoff_text, "(h)")
    for sec_name, sec in (("(0)", sec_0), ("(a)", sec_a)):
        assert "flash_lite" in sec and "flash" in sec, sec_name
        assert "one-task-and-discard" in sec.lower(), sec_name
        assert "schedule" in sec and "auto-wake" in sec, sec_name
    assert "80k-100k" in sec_0
    assert "80k–100k" in sec_h


def test_pre_registered_decision_tree_blind_spot_and_per_cell_gating():
    skill_text = SKILL_PATH.read_text(encoding="utf-8")
    colab_text = COLAB_SKILL_PATH.read_text(encoding="utf-8")
    redline_text = REDLINE_SKILL_PATH.read_text(encoding="utf-8")

    # 1. multi-session-research-ops/SKILL.md budget <= 10500 B and Pre-Registered Decision Tree + A/B/C + §3 hook
    fm_match = re.match(r"^---\n(.*?)\n---\n(.*)", skill_text, flags=re.DOTALL)
    assert fm_match is not None
    assert len(fm_match.group(2).encode("utf-8")) <= 10500

    for token in (
        "主动前置分流决策树",
        "Pre-Registered Decision Tree",
        "四问盲区立界",
        "即时诊断灯",
        "结局 A",
        "结局 B",
        "结局 C",
        "doc_headroom",
        "< 10 pp",
        "严禁“一次性无门控连跑完 `C1→C2→C3` 全套消融”",
        "逐格回报诊断灯过门控后再起下一臂",
    ):
        assert token in skill_text, f"Missing '{token}' in {SKILL_PATH}"

    sec_3 = _extract_section(skill_text, "3.")
    assert "STOP & FIX" in sec_3
    assert "结局 B" in sec_3 and "结局 C" in sec_3

    # 2. experiment-redline-audit/SKILL.md 4-question blind-spot self-check & 4 immediate diagnostic lights
    for token in (
        "新方案前瞻性盲区四问自检与即时诊断灯",
        "粒度匹配",
        "读写协议匹配",
        "无路标外推断层",
        "主副梯度与性价比",
        "即时诊断灯",
        "分项梯度范数比",
        "表征塌缩余弦相似度（`cos`）",
        "接收端前缀注意力占比",
        "同预算基线对比差（含 `doc_headroom`）",
        "首格落地即判病因",
    ):
        assert token in redline_text, f"Missing '{token}' in {REDLINE_SKILL_PATH}"

    # 3. colab-gpu-experiment-ops/SKILL.md per-cell gating ("完一报一") & stop-and-switch
    for token in (
        "多臂消融与快筛执行“完一报一”门控",
        "“完一报一”逐格门控",
        "严禁同一超参无门控连跑",
        "未获主控门控确认前，禁止自动用同一超参连跑下一臂",
        "C1→C2→C3",
        "doc_headroom",
        "< 10 pp",
        "立即停表止损并转切高余量任务",
    ):
        assert token in colab_text, f"Missing '{token}' in {COLAB_SKILL_PATH}"


def test_multi_session_anti_overgeneralization_triage_and_fact_fields():
    skill_text = SKILL_PATH.read_text(encoding="utf-8")
    handoff_text = HANDOFF_PATH.read_text(encoding="utf-8")

    # SKILL.md budgets & gates
    fm_match = re.match(r"^---\n(.*?)\n---\n(.*)", skill_text, flags=re.DOTALL)
    assert fm_match is not None
    assert len(fm_match.group(2).encode("utf-8")) <= 10500
    for token in (
        "正负结论双向适用",
        "[实现/超参/规模]",
        "冻结/转切/换题前置反事实分诊闸",
        "层位、容量、对齐目标、优化配方",
        "已观测事实 / 待排工程假阴性 / 缺失对照",
        "全线冻结/换新题",
        "会话 ID / commit SHA / 模型 / 实测数值",
    ):
        assert token in skill_text, f"Missing '{token}' in {SKILL_PATH}"

    # handoff_templates.md (e) and (f) scoped & 3-column triage reminders
    sec_e = _extract_section(handoff_text, "(e)")
    sec_f = _extract_section(handoff_text, "(f)")
    for sec_name, sec in (("(e)", sec_e), ("(f)", sec_f)):
        assert "[实现/超参/规模]" in sec, sec_name
        assert "层位" in sec and "容量" in sec and "对齐目标" in sec and "优化配方" in sec, sec_name
        assert "已观测事实" in sec and "待排工程假阴性" in sec and "缺失对照" in sec, sec_name
    assert "正负结论双向适用" in sec_e
    assert "全线冻结/换新题" in sec_f


def test_five_to_six_directional_gate_and_f01_f02_closures():
    skill_text = SKILL_PATH.read_text(encoding="utf-8")
    colab_text = COLAB_SKILL_PATH.read_text(encoding="utf-8")
    handoff_text = HANDOFF_PATH.read_text(encoding="utf-8")

    # F-01: base/task saturation switch vs methodology freeze/pivot in multi-session & colab
    sec_tree = re.search(
        r"### 主动前置分流决策树.*?(?=## 3\.|\Z)",
        skill_text,
        flags=re.DOTALL,
    )
    assert sec_tree is not None
    tree_text = sec_tree.group(0)
    for token in (
        "[底座/任务]",
        "doc_headroom < 10 pp",
        "方法论降级、方法论失败定性、全线冻结/换新题",
        "5–6` 个互异方向性探索失败",
        "< 5` 个方向",
        "窄设定局部观测",
        "下一互异方向",
    ):
        assert token in tree_text, f"Missing '{token}' in Pre-Registered Decision Tree"

    gpu_cache_text = GPU_CACHE_PATH.read_text(encoding="utf-8")
    for token in ("[底座/任务]", "5–6` 个互异方向", "./references/gpu_idle_and_shared_cache.md", "rules/AGENTS.md"):
        assert token in colab_text, f"Missing '{token}' in {COLAB_SKILL_PATH}"
    for token in ("[底座/任务]", "5–6` 个互异方向探索", "不可跳过"):
        assert token in gpu_cache_text, f"Missing '{token}' in {GPU_CACHE_PATH}"

    # F-02: handoff_templates (e) and (f) unified Chinese placeholders, STOP & FIX triage, original-doc verification & 5-6 directions
    sec_e = _extract_section(handoff_text, "(e)")
    sec_f = _extract_section(handoff_text, "(f)")
    for sec_name, sec in (("(e)", sec_e), ("(f)", sec_f)):
        assert "已实测互异方向数" in sec, sec_name
        assert "5–6" in sec, sec_name
        assert "核原件" in sec or "核对原件" in sec, sec_name
        assert "<[implementation/hyperparams/scale]>" not in sec, sec_name
        assert "<scoped_facts_with_exact_metrics>" not in sec, sec_name
    assert "STOP & FIX` 若涉及冻结/降级/换题" in sec_e
    assert "[底座/任务]" in sec_e


def test_sequential_single_best_route_and_posterior_replanning_across_ops():
    skill_text = SKILL_PATH.read_text(encoding="utf-8")
    colab_text = COLAB_SKILL_PATH.read_text(encoding="utf-8")
    handoff_text = HANDOFF_PATH.read_text(encoding="utf-8")

    sec_tree = re.search(
        r"### 主动前置分流决策树.*?(?=## 3\.|\Z)",
        skill_text,
        flags=re.DOTALL,
    )
    assert sec_tree is not None
    tree_text = sec_tree.group(0)
    for token in (
        "串行推进",
        "1` 条路线",
        "后验动态重规划",
        "并行铺多路线",
        "照旧表硬跑",
        "调学习率/换种子仅计 `1` 个方向",
    ):
        assert token in tree_text, f"Missing '{token}' in Pre-Registered Decision Tree"

    gpu_cache_text = GPU_CACHE_PATH.read_text(encoding="utf-8")
    for token in ("跨方向路线串行推进", "完一方向无论成败兵分两路", "./references/gpu_idle_and_shared_cache.md", "rules/AGENTS.md"):
        assert token in colab_text, f"Missing '{token}' in {COLAB_SKILL_PATH}"
    for token in (
        "串行推进",
        "1` 条路线",
        "后验动态重规划",
        "并行铺开多路线",
        "照旧表跑满",
        "微调学习率/换种子仅计 `1` 个方向",
    ):
        assert token in gpu_cache_text, f"Missing '{token}' in {GPU_CACHE_PATH}"

    sec_e = _extract_section(handoff_text, "(e)")
    sec_f = _extract_section(handoff_text, "(f)")
    for sec_name, sec in (("(e)", sec_e), ("(f)", sec_f)):
        assert "同维调学习率/换种子仅计 1 个方向" in sec, sec_name
        assert "1 条路线" in sec, sec_name
        assert "后验动态重规划" in sec, sec_name


def test_colab_f01_serial_vs_same_route_concurrency_and_two_pronged_ops():
    colab_text = COLAB_SKILL_PATH.read_text(encoding="utf-8")
    gpu_cache_text = GPU_CACHE_PATH.read_text(encoding="utf-8")
    skill_text = SKILL_PATH.read_text(encoding="utf-8")
    handoff_text = HANDOFF_PATH.read_text(encoding="utf-8")

    # F-01: forbid cross-route concurrent prototyping phrases in colab SKILL.md and gpu_idle_and_shared_cache.md
    for stale in ("多方案并行快测", "拒绝无意义串行排队", "闲置卡共享缓存并行快测"):
        assert stale not in colab_text, f"Stale F-01 conflict phrase '{stale}' in {COLAB_SKILL_PATH}"
        assert stale not in gpu_cache_text, f"Stale F-01 conflict phrase '{stale}' in {GPU_CACHE_PATH}"

    sec_2_cache = _extract_section(gpu_cache_text, "2.")
    for token in (
        "串行单最优选",
        "前后串行轮次",
        "严禁跨方向同卡并发",
        "已锁定单一当前路线内部",
        "配对基线对照",
        "0.88 * VRAM",
        "GO` 确认臂",
        "严禁借 CPU 空档偷跑跨方向候选路线",
    ):
        assert token in sec_2_cache, f"Missing F-01 boundary '{token}' in gpu_idle_and_shared_cache.md §2"

    for token in (
        "同路线 CPU/GPU 异步叠跑",
        "跨方向路线串行推进",
        "完一方向无论成败兵分两路",
        "./references/gpu_idle_and_shared_cache.md",
    ):
        assert token in colab_text, f"Missing '{token}' in {COLAB_SKILL_PATH}"
    for token in (
        "跨方向未验证候选路线必须串行推进",
        "共享磁盘缓存只用于前后串行轮次",
        "已锁定单一当前路线内部",
        "每方向完结（无论成败）后验复盘必兵分两路",
    ):
        assert token in gpu_cache_text, f"Missing '{token}' in {GPU_CACHE_PATH}"

    # Two-pronged post-route planning in multi-session SKILL.md and handoff_templates (e)/(f)
    sec_tree = re.search(
        r"### 主动前置分流决策树.*?(?=## 3\.|\Z)",
        skill_text,
        flags=re.DOTALL,
    )
    assert sec_tree is not None
    for token in ("无论成败", "兵分两路", "深挖科学问题", "开辟新互异试错方向"):
        assert token in sec_tree.group(0), f"Missing '{token}' in Pre-Registered Decision Tree"

    sec_e = _extract_section(handoff_text, "(e)")
    sec_f = _extract_section(handoff_text, "(f)")
    for sec_name, sec in (("(e)", sec_e), ("(f)", sec_f)):
        assert "无论成败" in sec and "兵分两路" in sec, sec_name
        assert "深挖科学问题" in sec and "新试错" in sec, sec_name


def test_immediate_model_cache_prepull_upon_gpu_acquisition_across_ops():
    colab_text = COLAB_SKILL_PATH.read_text(encoding="utf-8")
    gpu_cache_text = GPU_CACHE_PATH.read_text(encoding="utf-8")
    skill_text = SKILL_PATH.read_text(encoding="utf-8")
    handoff_text = HANDOFF_PATH.read_text(encoding="utf-8")

    # 1. Line, body byte, and fence budgets stay intact
    for path, max_body_bytes in (
        (COLAB_SKILL_PATH, 9000),
        (SKILL_PATH, 10500),
    ):
        text = path.read_text(encoding="utf-8")
        assert len(text.splitlines()) <= 100, path.name
        fm_match = re.match(r"^---\n(.*?)\n---\n(.*)", text, flags=re.DOTALL)
        assert fm_match is not None, path.name
        assert len(fm_match.group(2).encode("utf-8")) <= max_body_bytes, path.name

    assert len(re.findall(r"```bash\n(.*?)\n```", handoff_text, flags=re.DOTALL)) == 3
    assert len(re.findall(r"```python\n(.*?)\n```", handoff_text, flags=re.DOTALL)) == 0

    # 2. colab-gpu-experiment-ops/SKILL.md core execution rule + NIT-01 closure
    for token in (
        "任何一张 GPU 卡",
        "一抢到手",
        "不管后续运行指令或盲审签发是否已到",
        "第一时间就地预拉",
        "绝不干等空载被系统回收",
        "严禁触碰 Holdout",
        "N>32",
        "仅限已敲定的已知底座模型",
        "未敲定前仍按 `rules/AGENTS.md` 追问不猜填",
    ):
        assert token in colab_text, f"Missing '{token}' in {COLAB_SKILL_PATH}"

    # 3. gpu_idle_and_shared_cache.md §1 top first-priority default action + NIT-01 closure
    sec_1_cache = _extract_section(gpu_cache_text, "1.")
    first_priority_idx = sec_1_cache.find("第一顺位默认动作")
    baseline_item_idx = sec_1_cache.find("1. **允许的基础硬件热身与冻结基线**")
    assert first_priority_idx != -1 and baseline_item_idx != -1
    assert first_priority_idx < baseline_item_idx
    for token in (
        "任何一张 GPU 卡",
        "一抢到手",
        "不管后续运行指令或盲审签发是否已到",
        "第一时间就地预拉",
        "绝不干等空载被系统回收",
        "仅限已敲定的已知底座模型",
        "未敲定前仍按 `rules/AGENTS.md` 追问不猜填",
    ):
        assert token in sec_1_cache, f"Missing '{token}' in gpu_idle_and_shared_cache.md §1"

    # 4. multi-session-research-ops/SKILL.md Step 3 concise pointer + NIT-01 closure
    sec_2_skill = _extract_section(skill_text, "2.")
    for token in (
        "Step 3 实验循环",
        "../colab-gpu-experiment-ops/SKILL.md",
        "预拉",
        "仅限已敲定的已知底座模型",
        "未敲定前按 `rules/AGENTS.md` 追问不猜填",
    ):
        assert token in sec_2_skill, f"Missing '{token}' in multi-session SKILL.md §2"

    # 5. handoff_templates.md (c) GPU Executor dispatch (State 1 & State 2)
    sec_c = _extract_section(handoff_text, "(c)")
    assert "```bash" not in sec_c and "```python" not in sec_c
    for token in (
        "WITHOUT waiting for follow-up instructions",
        "before instructions or sign-off arrive",
        "任何一张卡一抢到手，不管后续指令是否已到，第一时间就地预拉模型缓存，绝不干等空载被系统回收",
    ):
        assert token in sec_c, f"Missing '{token}' in handoff_templates.md (c)"


def test_all_six_skills_scenario_checklists_budgets_and_nit01():
    caps = (
        (SKILL_PATH, 10000),
        (REDLINE_SKILL_PATH, 8800),
        (COLAB_SKILL_PATH, 8100),
        (NOVELTY_SKILL_PATH, 7900),
        (WRITING_SKILL_PATH, 8500),
        (MOCK_REVIEW_SKILL_PATH, 6500),
    )
    total_body_bytes = 0
    for path, cap in caps:
        text = path.read_text(encoding="utf-8")
        assert len(text.splitlines()) <= 100, f"{path.name} exceeded 100 lines"
        fm_match = re.match(r"^---\n(.*?)\n---\n(.*)", text, flags=re.DOTALL)
        assert fm_match is not None, f"Missing frontmatter in {path}"
        body = fm_match.group(2)
        body_bytes = len(body.encode("utf-8"))
        total_body_bytes += body_bytes
        assert body_bytes <= cap, f"{path.parent.name} body {body_bytes} B exceeded {cap} B"

        scene_headings = re.findall(r"^## .*场景 ", body, flags=re.MULTILINE)
        assert len(scene_headings) >= 3, f"{path.parent.name} expected >= 3 scenario headings, got {len(scene_headings)}"

        checklist_items = re.findall(r"^- \[ \] ", body, flags=re.MULTILINE)
        assert len(checklist_items) >= 10, f"{path.parent.name} expected >= 10 checklist items, got {len(checklist_items)}"

    assert total_body_bytes <= 49500, f"Total SKILL.md body bytes {total_body_bytes} B exceeded 49500 B"

    novelty_text = NOVELTY_SKILL_PATH.read_text(encoding="utf-8")
    assert "../experiment-redline-audit/references/redlines_and_cli_guide.md" in novelty_text
    assert "`experiment-redline-audit` `§5`" not in novelty_text

    # v0.14.1 CLI adoption & template pointers
    colab_text = COLAB_SKILL_PATH.read_text(encoding="utf-8")
    assert "python3 scripts/code_sha_gate.py verify --repo ." in colab_text
    assert "python3 scripts/cu_ledger.py append" in colab_text

    redline_text = REDLINE_SKILL_PATH.read_text(encoding="utf-8")
    assert "python3 scripts/code_sha_gate.py verify --repo ." in redline_text
    assert "python3 scripts/code_sha_gate.py ast-scan" in redline_text

    handoff_text = HANDOFF_PATH.read_text(encoding="utf-8")
    sec_c = _extract_section(handoff_text, "(c)")
    sec_e = _extract_section(handoff_text, "(e)")
    assert "code_sha_gate.py verify" in sec_c
    assert "cu_ledger.py append" in sec_c
    assert "transcript.jsonl" in sec_c
    assert "精简摘要卡" in sec_e and "reviews/*.md" in sec_e
