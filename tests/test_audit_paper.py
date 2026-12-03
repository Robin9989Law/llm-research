"""Tests for skills/experiment-redline-audit/scripts/audit_paper.py."""

from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = REPO_ROOT / "skills" / "experiment-redline-audit" / "scripts" / "audit_paper.py"


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
    )


def test_executable_permissions_and_shebang():
    assert SCRIPT.is_file()
    assert os.access(SCRIPT, os.X_OK)
    mode = stat.S_IMODE(SCRIPT.stat().st_mode)
    assert mode & 0o111 == 0o111
    first_line = SCRIPT.read_text(encoding="utf-8").splitlines()[0]
    assert first_line == "#!/usr/bin/env python3"


# ---------------------------------------------------------------------------
# tex-sync
# ---------------------------------------------------------------------------


def test_tex_sync_macros_withdrawn_boundaries_and_strict_table_numbers(tmp_path: Path):
    metrics_path = tmp_path / "metrics.json"
    metrics_path.write_text(
        json.dumps({"AccMain": 85.34, "ExactLoss": {"value": 0.4267, "decimals": 3}}),
        encoding="utf-8",
    )
    macros_path = tmp_path / "generated" / "numbers.tex"

    # Valid LaTeX containing layout dimensions, model versions, stats/hyperparams, years, citations
    clean_tex = tmp_path / "clean.tex"
    clean_tex.write_text(
        r"""
        \includegraphics[width=0.48\linewidth]{fig1.pdf}
        We evaluate Qwen2.5 and Llama-3.1-8B in 2024 with lr = 0.001 and $p<0.05$ \cite{smith2024}.
        In Table 1, see [1, 2] for details; our method achieves \AccMain{} with width 1.0\textwidth.
        % 85 in comment should not trigger withdrawn check
        We obtain 85.3 points on the benchmark.
        """,
        encoding="utf-8",
    )

    # Note: --withdrawn-numbers 85 must NOT match 85.3, and --strict-table-numbers is NOT on yet
    res_macros = _run(
        "tex-sync",
        "--metrics", str(metrics_path),
        "--tex-files", str(clean_tex),
        "--write-macros", str(macros_path),
        "--withdrawn-numbers", "85",
        "--json",
    )
    assert res_macros.returncode == 0
    d_macros = json.loads(res_macros.stdout)
    assert d_macros["passed"] is True
    assert macros_path.is_file()
    macros_text = macros_path.read_text(encoding="utf-8")
    assert r"\newcommand{\AccMain}{85.3}" in macros_text
    assert r"\newcommand{\ExactLoss}{0.427}" in macros_text

    # Now remove raw 85.3 and verify --strict-table-numbers passes with 0.48\linewidth, Qwen2.5, p<0.05, 2024, [1, 2]
    strict_clean_tex = tmp_path / "strict_clean.tex"
    strict_clean_tex.write_text(
        r"""
        \begin{table}[t]
        \centering
        \begin{tabular}{p{0.48\linewidth}cc}
        Model & Acc & Notes \\
        Qwen2.5 & \AccMain & $p<0.05$ \\
        Llama-3.1 & \AccMain & lr = 0.001, 2024 \cite{smith2024} \\
        \end{tabular}
        \end{table}
        In Table 1 [1, 2], we report \AccMain{} using 0.48\linewidth.
        """,
        encoding="utf-8",
    )
    res_strict_ok = _run(
        "tex-sync",
        "--tex-files", str(strict_clean_tex),
        "--strict-table-numbers",
        "--json",
    )
    assert res_strict_ok.returncode == 0
    assert json.loads(res_strict_ok.stdout)["passed"] is True

    # Un-macroed number in table MUST fail under --strict-table-numbers
    strict_bad_tex = tmp_path / "strict_bad.tex"
    strict_bad_tex.write_text(
        r"""
        \begin{tabular}{lc}
        Qwen2.5 & 85.3 \\
        \end{tabular}
        """,
        encoding="utf-8",
    )
    res_strict_bad = _run(
        "tex-sync", "--tex-files", str(strict_bad_tex), "--strict-table-numbers", "--json"
    )
    assert res_strict_bad.returncode == 1
    assert any(v["rule"] == "strict_table_number" and v["token"] == "85.3" for v in json.loads(res_strict_bad.stdout)["violations"])

    # Standalone withdrawn 85 and TODO must fail
    bad_withdrawn = tmp_path / "withdrawn.tex"
    bad_withdrawn.write_text("Old accuracy was 85 percent. TODO: update.\n", encoding="utf-8")
    res_w = _run("tex-sync", "--tex-files", str(bad_withdrawn), "--withdrawn-numbers", "85", "--json")
    assert res_w.returncode == 1
    rules = {v["rule"] for v in json.loads(res_w.stdout)["violations"]}
    assert rules == {"blacklist", "withdrawn_number"}

    # NaN in metrics.json -> exit 2
    nan_metrics = tmp_path / "nan.json"
    nan_metrics.write_text('{"AccMain": NaN}', encoding="utf-8")
    assert _run("tex-sync", "--metrics", str(nan_metrics), "--tex-files", str(clean_tex)).returncode == 2


