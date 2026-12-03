"""Tests for skills/mock-review-and-rebuttal skill governance, templates, and audit_rebuttal.py."""

from __future__ import annotations

import json
import os
import re
import stat
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = REPO_ROOT / "skills" / "mock-review-and-rebuttal"
SKILL_MD = SKILL_DIR / "SKILL.md"
PLAYBOOK_MD = SKILL_DIR / "references" / "review_and_rebuttal_playbook.md"
SCRIPT = SKILL_DIR / "scripts" / "audit_rebuttal.py"
TEMPLATES = (
    SKILL_DIR / "templates" / "cover-letter.tex",
    SKILL_DIR / "templates" / "response-to-reviewers.tex",
    SKILL_DIR / "templates" / "revised-manuscript-redline.tex",
)


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
    )


def _parse_frontmatter(text: str) -> tuple[dict[str, str], list[str]]:
    lines = text.splitlines()
    assert lines[0].strip() == "---"
    end_idx = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
    fm_lines = lines[1:end_idx]
    fm: dict[str, str] = {}
    key: str | None = None
    buf: list[str] = []
    for line in fm_lines:
        if re.match(r"^[A-Za-z0-9_-]+:\s*", line):
            if key is not None:
                fm[key] = " ".join(buf).strip()
            k, v = line.split(":", 1)
            key = k.strip()
            v_clean = v.strip()
            buf = [] if v_clean in (">-", "|", ">", "|-") else [v_clean]
        elif key is not None:
            buf.append(line.strip())
    if key is not None:
        fm[key] = " ".join(buf).strip()
    return fm, lines


# ---------------------------------------------------------------------------
# 1. Script permissions, shebang & CLI contract
# ---------------------------------------------------------------------------


def test_script_executable_shebang_and_apache_header():
    assert SCRIPT.is_file()
    assert os.access(SCRIPT, os.X_OK)
    mode = stat.S_IMODE(SCRIPT.stat().st_mode)
    assert mode & 0o111 == 0o111
    text = SCRIPT.read_text(encoding="utf-8")
    assert text.splitlines()[0] == "#!/usr/bin/env python3"
    assert "Yuan1z0825/nature-skills" in text
    assert "3f036d8" in text
    assert "Apache License, Version 2.0" in text

    # --clean must NOT exist
    help_res = _run("--help")
    assert help_res.returncode == 0
    assert "--clean" not in help_res.stdout


# ---------------------------------------------------------------------------
# 2. \input / \include expansion & cycle / missing detection
# ---------------------------------------------------------------------------


def test_input_expansion_and_cycle_or_missing_detection(tmp_path: Path):
    sec1 = tmp_path / "sec1.tex"
    sec1.write_text(
        "We evaluate three independent seeds.\n% hidden comment\nResults hold across benchmarks.\n",
        encoding="utf-8",
    )
    main = tmp_path / "main.tex"
    main.write_text(
        "\\documentclass{article}\n\\begin{document}\n\\input{sec1}\n\\end{document}\n",
        encoding="utf-8",
    )
    resp = tmp_path / "response.tex"
    resp.write_text(
        r"""
        \begin{document}
        \ReviewerComment{Clarify seed count.}
        \AuthorResponse{Added explicit seed count in Section 1.}
        \RevisedExcerpt{We evaluate three independent seeds.
        % comment inside quote should be ignored
        Results hold across benchmarks.}
        \end{document}
        """,
        encoding="utf-8",
    )

    ok = _run("--manuscript", str(main), "--response", str(resp), "--expected-comments", "1", "--json")
    assert ok.returncode == 0
    data = json.loads(ok.stdout)
    assert data["passed"] is True
    assert data["summary"]["n_excerpts"] == 1

    # Circular include -> exit 2
    a_tex = tmp_path / "a.tex"
    b_tex = tmp_path / "b.tex"
    a_tex.write_text("\\input{b}\n", encoding="utf-8")
    b_tex.write_text("\\include{a}\n", encoding="utf-8")
    cyc = _run("--manuscript", str(a_tex), "--response", str(resp), "--json")
    assert cyc.returncode == 2
    cyc_json = json.loads(cyc.stdout)
    assert cyc_json["passed"] is False
    assert "Circular" in cyc_json["error"]

    # Missing include -> exit 2
    miss = tmp_path / "miss.tex"
    miss.write_text("\\input{nonexistent_section}\n", encoding="utf-8")
    res_miss = _run("--manuscript", str(miss), "--response", str(resp), "--json")
    assert res_miss.returncode == 2
    assert "Missing LaTeX include" in json.loads(res_miss.stdout)["error"]


