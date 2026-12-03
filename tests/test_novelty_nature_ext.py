"""Tests for Phase 1A nature-skills merge into research-novelty-and-framing-audit."""

from __future__ import annotations

import json
import os
import re
import stat
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
NOVELTY_DIR = REPO_ROOT / "skills" / "research-novelty-and-framing-audit"
SKILL_MD = NOVELTY_DIR / "SKILL.md"
AUDIT_TEMPLATES_MD = NOVELTY_DIR / "references" / "audit_templates.md"
NOTION_BLUEPRINT_MD = NOVELTY_DIR / "references" / "notion_workspace_blueprint.md"
PROPOSAL_ANTISLOP_MD = NOVELTY_DIR / "references" / "proposal_and_antislop.md"
AUDIT_CARD_SCRIPT = NOVELTY_DIR / "scripts" / "audit_paper_card.py"


def _run_auditor(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(AUDIT_CARD_SCRIPT), *args],
        capture_output=True,
        text=True,
    )


# ---------------------------------------------------------------------------
# 1. License notices, doc budgets, forbidden tokens & asset exclusions
# ---------------------------------------------------------------------------


def test_third_party_license_notices_exist():
    apache_path = REPO_ROOT / "THIRD_PARTY_LICENSES" / "nature-skills-Apache-2.0.txt"
    mit_path = REPO_ROOT / "THIRD_PARTY_LICENSES" / "nature-skills-MIT-notices.txt"

    assert apache_path.is_file()
    apache_text = apache_path.read_text(encoding="utf-8")
    assert "Apache License" in apache_text
    assert "Version 2.0, January 2004" in apache_text

    assert mit_path.is_file()
    mit_text = mit_path.read_text(encoding="utf-8")
    assert "Yuan1z0825/nature-skills" in mit_text
    assert "3f036d8" in mit_text
    assert "nature-proposal-writer" in mit_text
    assert "nature-experiment-log" in mit_text
    assert "Jiahao8595" in mit_text
    assert "MIT License" in mit_text


def test_novelty_skill_line_and_description_budget():
    text = SKILL_MD.read_text(encoding="utf-8")
    lines = text.splitlines()
    assert len(lines) <= 180, f"SKILL.md has {len(lines)} lines, expected <= 180"

    # Extract frontmatter description and verify <= 150 Chinese chars
    fm_match = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    assert fm_match is not None
    fm = fm_match.group(1)
    desc_match = re.search(r"description:\s*>-\s*\n((?:\s+.*\n?)+)", fm)
    assert desc_match is not None
    desc = " ".join(line.strip() for line in desc_match.group(1).splitlines())
    assert len(desc) <= 150, f"description too long ({len(desc)} chars): {desc}"


def test_no_banned_assets_or_promotional_domains_in_repo():
    # Construct patterns dynamically so this test file does not trigger itself
    banned_tokens = [
        "apiciyuan" + ".top",
        "natureskills" + ".cn",
        "mp.weixin" + ".qq.com",
        "utm_" + "source",
        "figures" + "4papers",
        "知识" + "星球",
        "微信" + "扫码",
    ]
    banned_asset_dirs = [
        REPO_ROOT / "assets" / ("figures" + "4papers"),
        REPO_ROOT / "assets" / ("chart-" + "atlas"),
        REPO_ROOT / "assets" / "gallery",
    ]
    for asset_dir in banned_asset_dirs:
        assert not asset_dir.exists(), f"Banned asset directory present: {asset_dir}"

    for path in REPO_ROOT.rglob("*"):
        if not path.is_file():
            continue
        rel_parts = path.relative_to(REPO_ROOT).parts
        if any(p in (".git", "__pycache__", "tests") for p in rel_parts):
            continue
        if any(part in ("figures" + "4papers", "chart-" + "atlas") for part in rel_parts):
            pytest.fail(f"Banned visual asset file found: {path}")
        if path.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico"):
            continue
        content = path.read_text(encoding="utf-8", errors="ignore").lower()
        for token in banned_tokens:
            assert token not in content, f"Banned token {token!r} found in {path.relative_to(REPO_ROOT)}"