# ---------------------------------------------------------------------------
# bib-check
# ---------------------------------------------------------------------------


def test_bib_check_all_entry_types_nested_braces_comments_and_duplicates(tmp_path: Path):
    bib_path = tmp_path / "refs.bib"
    bib_path.write_text(
        r"""
        % Leading comment @fake{bad,
        @preamble{ "\newcommand{\noop}[1]{}" }
        @string{ jmlr = "JMLR" }
        @comment{ ignored entry }

        @phdthesis{doe2024thesis,
          author = "M{\"u}ller, Jane and \"Quoted\" Doe",
          title = {Nested {Braces {Inside} Title}},
          school = {ETH Zurich},
          year = 2024,
        }

        @online{web2025,
          author = {OpenAI},
          title = {Spec with % percent inside braces},
          url = {https://example.com/a%20b},
          year = 2025
        }
        """,
        encoding="utf-8",
    )

    tex_path = tmp_path / "main.tex"
    tex_path.write_text(
        r"""
        See \citep[see][p.~10]{doe2024thesis, web2025} and \parencite{web2025}.
        Also \nocite{*}.
        % Commented out citation should be skipped: \cite{nonexistent_in_comment}
        Literal 50\% followed by comment % \cite{also_skipped}
        """,
        encoding="utf-8",
    )

    res_ok = _run("bib-check", "--bib", str(bib_path), "--tex-files", str(tex_path), "--json")
    assert res_ok.returncode == 0
    d_ok = json.loads(res_ok.stdout)
    assert d_ok["passed"] is True
    assert d_ok["n_entries"] == 2
    assert d_ok["duplicate_keys"] == []
    assert d_ok["missing_keys"] == []

    # Missing citation key -> exit 1
    tex_missing = tmp_path / "missing.tex"
    tex_missing.write_text(r"Compare \textcite{doe2024thesis,ghost2026}.", encoding="utf-8")
    res_miss = _run("bib-check", "--bib", str(bib_path), "--tex-files", str(tex_missing), "--json")
    assert res_miss.returncode == 1
    assert json.loads(res_miss.stdout)["missing_keys"] == ["ghost2026"]

    # Duplicate key in .bib -> exit 1
    dup_bib = tmp_path / "dup.bib"
    dup_bib.write_text(
        """
        @article{k1, title={A}, year={2024}}
        @inproceedings{k1, title={B}, year={2025}}
        """,
        encoding="utf-8",
    )
    res_dup = _run("bib-check", "--bib", str(dup_bib), "--tex-files", str(tex_path), "--json")
    assert res_dup.returncode == 1
    assert json.loads(res_dup.stdout)["duplicate_keys"] == ["k1"]

    # Unclosed brace -> exit 2
    bad_bib = tmp_path / "bad.bib"
    bad_bib.write_text("@article{k1, title={Unclosed", encoding="utf-8")
    assert _run("bib-check", "--bib", str(bad_bib), "--tex-files", str(tex_path)).returncode == 2


# ---------------------------------------------------------------------------
# svg-check
# ---------------------------------------------------------------------------