# ---------------------------------------------------------------------------
# 3. Verbatim excerpts (\RevisedExcerpt / \revtext) & strict empty excerpt
# ---------------------------------------------------------------------------


def test_fabricated_excerpts_caught_even_when_short(tmp_path: Path):
    main = tmp_path / "main.tex"
    main.write_text(
        r"\begin{document}Our method achieves 82.4\% accuracy on GSM8K.\end{document}",
        encoding="utf-8",
    )

    # Short fabricated \RevisedExcerpt and \revtext must BOTH be caught
    bad_resp = tmp_path / "bad_resp.tex"
    bad_resp.write_text(
        r"""
        \begin{document}
        \ReviewerComment{Report exact score.}
        \AuthorResponse{Updated text.}
        \RevisedExcerpt{Achieves 99.1\% on GSM8K.}
        \ReviewerComment{Confirm ablation.}
        \AuthorResponse{Updated ablation.}
        \revtext{Ablation improves by 15 points.}
        \end{document}
        """,
        encoding="utf-8",
    )
    res = _run("--manuscript", str(main), "--response", str(bad_resp), "--json")
    assert res.returncode == 1
    payload = json.loads(res.stdout)
    assert payload["passed"] is False
    codes = [v["code"] for v in payload["violations"]]
    assert codes == ["QUOTE_NOT_IN_MANUSCRIPT", "QUOTE_NOT_IN_MANUSCRIPT"]

    # Empty excerpt -> warning (pass normally, fail under --strict)
    empty_q = tmp_path / "empty_q.tex"
    empty_q.write_text(
        r"""
        \ReviewerComment{C1}
        \AuthorResponse{R1}
        \RevisedExcerpt{   }
        """,
        encoding="utf-8",
    )
    w_res = _run("--manuscript", str(main), "--response", str(empty_q), "--json")
    assert w_res.returncode == 0
    assert json.loads(w_res.stdout)["warnings"][0]["code"] == "EMPTY_EXCERPT"

    s_res = _run("--manuscript", str(main), "--response", str(empty_q), "--strict", "--json")
    assert s_res.returncode == 1
    assert json.loads(s_res.stdout)["passed"] is False


# ---------------------------------------------------------------------------
# 4. Anti-empty 0 == 0 guard & --expected-comments
# ---------------------------------------------------------------------------


def test_zero_zero_trap_and_expected_comments(tmp_path: Path):
    main = tmp_path / "main.tex"
    main.write_text("Valid manuscript text.", encoding="utf-8")

    # 0 == 0 empty response MUST fail even without --expected-comments
    empty_resp = tmp_path / "empty_resp.tex"
    empty_resp.write_text(r"\begin{document}\section*{Opening}Thanks.\end{document}", encoding="utf-8")
    res_empty = _run("--manuscript", str(main), "--response", str(empty_resp), "--json")
    assert res_empty.returncode == 1
    err_codes = {v["code"] for v in json.loads(res_empty.stdout)["violations"]}
    assert "EMPTY_COMMENTS" in err_codes
    assert "EMPTY_RESPONSES" in err_codes

    # --expected-comments 0 -> InputFormatError exit 2
    two_pairs = tmp_path / "two.tex"
    two_pairs.write_text(
        r"""
        \comment{First comment.}
        \response{First response.}
        \reviewercomment{Second comment.}
        \authorresponse{Second response.}
        """,
        encoding="utf-8",
    )
    assert _run("--manuscript", str(main), "--response", str(two_pairs), "--expected-comments", "0").returncode == 2

    # --expected-comments 2 passes
    ok = _run("--manuscript", str(main), "--response", str(two_pairs), "--expected-comments", "2", "--json")
    assert ok.returncode == 0
    assert json.loads(ok.stdout)["passed"] is True

    # --expected-comments 3 fails with exit 1
    bad = _run("--manuscript", str(main), "--response", str(two_pairs), "--expected-comments", "3", "--json")
    assert bad.returncode == 1
    assert any(v["code"] == "EXPECTED_COMMENT_COUNT_MISMATCH" for v in json.loads(bad.stdout)["violations"])


