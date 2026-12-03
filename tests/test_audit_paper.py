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