def test_svg_check_ignores_axis_ticks_and_validates_annotated_elements(tmp_path: Path):
    metrics = tmp_path / "metrics.json"
    metrics.write_text(json.dumps({"ours": 85.3, "base": 79.1}), encoding="utf-8")

    svg_ok = tmp_path / "fig_ok.svg"
    svg_ok.write_text(
        """<?xml version="1.0" encoding="UTF-8"?>
        <svg xmlns="http://www.w3.org/2000/svg">
          <g class="axis">
            <text>0</text><text>50</text><text>100</text><text>2024</text>
          </g>
          <g class="legend"><text>1</text><text>2</text></g>
          <text data-metric="ours">85.3</text>
          <rect data-series="base" data-value="79.100000" />
        </svg>
        """,
        encoding="utf-8",
    )
    res_ok = _run("svg-check", "--metrics", str(metrics), "--svg-files", str(svg_ok), "--json")
    assert res_ok.returncode == 0
    d_ok = json.loads(res_ok.stdout)
    assert d_ok["passed"] is True
    assert d_ok["checked_elements"] == 2

    # Mismatch on data-metric -> exit 1
    svg_bad = tmp_path / "fig_bad.svg"
    svg_bad.write_text(
        """<?xml version="1.0" encoding="UTF-8"?>
        <svg xmlns="http://www.w3.org/2000/svg">
          <text>2024</text>
          <text data-metric="ours">85.4</text>
        </svg>
        """,
        encoding="utf-8",
    )
    res_bad = _run("svg-check", "--metrics", str(metrics), "--svg-files", str(svg_bad), "--json")
    assert res_bad.returncode == 1
    assert json.loads(res_bad.stdout)["mismatches"][0]["metric"] == "ours"

    # Malformed SVG XML -> exit 2
    svg_corrupt = tmp_path / "corrupt.svg"
    svg_corrupt.write_text("<svg><text></svg>", encoding="utf-8")
    assert _run("svg-check", "--metrics", str(metrics), "--svg-files", str(svg_corrupt)).returncode == 2


# ---------------------------------------------------------------------------
# claim-hygiene
# ---------------------------------------------------------------------------


def test_claim_hygiene_firewall_exploratory_labels_and_vague_words(tmp_path: Path):
    # 1. Exploration firewall: 1.00 must NOT match 11.00; exempt & bib_text work
    explore_file = tmp_path / "explore.md"
    explore_file.write_text("Pilot run gave 1.00 and 73.42, also 12.34 from Smith (2024).\n", encoding="utf-8")
    bib_file = tmp_path / "bib.txt"
    bib_file.write_text("Smith 2024 reported 12.34.\n", encoding="utf-8")

    frozen_ok = tmp_path / "frozen_ok.tex"
    frozen_ok.write_text("Table reports 11.00 and reference baseline 12.34.\n", encoding="utf-8")
    res_fw_ok = _run(
        "claim-hygiene", "--exploration-firewall",
        "--explore-files", str(explore_file),
        "--frozen-files", str(frozen_ok),
        "--bib-text", str(bib_file),
        "--json",
    )
    assert res_fw_ok.returncode == 0
    assert json.loads(res_fw_ok.stdout)["passed"] is True

    frozen_leak = tmp_path / "frozen_leak.tex"
    frozen_leak.write_text("Our table shows 1.00 improvement.\n", encoding="utf-8")
    res_fw_leak = _run(
        "claim-hygiene", "--exploration-firewall",
        "--explore-files", str(explore_file),
        "--frozen-files", str(frozen_leak),
        "--json",
    )
    assert res_fw_leak.returncode == 1
    assert json.loads(res_fw_leak.stdout)["violations"][0]["token"] == "1.00"

    # 2. Exploratory labels (bilingual EN/ZH)
    draft_ok = tmp_path / "draft_ok.md"
    draft_ok.write_text(
        "我们将 {{result:pilot_acc}} 标为探索性，不纳入主结论。In an exploratory analysis, {{result:sub_f1}} reaches 0.72.\n",
        encoding="utf-8",
    )
    res_lbl_ok = _run(
        "claim-hygiene", "--check-exploratory-labels",
        "--draft-files", str(draft_ok),
        "--keys", "pilot_acc,sub_f1",
        "--json",
    )
    assert res_lbl_ok.returncode == 0

    draft_bad = tmp_path / "draft_bad.md"
    draft_bad.write_text("主结果中 {{result:pilot_acc}} 达到了 0.85。\n", encoding="utf-8")
    assert _run(
        "claim-hygiene", "--check-exploratory-labels",
        "--draft-files", str(draft_bad),
        "--keys", "pilot_acc",
        "--json",
    ).returncode == 1

    # 3. Vague words (opt-in): "strongly" must NOT trigger "strong"; "显著提升 (p < 0.01)" allowed
    wording_ok = tmp_path / "wording_ok.md"
    wording_ok.write_text(
        "The model strongly correlates with accuracy and 显著提升 (p < 0.01).\n",
        encoding="utf-8",
    )
    assert _run(
        "claim-hygiene", "--check-vague-words", "--files", str(wording_ok), "--json"
    ).returncode == 0

    wording_bad = tmp_path / "wording_bad.md"
    wording_bad.write_text("We observe a strong gain and 显著提升 without statistics.\n", encoding="utf-8")
    res_w_bad = _run("claim-hygiene", "--check-vague-words", "--files", str(wording_bad), "--json")
    assert res_w_bad.returncode == 1
    flagged = {v["word"] for v in json.loads(res_w_bad.stdout)["violations"]}
    assert flagged == {"strong", "显著提升"}