def test_novelty_docs_free_of_cryptic_codes_and_wetlab_bloat():
    forbidden_codes = [
        r"\bL[123]\b",
        r"\bQ[1-6]\b",
        r"\bR[1-3]\b",
        r"\bF[1-4]\b",
        r"\bN0-[1-4]C?\b",
    ]
    wetlab_or_rejected = [
        "马弗炉",
        "坩埚",
        "python-docx",
        "飞书",
        "Obsidian",
        "muffle furnace",
    ]
    for md_path in NOVELTY_DIR.rglob("*.md"):
        text = md_path.read_text(encoding="utf-8")
        for pat in forbidden_codes:
            assert not re.search(pat, text), f"Forbidden code {pat} found in {md_path.name}"
        for term in wetlab_or_rejected:
            assert term not in text, f"Rejected wet-lab/tool term {term!r} found in {md_path.name}"


def test_phase1a_knowledge_merged_into_references():
    templates = AUDIT_TEMPLATES_MD.read_text(encoding="utf-8")
    blueprint = NOTION_BLUEPRINT_MD.read_text(encoding="utf-8")
    proposal = PROPOSAL_ANTISLOP_MD.read_text(encoding="utf-8")

    # Search filtering / disambiguation / dedup + ref verification + xray + 3-state locator
    assert "0.3" in templates
    assert "ORCID" in templates
    assert "Jaccard" in templates
    assert "张冠李戴" in templates
    assert "page-grounded" in templates and "structure-grounded" in templates and "source-limited" in templates
    assert "承重墙" in templates and "微例子" in templates

    # Anomaly log + ambiguity rule in notion_workspace_blueprint.md
    assert "anomaly_log.md" in blueprint
    assert "anomaly_type" in blueprint
    assert "主动向用户追问核实" in blueprint

    # De-commit 3 tiers + forbidden claims + Chinese anti-slop
    assert "可交付主线" in proposal
    assert "审慎探索" in proposal
    assert "边界确认" in proposal
    assert "具有重要意义" in proposal


# ---------------------------------------------------------------------------
# 2. audit_paper_card.py contract & RED->GREEN tests
# ---------------------------------------------------------------------------


def test_audit_paper_card_permissions_and_stdlib_only():
    assert AUDIT_CARD_SCRIPT.is_file()
    assert os.access(AUDIT_CARD_SCRIPT, os.X_OK)
    mode = stat.S_IMODE(AUDIT_CARD_SCRIPT.stat().st_mode)
    assert mode & 0o111 == 0o111
    src = AUDIT_CARD_SCRIPT.read_text(encoding="utf-8")
    assert src.splitlines()[0] == "#!/usr/bin/env python3"
    assert "Apache License, Version 2.0" in src
    assert "Yuan1z0825/nature-skills" in src
    for forbidden_dep in ("pypdf", "fitz", "pdfplumber", "pymupdf"):
        assert forbidden_dep not in src.lower()


def test_audit_paper_card_catches_out_of_range_and_invalid_pages(tmp_path: Path):
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"max_pdf_pages": 12, "figures": [], "tables": [], "equations": []}), encoding="utf-8")

    for bad_pointer in ("[Paper: PDF p. 99]", "[Paper: PDF pp. 3-15]", "[Paper: PDF p. 0]", "[Paper: PDF p. 1.5]"):
        note = tmp_path / "note.md"
        note.write_text(f"# Note\nEvidence {bad_pointer}.\n", encoding="utf-8")
        res = _run_auditor("--note", str(note), "--mode", "page-grounded", "--manifest", str(manifest), "--json")
        assert res.returncode == 1, f"Expected failure for {bad_pointer}, got {res.returncode}: {res.stdout}"
        data = json.loads(res.stdout)
        assert data["passed"] is False
        assert data["mode"] == "page-grounded"
        assert data["violations"], f"Expected non-empty violations for {bad_pointer}"


@pytest.mark.parametrize("mode", ["structure-grounded", "source-limited"])
def test_audit_paper_card_forbids_pdf_pages_in_non_page_modes(tmp_path: Path, mode: str):
    note = tmp_path / "note.md"
    note.write_text("# Note\nClaim supported at [Paper: PDF p. 3].\n", encoding="utf-8")
    res = _run_auditor("--note", str(note), "--mode", mode, "--json")
    assert res.returncode == 1
    data = json.loads(res.stdout)
    assert data["passed"] is False
    assert data["mode"] == mode
    assert any("PDF p. 3" in v for v in data["violations"])