# ---------------------------------------------------------------------------
# 5. --reviewer-counts anchors & mismatch detection
# ---------------------------------------------------------------------------


def test_reviewer_counts_with_and_without_anchors(tmp_path: Path):
    main = tmp_path / "main.tex"
    main.write_text("Manuscript sentence.", encoding="utf-8")

    # Case A: % REVIEWER: anchors
    by_comment_anchor = tmp_path / "combined_comment_anchor.tex"
    by_comment_anchor.write_text(
        """
% REVIEWER: R1
\\ReviewerComment{R1 C1}
\\AuthorResponse{R1 A1}
\\ReviewerComment{R1 C2}
\\AuthorResponse{R1 A2}
% REVIEWER: R2
\\ReviewerComment{R2 C1}
\\AuthorResponse{R2 A1}
""",
        encoding="utf-8",
    )
    ok_a = _run(
        "--manuscript", str(main),
        "--response", str(by_comment_anchor),
        "--reviewer-counts", "R1:2,R2:1",
        "--json",
    )
    assert ok_a.returncode == 0
    assert json.loads(ok_a.stdout)["summary"]["reviewer_counts"] == {
        "R1": {"comments": 2, "responses": 2},
        "R2": {"comments": 1, "responses": 1},
    }

    # Case B: \section*{Reviewer ...} anchors
    by_section_anchor = tmp_path / "combined_section_anchor.tex"
    by_section_anchor.write_text(
        r"""
        \section*{Reviewer 1}
        \ReviewerComment{R1 C1}\AuthorResponse{R1 A1}
        \ReviewerComment{R1 C2}\AuthorResponse{R1 A2}
        \section*{Reviewer 2}
        \ReviewerComment{R2 C1}\AuthorResponse{R2 A1}
        """,
        encoding="utf-8",
    )
    ok_b = _run(
        "--manuscript", str(main),
        "--response", str(by_section_anchor),
        "--reviewer-counts", "R1:2,R2:1",
        "--json",
    )
    assert ok_b.returncode == 0

    # Mismatch count fails
    bad_count = _run(
        "--manuscript", str(main),
        "--response", str(by_section_anchor),
        "--reviewer-counts", "R1:2,R2:2",
        "--json",
    )
    assert bad_count.returncode == 1
    assert any(v["code"] == "REVIEWER_COUNT_MISMATCH" for v in json.loads(bad_count.stdout)["violations"])

    # Missing anchor fails
    no_anchor = tmp_path / "no_anchor.tex"
    no_anchor.write_text(
        r"\ReviewerComment{C1}\AuthorResponse{A1}\ReviewerComment{C2}\AuthorResponse{A2}",
        encoding="utf-8",
    )
    miss_res = _run(
        "--manuscript", str(main),
        "--response", str(no_anchor),
        "--reviewer-counts", "R1:2",
        "--json",
    )
    assert miss_res.returncode == 1
    assert any(v["code"] == "MISSING_REVIEWER_ANCHOR" for v in json.loads(miss_res.stdout)["violations"])

    # Invalid reviewer-counts syntax -> exit 2
    assert _run(
        "--manuscript", str(main), "--response", str(by_section_anchor), "--reviewer-counts", "R1:0"
    ).returncode == 2


# ---------------------------------------------------------------------------
# 6. --redline equivalence and mismatch detection
# ---------------------------------------------------------------------------