def test_f01_strict_table_numbers_nested_standalone_and_model_versions(tmp_path: Path):
    # Standalone tabular with integer must fail; GPT-4o / Llama-3.1-8B / Qwen2.5-72B must NOT false-flag
    standalone_bad = tmp_path / "standalone_bad.tex"
    standalone_bad.write_text(
        r"""
        \begin{tabular}{lc}
        Model & Score \\
        GPT-4o & \AccMain \\
        Llama-3.1-8B & 85 \\
        \end{tabular}
        """,
        encoding="utf-8",
    )
    res_standalone = _run(
        "tex-sync", "--tex-files", str(standalone_bad), "--strict-table-numbers", "--json"
    )
    assert res_standalone.returncode == 1
    tokens = [
        v["token"]
        for v in json.loads(res_standalone.stdout)["violations"]
        if v["rule"] == "strict_table_number"
    ]
    assert tokens == ["85"]

    # Double sub-tabular inside \begin{table} + trailing \caption must all be scanned
    double_tbl = tmp_path / "double_tbl.tex"
    double_tbl.write_text(
        r"""
        \begin{table}[t]
        \begin{tabular}{lc}
        GPT-4o & \AccMain \\
        \end{tabular}
        \begin{tabularx}{0.8\linewidth}[t]{p{0.4\linewidth}X}
        Qwen2.5-72B & 77 \\
        \end{tabularx}
        \caption{Overall score reaches 91 on this split.}
        \end{table}
        """,
        encoding="utf-8",
    )
    res_double = _run(
        "tex-sync", "--tex-files", str(double_tbl), "--strict-table-numbers", "--json"
    )
    assert res_double.returncode == 1
    tokens_double = [
        v["token"]
        for v in json.loads(res_double.stdout)["violations"]
        if v["rule"] == "strict_table_number"
    ]
    assert tokens_double == ["77", "91"]

    # Clean table with GPT-4o, Llama-3.1-8B, Qwen2.5-72B, 500M, 32k, wraptable, tabular* passes
    clean_models = tmp_path / "clean_models.tex"
    clean_models.write_text(
        r"""
        \begin{wraptable}[10]{r}{0.45\textwidth}
        \begin{tabular*}{0.9\textwidth}[t]{lcc}
        GPT-4o & Llama-3.1-8B & \AccMain \\
        Qwen2.5-72B & 500M & 32k \\
        \end{tabular*}
        \end{wraptable}
        """,
        encoding="utf-8",
    )
    res_clean = _run(
        "tex-sync", "--tex-files", str(clean_models), "--strict-table-numbers", "--json"
    )
    assert res_clean.returncode == 0
    assert json.loads(res_clean.stdout)["passed"] is True