def test_audit_paper_card_figure10_does_not_satisfy_figure1_counterexample(tmp_path: Path):
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "max_pdf_pages": 10,
                "figures": ["Figure 1"],
                "tables": ["Table 1"],
                "equations": ["Eq. 1"],
            }
        ),
        encoding="utf-8",
    )

    # Counterexample: mentions Figure 10, Fig. 10a, Table 10, Eq. 10 — NONE of Figure 1 / Table 1 / Eq. 1!
    note_bad = tmp_path / "note_bad.md"
    note_bad.write_text(
        "# Reading Note\n[Paper: PDF p. 5] discusses Figure 10, Fig. 10a, Table 10, and Eq. 10.\n",
        encoding="utf-8",
    )
    res_bad = _run_auditor(
        "--note", str(note_bad), "--mode", "page-grounded", "--manifest", str(manifest), "--json"
    )
    assert res_bad.returncode == 1
    data_bad = json.loads(res_bad.stdout)
    assert data_bad["passed"] is False
    assert set(data_bad["missing_coverage"]) == {"Figure 1", "Table 1", "Eq. 1"}
    assert len(data_bad["violations"]) == 3

    # Positive case: actual Figure 1 (even at sentence end), Table 1, and Equation 1
    note_good = tmp_path / "note_good.md"
    note_good.write_text(
        "# Reading Note\n"
        "- [Paper: PDF p. 2] See Figure 1.\n"
        "- [Paper: PDF pp. 3-5, Table 1] baseline numbers.\n"
        "- [Paper: PDF pp. 1, 4] Equation 1 defines the loss.\n",
        encoding="utf-8",
    )
    res_good = _run_auditor(
        "--note", str(note_good), "--mode", "page-grounded", "--manifest", str(manifest), "--strict", "--json"
    )
    assert res_good.returncode == 0, res_good.stdout
    data_good = json.loads(res_good.stdout)
    assert data_good["passed"] is True
    assert data_good["missing_coverage"] == []
    assert data_good["violations"] == []
    assert data_good["warnings"] == []
    assert data_good["checked_pointers"] == 3


def test_audit_paper_card_strict_and_exit_2_errors(tmp_path: Path):
    note = tmp_path / "note.md"
    note.write_text("# Note\n[Paper: PDF p. 2]\n", encoding="utf-8")

    # Missing manifest emits warning: exit 0 normally, exit 1 under --strict
    res_warn = _run_auditor("--note", str(note), "--mode", "page-grounded", "--json")
    assert res_warn.returncode == 0
    assert json.loads(res_warn.stdout)["warnings"]

    res_strict = _run_auditor("--note", str(note), "--mode", "page-grounded", "--strict", "--json")
    assert res_strict.returncode == 1

    # Missing note -> exit 2
    res_missing = _run_auditor("--note", str(tmp_path / "missing.md"), "--mode", "page-grounded", "--json")
    assert res_missing.returncode == 2

    # Invalid JSON / NaN in manifest -> exit 2
    bad_manifest = tmp_path / "bad_manifest.json"
    bad_manifest.write_text('{"max_pdf_pages": NaN}', encoding="utf-8")
    res_nan = _run_auditor(
        "--note", str(note), "--mode", "page-grounded", "--manifest", str(bad_manifest), "--json"
    )
    assert res_nan.returncode == 2

    # Invalid mode -> exit 2
    res_mode = _run_auditor("--note", str(note), "--mode", "invalid-mode")
    assert res_mode.returncode == 2


def test_audit_paper_card_prose_after_page_number_passes_and_attached_junk_fails(tmp_path: Path):
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"max_pdf_pages": 12}), encoding="utf-8")

    for idx, good_text in enumerate(
        (
            "# Reading Note\nAs shown on PDF p. 3 of the paper, the baseline degrades.\n",
            "# Reading Note\n[Paper: PDF p. 3 Section 2] reports the main table.\n",
            "# Reading Note\nAs shown on PDF p. 3. Next sentence continues.\n",
        )
    ):
        note = tmp_path / f"good_{idx}.md"
        note.write_text(good_text, encoding="utf-8")
        res = _run_auditor(
            "--note", str(note), "--mode", "page-grounded", "--manifest", str(manifest), "--strict", "--json"
        )
        assert res.returncode == 0, f"Expected pass for {good_text!r}, got {res.returncode}: {res.stdout}"
        data = json.loads(res.stdout)
        assert data["passed"] is True
        assert data["violations"] == []
        assert data["checked_pointers"] >= 1

    for idx, bad_text in enumerate(
        (
            "# Reading Note\nAs shown on PDF p. 3.5 in the appendix.\n",
            "# Reading Note\nAs shown on PDF p. 3abc in the appendix.\n",
            "# Reading Note\n[Paper: PDF p. 3abc] in the appendix.\n",
        )
    ):
        note = tmp_path / f"bad_{idx}.md"
        note.write_text(bad_text, encoding="utf-8")
        res = _run_auditor(
            "--note", str(note), "--mode", "page-grounded", "--manifest", str(manifest), "--json"
        )
        assert res.returncode == 1, f"Expected failure for {bad_text!r}, got {res.returncode}: {res.stdout}"
        data = json.loads(res.stdout)
        assert data["passed"] is False
        assert data["violations"]