def test_redline_equivalence_and_mismatch(tmp_path: Path):
    clean = tmp_path / "clean.tex"
    clean.write_text(
        r"""
        \documentclass{article}
        \begin{document}
        \section{Method}
        We train with balanced batches and log truncation rates for every arm.
        \end{document}
        """,
        encoding="utf-8",
    )
    resp = tmp_path / "resp.tex"
    resp.write_text(
        r"""
        \ReviewerComment{Report truncation.}
        \AuthorResponse{Added truncation logging.}
        \RevisedExcerpt{log truncation rates for every arm.}
        """,
        encoding="utf-8",
    )

    redline_ok = tmp_path / "redline_ok.tex"
    redline_ok.write_text(
        r"""
        \documentclass{article}
        \usepackage[normalem]{ulem}
        \newcommand{\revised}[1]{\textcolor{red}{#1}}
        \newcommand{\deletedtext}[1]{\textcolor{red}{\sout{#1}}}
        \begin{document}
        \section{Method}
        We train with \revised{balanced batches} \deletedtext{legacy unshuffled batches} and
        \textcolor{red}{log truncation rates} for every arm.
        \end{document}
        """,
        encoding="utf-8",
    )
    ok = _run(
        "--manuscript", str(clean),
        "--response", str(resp),
        "--redline", str(redline_ok),
        "--json",
    )
    assert ok.returncode == 0
    assert json.loads(ok.stdout)["summary"]["redline_matched"] is True

    redline_bad = tmp_path / "redline_bad.tex"
    redline_bad.write_text(
        r"""
        \begin{document}
        \section{Method}
        We train with \revised{unbalanced batches} and log truncation rates for every arm.
        \end{document}
        """,
        encoding="utf-8",
    )
    bad = _run(
        "--manuscript", str(clean),
        "--response", str(resp),
        "--redline", str(redline_bad),
        "--json",
    )
    assert bad.returncode == 1
    data = json.loads(bad.stdout)
    assert data["summary"]["redline_matched"] is False
    assert any(v["code"] == "REDLINE_MANUSCRIPT_MISMATCH" for v in data["violations"])


# ---------------------------------------------------------------------------
# 6b. V11-03 regressions: nested \include, \\\ macros, [opt] args, unclosed {
# ---------------------------------------------------------------------------


def test_nested_include_resolves_from_main_doc_root_with_parent_fallback(tmp_path: Path):
    sections_dir = tmp_path / "sections"
    sections_dir.mkdir()
    (sections_dir / "ablation.tex").write_text(
        "Ablation shows a 3.2 point gain.\n",
        encoding="utf-8",
    )
    (sections_dir / "local_helper.tex").write_text(
        "Local helper note from sections dir.\n",
        encoding="utf-8",
    )
    (sections_dir / "intro.tex").write_text(
        "Intro text.\n\\include{sections/ablation}\n\\input{local_helper}\n",
        encoding="utf-8",
    )
    main = tmp_path / "main.tex"
    main.write_text(
        "\\documentclass{article}\n\\begin{document}\n\\input{sections/intro}\n\\end{document}\n",
        encoding="utf-8",
    )
    resp = tmp_path / "resp.tex"
    resp.write_text(
        r"""
        \begin{document}
        \ReviewerComment{Include ablation and helper details.}
        \AuthorResponse{Added both subsections.}
        \RevisedExcerpt{Ablation shows a 3.2 point gain.}
        \revtext{Local helper note from sections dir.}
        \end{document}
        """,
        encoding="utf-8",
    )
    res = _run("--manuscript", str(main), "--response", str(resp), "--expected-comments", "1", "--json")
    assert res.returncode == 0, res.stdout + res.stderr
    payload = json.loads(res.stdout)
    assert payload["passed"] is True
    assert payload["summary"]["n_excerpts"] == 2