def test_f02_svg_check_compound_key_no_fallback_and_empty_svg_gate(tmp_path: Path):
    metrics = tmp_path / "metrics.json"
    metrics.write_text(
        json.dumps({"s1": {"acc": 80.0}, "s2": {"acc": 90.0}}),
        encoding="utf-8",
    )

    # Compound lookup works for exact match s2.acc
    svg_ok = tmp_path / "compound_ok.svg"
    svg_ok.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg">'
        '<text data-series="s2" data-metric="acc">90.0</text>'
        "</svg>",
        encoding="utf-8",
    )
    res_ok = _run("svg-check", "--metrics", str(metrics), "--svg-files", str(svg_ok), "--json")
    assert res_ok.returncode == 0

    # s3.acc must NOT fall back to bare acc (even if value matches s1.acc)
    svg_s3 = tmp_path / "compound_s3.svg"
    svg_s3.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg">'
        '<text data-series="s3" data-metric="acc">80.0</text>'
        "</svg>",
        encoding="utf-8",
    )
    res_s3 = _run("svg-check", "--metrics", str(metrics), "--svg-files", str(svg_s3), "--json")
    assert res_s3.returncode == 1
    assert json.loads(res_s3.stdout)["mismatches"][0]["reason"] == "unknown_metric"

    # Ambiguous bare data-metric="acc" (without data-series) must NOT silently pick s1.acc
    svg_bare = tmp_path / "bare_ambiguous.svg"
    svg_bare.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg">'
        '<text data-metric="acc">80.0</text>'
        "</svg>",
        encoding="utf-8",
    )
    res_bare = _run("svg-check", "--metrics", str(metrics), "--svg-files", str(svg_bare), "--json")
    assert res_bare.returncode == 1
    assert json.loads(res_bare.stdout)["mismatches"][0]["reason"] == "unknown_metric"

    # Even with a single nested series, data-series="s3" data-metric="acc" must NOT fall back
    single_metrics = tmp_path / "single_metrics.json"
    single_metrics.write_text(json.dumps({"s1": {"acc": 80.0}}), encoding="utf-8")
    res_single_s3 = _run(
        "svg-check", "--metrics", str(single_metrics), "--svg-files", str(svg_s3), "--json"
    )
    assert res_single_s3.returncode == 1
    assert json.loads(res_single_s3.stdout)["mismatches"][0]["reason"] == "unknown_metric"

    # 0 annotated elements fails by default, passes with --allow-empty
    svg_empty = tmp_path / "empty.svg"
    svg_empty.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg"><text>2024</text></svg>',
        encoding="utf-8",
    )
    res_empty_fail = _run(
        "svg-check", "--metrics", str(metrics), "--svg-files", str(svg_empty), "--json"
    )
    assert res_empty_fail.returncode == 1
    d_empty_fail = json.loads(res_empty_fail.stdout)
    assert d_empty_fail["passed"] is False
    assert d_empty_fail["checked_elements"] == 0
    assert d_empty_fail["mismatches"][0]["reason"] == "no_annotated_elements"

    res_empty_ok = _run(
        "svg-check",
        "--metrics",
        str(metrics),
        "--svg-files",
        str(svg_empty),
        "--allow-empty",
        "--json",
    )
    assert res_empty_ok.returncode == 0
    assert json.loads(res_empty_ok.stdout)["passed"] is True