def test_audit_paper_card_page_grounded_requires_at_least_one_pointer(tmp_path: Path):
    note = tmp_path / "no_pointers.md"
    note.write_text("# Reading Note\nThis note cites no PDF pages at all.\n", encoding="utf-8")

    res_no_manifest = _run_auditor("--note", str(note), "--mode", "page-grounded", "--json")
    assert res_no_manifest.returncode == 1, res_no_manifest.stdout
    data_no_manifest = json.loads(res_no_manifest.stdout)
    assert data_no_manifest["passed"] is False
    assert data_no_manifest["checked_pointers"] == 0
    assert any("missing_page_pointers" in v for v in data_no_manifest["violations"])

    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"max_pdf_pages": 10}), encoding="utf-8")
    res_with_manifest = _run_auditor(
        "--note", str(note), "--mode", "page-grounded", "--manifest", str(manifest), "--json"
    )
    assert res_with_manifest.returncode == 1, res_with_manifest.stdout
    data_with_manifest = json.loads(res_with_manifest.stdout)
    assert data_with_manifest["passed"] is False
    assert data_with_manifest["checked_pointers"] == 0
    assert any("missing_page_pointers" in v for v in data_with_manifest["violations"])


def test_audit_paper_card_coverage_variants_eq_parens_plurals_and_subpanels(tmp_path: Path):
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "max_pdf_pages": 12,
                "figures": ["Figure 1", "Figure 2"],
                "tables": ["Table 1", "Table 2"],
                "equations": ["Eq. 1", "Eq. 2"],
            }
        ),
        encoding="utf-8",
    )

    passing_notes = [
        (
            "# Reading Note\n"
            "- [Paper: PDF p. 2] Figures 1 and 2 summarize the pipeline.\n"
            "- [Paper: PDF p. 4] Tables 1 and 2 report accuracy.\n"
            "- [Paper: PDF p. 5] Eq. (1) and Eq (2) define the objective.\n"
        ),
        (
            "# Reading Note\n"
            "- [Paper: PDF p. 2] Figs. 1, 2 illustrate scaling.\n"
            "- [Paper: PDF p. 4] Tables 1, 2 show ablations.\n"
            "- [Paper: PDF p. 5] Equation (1) and Eqs. (1) and (2) hold.\n"
        ),
        (
            "# Reading Note\n"
            "- [Paper: PDF p. 2] Figure 1a and Fig. 2b show sub-panels.\n"
            "- [Paper: PDF p. 4] Table 1 and Table 2 are compared.\n"
            "- [Paper: PDF p. 5] Eq. (1) and Equation (2) match.\n"
        ),
    ]
    for idx, content in enumerate(passing_notes):
        note = tmp_path / f"cov_pass_{idx}.md"
        note.write_text(content, encoding="utf-8")
        res = _run_auditor(
            "--note", str(note), "--mode", "page-grounded", "--manifest", str(manifest), "--strict", "--json"
        )
        assert res.returncode == 0, f"Expected coverage pass for variant {idx}, got: {res.stdout}"
        data = json.loads(res.stdout)
        assert data["passed"] is True
        assert data["missing_coverage"] == []

    # Counterexample: Figure 10 / Figures 10 and 20 / Tables 10 and 20 / Eq. (10) MUST still fail Figure 1 / Table 1 / Eq. 1
    manifest_one = tmp_path / "manifest_one.json"
    manifest_one.write_text(
        json.dumps(
            {
                "max_pdf_pages": 12,
                "figures": ["Figure 1"],
                "tables": ["Table 1"],
                "equations": ["Eq. 1"],
            }
        ),
        encoding="utf-8",
    )
    note_fail = tmp_path / "cov_fail.md"
    note_fail.write_text(
        "# Reading Note\n"
        "[Paper: PDF p. 6] Figures 10 and 20, Figure 10, Tables 10 and 20, and Eq. (10).\n",
        encoding="utf-8",
    )
    res_fail = _run_auditor(
        "--note", str(note_fail), "--mode", "page-grounded", "--manifest", str(manifest_one), "--json"
    )
    assert res_fail.returncode == 1
    data_fail = json.loads(res_fail.stdout)
    assert data_fail["passed"] is False
    assert set(data_fail["missing_coverage"]) == {"Figure 1", "Table 1", "Eq. 1"}