def test_macros_immediately_after_latex_linebreak_are_not_escaped(tmp_path: Path):
    manuscript = tmp_path / "main.tex"
    manuscript.write_text(
        "\\begin{document}\nFirst line\\\\\nSecond line stays clean.\n\\end{document}\n",
        encoding="utf-8",
    )

    # \\\RevisedExcerpt{FABRICATED} after \\ must be caught (exit 1),
    # and \\\ReviewerComment / \\\AuthorResponse after \\ must still be counted.
    resp_fab = tmp_path / "resp_fab.tex"
    resp_fab.write_text(
        "\\begin{document}\n"
        "Header\\\\\\ReviewerComment{Check line breaks.}\n"
        "Break\\\\\\AuthorResponse{Verified.}\n"
        "Break\\\\\\RevisedExcerpt{FABRICATED}\n"
        "\\end{document}\n",
        encoding="utf-8",
    )
    res_fab = _run(
        "--manuscript", str(manuscript),
        "--response", str(resp_fab),
        "--expected-comments", "1",
        "--json",
    )
    assert res_fab.returncode == 1
    fab_payload = json.loads(res_fab.stdout)
    assert fab_payload["passed"] is False
    assert fab_payload["summary"]["n_comments"] == 1
    assert fab_payload["summary"]["n_responses"] == 1
    assert [v["code"] for v in fab_payload["violations"]] == ["QUOTE_NOT_IN_MANUSCRIPT"]

    # \\\deletedtext{...} and \\\revised{...} right after \\ in redline must strip cleanly
    resp_ok = tmp_path / "resp_ok.tex"
    resp_ok.write_text(
        "\\begin{document}\n"
        "Header\\\\\\ReviewerComment{Check line breaks.}\n"
        "Break\\\\\\AuthorResponse{Verified.}\n"
        "Break\\\\\\RevisedExcerpt{Second line stays clean.}\n"
        "\\end{document}\n",
        encoding="utf-8",
    )
    redline = tmp_path / "redline.tex"
    redline.write_text(
        "\\begin{document}\n"
        "First line\\\\\\deletedtext{removed old text}\n"
        "\\revised{Second line stays clean.}\n"
        "\\end{document}\n",
        encoding="utf-8",
    )
    res_ok = _run(
        "--manuscript", str(manuscript),
        "--response", str(resp_ok),
        "--redline", str(redline),
        "--expected-comments", "1",
        "--json",
    )
    assert res_ok.returncode == 0, res_ok.stdout + res_ok.stderr
    assert json.loads(res_ok.stdout)["summary"]["redline_matched"] is True

    # Also verify \\\revised{...} right after \\ preserves the \\ line break
    manuscript_inline = tmp_path / "main_inline.tex"
    manuscript_inline.write_text(
        "\\begin{document}\nFirst line\\\\Second line stays clean.\n\\end{document}\n",
        encoding="utf-8",
    )
    redline_rev = tmp_path / "redline_rev.tex"
    redline_rev.write_text(
        "\\begin{document}\n"
        "First line\\\\\\revised{Second line stays clean.}\n"
        "\\end{document}\n",
        encoding="utf-8",
    )
    res_rev = _run(
        "--manuscript", str(manuscript_inline),
        "--response", str(resp_ok),
        "--redline", str(redline_rev),
        "--expected-comments", "1",
        "--json",
    )
    assert res_rev.returncode == 0, res_rev.stdout + res_rev.stderr
    assert json.loads(res_rev.stdout)["summary"]["redline_matched"] is True


def test_redline_optional_bracket_args_on_textcolor_and_color(tmp_path: Path):
    clean = tmp_path / "clean.tex"
    clean.write_text(
        "\\begin{document}\nWe adopt RGB highlights and adaptive steps.\n\\end{document}\n",
        encoding="utf-8",
    )
    resp = tmp_path / "resp.tex"
    resp.write_text(
        "\\ReviewerComment{C1}\\AuthorResponse{R1}\\RevisedExcerpt{adaptive steps.}\n",
        encoding="utf-8",
    )
    redline = tmp_path / "redline.tex"
    redline.write_text(
        "\\begin{document}\n"
        "We adopt \\textcolor[RGB]{0,0,255}{RGB highlights} and "
        "\\color[RGB]{0,0,255}adaptive \\revised[id=R1]{steps}.\n"
        "\\end{document}\n",
        encoding="utf-8",
    )
    res = _run(
        "--manuscript", str(clean),
        "--response", str(resp),
        "--redline", str(redline),
        "--json",
    )
    assert res.returncode == 0, res.stdout + res.stderr
    assert json.loads(res.stdout)["summary"]["redline_matched"] is True