def test_f04_and_nonblocking_fixes(tmp_path: Path):
    # 1. bib-check single-arg \cite{k_phd} {\em emphasis text} must not capture emphasis text
    bib = tmp_path / "refs.bib"
    bib.write_text(
        "@phdthesis{k_phd, title={T}, author={A}, school={S}, year={2024}}\n"
        "@article{a, title={A}, author={B}, journal={J}, year={2024}}\n"
        "@article{b, title={B}, author={C}, journal={J}, year={2024}}\n",
        encoding="utf-8",
    )
    tex_cite = tmp_path / "cite_em.tex"
    tex_cite.write_text(
        r"See \cite{k_phd} {\em emphasis text}, \cite{a, b}, and \citep[pre][post]{a}.",
        encoding="utf-8",
    )
    res_bib = _run("bib-check", "--bib", str(bib), "--tex-files", str(tex_cite), "--json")
    assert res_bib.returncode == 0
    assert json.loads(res_bib.stdout)["missing_keys"] == []

    # 2. Numeric boundaries: 85x3 & \vspace{12.5pt} exempted; 85%, 85\%, (85) caught
    tex_units = tmp_path / "units.tex"
    tex_units.write_text(r"Grid 85x3 and \vspace{12.5pt} are layout/dims.", encoding="utf-8")
    assert (
        _run("tex-sync", "--tex-files", str(tex_units), "--withdrawn-numbers", "85", "--json").returncode
        == 0
    )

    for leak_text in ("Score is 85%.", r"Score is 85\%.", "Score is (85).", "Score is 85.3."):
        p_leak = tmp_path / "leak_num.tex"
        p_leak.write_text(leak_text, encoding="utf-8")
        expected_tok = "85.3" if "85.3" in leak_text else "85"
        res_num = _run(
            "tex-sync", "--tex-files", str(p_leak), "--withdrawn-numbers", expected_tok, "--json"
        )
        assert res_num.returncode == 1

    explore_units = tmp_path / "explore_units.tex"
    explore_units.write_text(r"\vspace{12.5pt} and 12.5em should be ignored.", encoding="utf-8")
    frozen_units = tmp_path / "frozen_units.tex"
    frozen_units.write_text("Value is 12.5 here.\n", encoding="utf-8")
    assert (
        _run(
            "claim-hygiene",
            "--exploration-firewall",
            "--explore-files",
            str(explore_units),
            "--frozen-files",
            str(frozen_units),
            "--json",
        ).returncode
        == 0
    )

    # 3. Case-insensitive blacklist: Pending, todo, tbd
    for word in ("Pending", "todo", "tbd"):
        p_bl = tmp_path / f"bl_{word}.tex"
        p_bl.write_text(f"Status: {word}.\n", encoding="utf-8")
        res_bl = _run("tex-sync", "--tex-files", str(p_bl), "--json")
        assert res_bl.returncode == 1
        assert any(v["rule"] == "blacklist" for v in json.loads(res_bl.stdout)["violations"])

    # 4. English exploratory negation ("no longer exploratory", "not exploratory")
    for neg_sent in (
        "This is no longer exploratory for {{result:pilot_acc}}.",
        "The finding {{result:pilot_acc}} is not exploratory.",
    ):
        p_neg = tmp_path / "neg_exp.md"
        p_neg.write_text(neg_sent + "\n", encoding="utf-8")
        res_neg = _run(
            "claim-hygiene",
            "--check-exploratory-labels",
            "--draft-files",
            str(p_neg),
            "--keys",
            "pilot_acc",
            "--json",
        )
        assert res_neg.returncode == 1
        assert json.loads(res_neg.stdout)["violations"][0]["rule"] == "exploratory_negated"

    # 5. Negated primary-result phrases in exploratory sentences must NOT false-flag
    p_neg_prim = tmp_path / "neg_prim.md"
    p_neg_prim.write_text(
        "我们将 {{result:pilot_acc}} 标为探索性，不纳入主结果。"
        "In an exploratory check, {{result:sub_f1}} is not a primary result.\n",
        encoding="utf-8",
    )
    res_neg_prim = _run(
        "claim-hygiene",
        "--check-exploratory-labels",
        "--draft-files",
        str(p_neg_prim),
        "--keys",
        "pilot_acc,sub_f1",
        "--json",
    )
    assert res_neg_prim.returncode == 0
    assert json.loads(res_neg_prim.stdout)["passed"] is True

    # 6. Non-existent path-like --bib-text -> exit 2; raw string --bib-text still works
    res_missing_bib = _run(
        "claim-hygiene",
        "--exploration-firewall",
        "--explore-files",
        str(explore_units),
        "--frozen-files",
        str(frozen_units),
        "--bib-text",
        str(tmp_path / "nonexistent.bib"),
        "--json",
    )
    assert res_missing_bib.returncode == 2

    res_raw_bib = _run(
        "claim-hygiene",
        "--exploration-firewall",
        "--explore-files",
        str(explore_units),
        "--frozen-files",
        str(frozen_units),
        "--bib-text",
        "Smith 2024 reported 12.34.",
        "--json",
    )
    assert res_raw_bib.returncode == 0