def test_unclosed_macro_brace_fails_loudly(tmp_path: Path):
    clean = tmp_path / "clean.tex"
    clean.write_text("\\begin{document}Valid text.\\end{document}\n", encoding="utf-8")

    for macro in ("RevisedExcerpt", "revtext"):
        bad_resp = tmp_path / f"unclosed_{macro}.tex"
        bad_resp.write_text(
            f"\\ReviewerComment{{C1}}\\AuthorResponse{{R1}}\\{macro}{{unclosed brace\n",
            encoding="utf-8",
        )
        res = _run("--manuscript", str(clean), "--response", str(bad_resp), "--json")
        assert res.returncode == 2, res.stdout + res.stderr
        payload = json.loads(res.stdout)
        assert payload["passed"] is False
        assert "Unclosed" in payload["error"]
        assert macro in payload["error"]

    ok_resp = tmp_path / "ok_resp.tex"
    ok_resp.write_text(
        "\\ReviewerComment{C1}\\AuthorResponse{R1}\\RevisedExcerpt{Valid text.}\n",
        encoding="utf-8",
    )
    bad_redline = tmp_path / "unclosed_textcolor.tex"
    bad_redline.write_text(
        "\\begin{document}\\textcolor[RGB]{0,0,255}{unclosed\\end{document}\n",
        encoding="utf-8",
    )
    res_red = _run(
        "--manuscript", str(clean),
        "--response", str(ok_resp),
        "--redline", str(bad_redline),
        "--json",
    )
    assert res_red.returncode == 2, res_red.stdout + res_red.stderr
    assert "Unclosed" in json.loads(res_red.stdout)["error"]


# ---------------------------------------------------------------------------
# 6c. V12-01 regressions: comment-safe include expansion & root confinement
# ---------------------------------------------------------------------------


def test_comment_lines_including_reviewer_anchors_do_not_expand_includes(tmp_path: Path):
    project_dir = tmp_path / "project"
    project_dir.mkdir()
    outside = tmp_path / "outside_secret.tex"
    outside.write_text(
        "\\ReviewerComment{INJECTED_OUTSIDE_COMMENT}\n"
        "\\AuthorResponse{INJECTED_OUTSIDE_RESPONSE}\n",
        encoding="utf-8",
    )

    clean = project_dir / "main.tex"
    clean.write_text(
        "\\begin{document}\n"
        "% \\input{/etc/hosts}\n"
        "Our method improves accuracy across all seeds.\n"
        "\\end{document}\n",
        encoding="utf-8",
    )
    resp = project_dir / "resp.tex"
    resp.write_text(
        "\\begin{document}\n"
        "% \\input{/etc/hosts}\n"
        "Intro line\\\\% \\include{../../etc/passwd}\n"
        "% REVIEWER: 1 \\input{/etc/hosts}\n"
        "% REVIEWER: 1 \\input{../outside_secret}\n"
        "\\ReviewerComment{Clarify seed variance.}\n"
        "\\AuthorResponse{Reported variance across seeds.}\n"
        "\\RevisedExcerpt{Our method improves accuracy across all seeds.}\n"
        "\\end{document}\n",
        encoding="utf-8",
    )

    res = _run(
        "--manuscript", str(clean),
        "--response", str(resp),
        "--reviewer-counts", "1:1",
        "--json",
    )
    assert res.returncode == 0, res.stdout + res.stderr
    payload = json.loads(res.stdout)
    assert payload["passed"] is True
    assert payload["summary"]["n_comments"] == 1
    assert payload["summary"]["n_responses"] == 1
    assert payload["summary"]["reviewer_counts"] == {
        "1": {"comments": 1, "responses": 1},
    }


def test_include_escaping_project_root_fails_with_exit_2(tmp_path: Path):
    project_dir = tmp_path / "project"
    sections_dir = project_dir / "sections"
    sections_dir.mkdir(parents=True)

    outside = tmp_path / "outside.tex"
    outside.write_text("Leaked outside content.\n", encoding="utf-8")
    (project_dir / "shared.tex").write_text("Shared inside root.\n", encoding="utf-8")

    resp = project_dir / "resp.tex"
    resp.write_text(
        "\\ReviewerComment{C1}\\AuthorResponse{R1}\\RevisedExcerpt{Shared inside root.}\n",
        encoding="utf-8",
    )

    # Legitimate relative '..' that stays inside project_dir must still succeed
    (sections_dir / "sub_ok.tex").write_text("\\input{../shared}\n", encoding="utf-8")
    main_ok = project_dir / "main_ok.tex"
    main_ok.write_text("\\begin{document}\\input{sections/sub_ok}\\end{document}\n", encoding="utf-8")
    ok_res = _run("--manuscript", str(main_ok), "--response", str(resp), "--json")
    assert ok_res.returncode == 0, ok_res.stdout + ok_res.stderr

    # Absolute path, '../../etc/passwd', relative '../outside', nested escape, and symlink escape
    (sections_dir / "sub_escape.tex").write_text("\\include{../../outside}\n", encoding="utf-8")
    symlink_target = project_dir / "symlink_outside.tex"
    symlink_target.symlink_to(outside)

    escape_cases = [
        ("abs_hosts", "\\begin{document}\\input{/etc/hosts}\\end{document}\n"),
        ("rel_etc_passwd", "\\begin{document}\\include{../../etc/passwd}\\end{document}\n"),
        ("rel_outside", "\\begin{document}\\input{../outside}\\end{document}\n"),
        ("nested_escape", "\\begin{document}\\input{sections/sub_escape}\\end{document}\n"),
        ("symlink_escape", "\\begin{document}\\input{symlink_outside}\\end{document}\n"),
    ]
    for name, content in escape_cases:
        bad_main = project_dir / f"main_{name}.tex"
        bad_main.write_text(content, encoding="utf-8")
        res = _run("--manuscript", str(bad_main), "--response", str(resp), "--json")
        assert res.returncode == 2, f"{name}: expected exit 2, got {res.returncode}: {res.stdout}"
        payload = json.loads(res.stdout)
        assert payload["passed"] is False
        assert "escapes" in payload["error"].lower()


# ---------------------------------------------------------------------------
# 7. Skill governance, templates & hygiene checks
# ---------------------------------------------------------------------------


def test_skill_governance_templates_and_hygiene():
    skill_text = SKILL_MD.read_text(encoding="utf-8")
    playbook_text = PLAYBOOK_MD.read_text(encoding="utf-8")
    fm, lines = _parse_frontmatter(skill_text)

    assert len(lines) <= 180, f"SKILL.md exceeded 180 lines: {len(lines)}"
    assert fm["name"] == "mock-review-and-rebuttal"
    desc = fm["description"]
    assert desc, "SKILL.md description must not be empty"
    assert len(desc) <= 150, f"SKILL.md description exceeded 150 chars ({len(desc)}): {desc}"

    # Required governance & anti-fabrication markers
    for doc in (skill_text, playbook_text):
        assert "同上下文模拟，不保证互盲" in doc
        assert "REPORTED_DONE_UNVERIFIED" in doc
        assert "VERIFIED_DONE" in doc
        assert "CLARIFY_EXISTING" in doc
        assert "Major Concern" in doc
        assert "Minor Comment" in doc
        assert "Blocking" in doc
        assert "Blind Reviewer" in doc
        assert "out of scope" in doc
        assert "audit_paper.py" in doc
        assert "audit_rebuttal.py" in doc

    # Zero leakage of internal experiment-phase gate tokens, spam links, or non-ML domain bloat
    forbidden_tokens = [
        "GO_PLAN",
        "GO_SMOKE",
        "GO_FULL",
        "GO_CLOSEOUT",
        "STOP & FIX",
        "natureskills.cn",
        "apiciyuan.top",
        "mp.weixin.qq.com",
        "utm_source",
        "editorial criteria and processes.md",
        "hydrology",
        "muffle furnace",
        "ARRIVE",
        "CONSORT",
    ]
    for path in (SKILL_MD, PLAYBOOK_MD, *TEMPLATES):
        content = path.read_text(encoding="utf-8")
        for token in forbidden_tokens:
            assert token not in content, f"Forbidden token {token!r} found in {path.name}"

    # Every .tex template must have Apache-2.0 attribution + modifications at line 1
    for tpl in TEMPLATES:
        tpl_lines = tpl.read_text(encoding="utf-8").splitlines()
        header = "\n".join(tpl_lines[:5])
        assert tpl_lines[0].startswith("%")
        assert "Yuan1z0825/nature-skills" in header
        assert "3f036d8" in header
        assert "Apache License 2.0" in header
        assert "Modifications:" in header
