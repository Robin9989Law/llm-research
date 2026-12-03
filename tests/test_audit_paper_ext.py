"""Tests for Phase 1B extensions in skills/experiment-redline-audit/scripts/audit_paper.py."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.error
import zlib
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = REPO_ROOT / "skills" / "experiment-redline-audit" / "scripts" / "audit_paper.py"
SCRIPT_DIR = SCRIPT.parent


def _run(*args: str, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        cwd=str(cwd) if cwd is not None else None,
        env=env,
    )


def _build_pdf(streams: list[bytes], *, compress: bool = True) -> bytes:
    """Construct a minimal syntactically valid PDF with plain or FlateDecode content streams."""
    objects: list[bytes] = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
    ]
    content_ids = list(range(4, 4 + len(streams)))
    contents_ref = " ".join(f"{cid} 0 R" for cid in content_ids)
    objects.append(
        f"3 0 obj\n<< /Type /Page /Parent 2 0 R /Contents [{contents_ref}] "
        f"/Resources << /Font << /F1 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> >> >> >>\nendobj\n".encode(
            "ascii"
        )
    )
    for cid, raw_stream in zip(content_ids, streams):
        if compress:
            payload = zlib.compress(raw_stream)
            header = f"{cid} 0 obj\n<< /Length {len(payload)} /Filter /FlateDecode >>\nstream\n".encode("ascii")
        else:
            payload = raw_stream
            header = f"{cid} 0 obj\n<< /Length {len(payload)} >>\nstream\n".encode("ascii")
        objects.append(header + payload + b"\nendstream\nendobj\n")

    buf = bytearray(b"%PDF-1.4\n")
    offsets: list[int] = [0]
    for obj in objects:
        offsets.append(len(buf))
        buf.extend(obj)
    xref_pos = len(buf)
    buf.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        buf.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return bytes(buf)


# ---------------------------------------------------------------------------
# 1. bib-check --verify-doi
# ---------------------------------------------------------------------------


def test_bib_check_verify_doi_offline_fixture_and_backward_compat(tmp_path: Path):
    bib_ok = tmp_path / "ok.bib"
    bib_ok.write_text(
        r"""
        @article{muller2024,
          author = {M{\"u}ller, Jane and Smith, John},
          title = {{Adaptive} {Reasoning} in Language Models},
          journal = {NeurIPS},
          year = {2024},
          doi = {https://doi.org/10.1000/test.2024}
        }
        @misc{arxiv2025,
          author = {Doe, Alex},
          title = {Preprint Without DOI},
          year = {2025},
          eprint = {2501.00001}
        }
        """,
        encoding="utf-8",
    )

    # Backward compat: omitting --tex-files WITHOUT --verify-doi MUST exit 2
    res_compat_err = _run("bib-check", "--bib", str(bib_ok), "--json", cwd=tmp_path)
    assert res_compat_err.returncode == 2
    assert json.loads(res_compat_err.stdout)["passed"] is False

    fixture_path = tmp_path / "fixture.json"
    fixture_path.write_text(
        json.dumps(
            {
                "https://doi.org/10.1000/test.2024": {
                    "message": {
                        "title": ["Adaptive Reasoning in Language Models"],
                        "author": [{"family": "Müller", "given": "Jane"}],
                        "issued": {"date-parts": [[2024]]},
                    }
                },
                "10.1000/early.2024": {
                    "message": {
                        "title": ["Early Access Paper"],
                        "author": [{"family": "Chen", "given": "Wei"}],
                        "issued": {"date-parts": [[2024]]},
                    }
                },
                "10.1000/missing": {"status": 404},
                "10.1000/wrong": {
                    "message": {
                        "title": ["Completely Unrelated Quantum Optics Paper"],
                        "author": [{"family": "Bob", "given": "Alice"}],
                        "issued": {"date-parts": [[2020]]},
                    }
                },
            }
        ),
        encoding="utf-8",
    )

    # Clean bib (with LaTeX accent + URL prefix + arXiv no-DOI) passes from arbitrary cwd
    res_ok = _run(
        "bib-check",
        "--bib",
        str(bib_ok),
        "--verify-doi",
        "--offline-fixture",
        str(fixture_path),
        "--json",
        cwd=tmp_path,
    )
    assert res_ok.returncode == 0
    d_ok = json.loads(res_ok.stdout)
    assert d_ok["passed"] is True
    assert d_ok["checked_dois"] == 1
    assert d_ok["skipped_no_doi"] == ["arxiv2025"]
    assert d_ok["violations"] == []
    assert d_ok["warnings"] == []

    # Year diff == 1 -> warning (pass by default, fail under --strict)
    bib_early = tmp_path / "early.bib"
    bib_early.write_text(
        """
        @article{chen2023,
          author = {Chen, Wei},
          title = {Early Access Paper},
          year = {2023},
          doi = {doi:10.1000/early.2024}
        }
        """,
        encoding="utf-8",
    )
    res_early = _run(
        "bib-check",
        "--bib",
        str(bib_early),
        "--verify-doi",
        "--offline-fixture",
        str(fixture_path),
        "--json",
    )
    assert res_early.returncode == 0
    d_early = json.loads(res_early.stdout)
    assert d_early["passed"] is True
    assert d_early["warnings"][0]["rule"] == "doi_year_off_by_one"

    res_early_strict = _run(
        "bib-check",
        "--bib",
        str(bib_early),
        "--verify-doi",
        "--offline-fixture",
        str(fixture_path),
        "--strict",
        "--json",
    )
    assert res_early_strict.returncode == 1
    assert json.loads(res_early_strict.stdout)["passed"] is False

    # 404, title mismatch, author mismatch, year diff >= 2 -> violations (exit 1)
    bib_bad = tmp_path / "bad.bib"
    bib_bad.write_text(
        """
        @article{notfound,
          author = {Lee, Ana},
          title = {Ghost Paper},
          year = {2024},
          doi = {10.1000/missing}
        }
        @article{mismatch,
          author = {Zhang, Lei},
          title = {Neural Scaling Laws for Code},
          year = {2024},
          doi = {10.1000/wrong}
        }
        """,
        encoding="utf-8",
    )
    res_bad = _run(
        "bib-check",
        "--bib",
        str(bib_bad),
        "--verify-doi",
        "--offline-fixture",
        str(fixture_path),
        "--json",
    )
    assert res_bad.returncode == 1
    rules = {v["rule"] for v in json.loads(res_bad.stdout)["violations"]}
    assert rules == {
        "doi_not_found",
        "doi_title_mismatch",
        "doi_author_mismatch",
        "doi_year_mismatch",
    }

    # Combined --verify-doi + --tex-files checks missing citations too
    tex_miss = tmp_path / "paper.tex"
    tex_miss.write_text(r"See \cite{muller2024,ghost_key}.", encoding="utf-8")
    res_comb = _run(
        "bib-check",
        "--bib",
        str(bib_ok),
        "--tex-files",
        str(tex_miss),
        "--verify-doi",
        "--offline-fixture",
        str(fixture_path),
        "--json",
    )
    assert res_comb.returncode == 1
    d_comb = json.loads(res_comb.stdout)
    assert d_comb["missing_keys"] == ["ghost_key"]
    assert any(v["rule"] == "missing_citation_key" for v in d_comb["violations"])


def test_bib_check_verify_doi_network_error_exits_2(tmp_path: Path):
    bib_net = tmp_path / "net.bib"
    bib_net.write_text(
        "@article{k1, author={Doe, J.}, title={Test}, year={2024}, doi={10.1000/net}}\n",
        encoding="utf-8",
    )
    if str(SCRIPT_DIR) not in sys.path:
        sys.path.insert(0, str(SCRIPT_DIR))
    import audit_paper  # noqa: E402

    with mock.patch("urllib.request.urlopen", side_effect=urllib.error.URLError("offline")):
        rc = audit_paper.main(["--json", "bib-check", "--bib", str(bib_net), "--verify-doi"])
    assert rc == 2


# ---------------------------------------------------------------------------
# 2. svg-layout-check
# ---------------------------------------------------------------------------


def test_svg_layout_check_rotate_security_font_and_anchors(tmp_path: Path):
    # Clean scientific SVG with transform="rotate(45)" (catches upstream missing `import math`)
    svg_clean = tmp_path / "clean.svg"
    svg_clean.write_text(
        """<?xml version="1.0" encoding="UTF-8"?>
        <svg xmlns="http://www.w3.org/2000/svg" width="183mm" height="100mm" viewBox="0 0 183 100">
          <g transform="translate(20, 30)">
            <text x="10" y="10" font-size="6pt" transform="rotate(45)">Rotated label</text>
          </g>
        </svg>
        """,
        encoding="utf-8",
    )
    res_clean = _run("svg-layout-check", "--svg-files", str(svg_clean), "--json")
    assert res_clean.returncode == 0
    d_clean = json.loads(res_clean.stdout)
    assert d_clean["passed"] is True
    assert d_clean["violations"] == []
    assert d_clean["warnings"] == []

    # 8pt bold panel label -> WARN only unless --strict
    svg_panel = tmp_path / "panel.svg"
    svg_panel.write_text(
        """<svg xmlns="http://www.w3.org/2000/svg" width="89mm" viewBox="0 0 89 60">
          <text x="5" y="10" font-size="8pt">A</text>
          <text x="20" y="20" font-size="6pt">Axis</text>
        </svg>""",
        encoding="utf-8",
    )
    res_panel = _run("svg-layout-check", "--svg-files", str(svg_panel), "--json")
    assert res_panel.returncode == 0
    d_panel = json.loads(res_panel.stdout)
    assert d_panel["passed"] is True
    assert any(w["rule"] == "svg_font_too_large" for w in d_panel["warnings"])

    res_panel_strict = _run("svg-layout-check", "--svg-files", str(svg_panel), "--strict", "--json")
    assert res_panel_strict.returncode == 1
    assert json.loads(res_panel_strict.stdout)["passed"] is False

    # DTD <!doctype -> FAIL (exit 1)
    svg_dtd = tmp_path / "dtd.svg"
    svg_dtd.write_text(
        '<!DOCTYPE svg PUBLIC "-//W3C//DTD SVG 1.1//EN" "http://example.org/svg11.dtd">'
        '<svg xmlns="http://www.w3.org/2000/svg" width="89mm" viewBox="0 0 89 60"></svg>',
        encoding="utf-8",
    )
    res_dtd = _run("svg-layout-check", "--svg-files", str(svg_dtd), "--json")
    assert res_dtd.returncode == 1
    assert json.loads(res_dtd.stdout)["violations"][0]["rule"] == "svg_dtd_or_entity"

    # <script>, <4pt font, off-canvas anchor, excessive width -> FAIL
    svg_bad = tmp_path / "bad.svg"
    svg_bad.write_text(
        """<svg xmlns="http://www.w3.org/2000/svg" width="220mm" viewBox="0 0 100 100">
          <script>alert(1)</script>
          <image href="https://evil.example/img.png" />
          <text x="10" y="10" font-size="3.5pt">Tiny</text>
          <text x="150" y="10" font-size="6pt">Off-canvas</text>
        </svg>""",
        encoding="utf-8",
    )
    res_bad = _run("svg-layout-check", "--svg-files", str(svg_bad), "--json")
    assert res_bad.returncode == 1
    bad_rules = {v["rule"] for v in json.loads(res_bad.stdout)["violations"]}
    assert {
        "svg_width_exceeds_max",
        "forbidden_svg_element",
        "svg_external_href",
        "svg_font_too_small",
        "svg_text_off_canvas",
    } <= bad_rules

    # Warnings: gradient, empty <text>, missing length units
    svg_warn = tmp_path / "warn.svg"
    svg_warn.write_text(
        """<svg xmlns="http://www.w3.org/2000/svg" width="89" viewBox="0 0 89 60">
          <defs><linearGradient id="g1"/></defs>
          <text x="10" y="10" font-size="6pt"></text>
          <text x="15" y="20" font-size="6pt">Valid</text>
        </svg>""",
        encoding="utf-8",
    )
    res_svg_warn = _run("svg-layout-check", "--svg-files", str(svg_warn), "--json")
    assert res_svg_warn.returncode == 0
    svg_warn_rules = {w["rule"] for w in json.loads(res_svg_warn.stdout)["warnings"]}
    assert {"risky_svg_element", "svg_empty_text", "svg_missing_length_units"} <= svg_warn_rules


# ---------------------------------------------------------------------------
# 3. pdf-text-check
# ---------------------------------------------------------------------------


def test_pdf_text_check_flatedecode_subscripts_and_warnings(tmp_path: Path):
    # Compliant compressed FlateDecode PDF (>= 5pt)
    pdf_ok = tmp_path / "ok.pdf"
    stream_ok = b"BT /F1 6 Tf 1 0 0 1 10 20 Tm (Accuracy) Tj ET\n"
    pdf_ok.write_bytes(_build_pdf([stream_ok], compress=True))

    res_ok = _run("pdf-text-check", "--pdf-files", str(pdf_ok), "--json")
    assert res_ok.returncode == 0
    d_ok = json.loads(res_ok.stdout)
    assert d_ok["passed"] is True
    assert d_ok["violations"] == []
    assert d_ok["warnings"] == []

    # Subscript scaled below 5pt via Tm (7 * 0.6 = 4.2pt) in FlateDecode stream -> FAIL
    pdf_small = tmp_path / "small.pdf"
    stream_small = (
        b"BT /F1 6 Tf 1 0 0 1 10 20 Tm (R) Tj "
        b"/F1 7 Tf 0.6 0 0 0.6 18 18 Tm (2) Tj ET\n"
    )
    pdf_small.write_bytes(_build_pdf([stream_small], compress=True))

    res_small = _run("pdf-text-check", "--pdf-files", str(pdf_small), "--json")
    assert res_small.returncode == 1
    d_small = json.loads(res_small.stdout)
    assert d_small["violations"][0]["rule"] == "pdf_font_too_small"
    assert d_small["violations"][0]["size_pt"] < 5.0

    # Zero-text PDF -> WARN default, FAIL under --strict
    pdf_empty = tmp_path / "bitmap.pdf"
    pdf_empty.write_bytes(_build_pdf([b"0 0 100 100 re f\n"], compress=True))
    res_empty = _run("pdf-text-check", "--pdf-files", str(pdf_empty), "--json")
    assert res_empty.returncode == 0
    assert json.loads(res_empty.stdout)["warnings"][0]["rule"] == "pdf_no_text"
    assert _run("pdf-text-check", "--pdf-files", str(pdf_empty), "--strict").returncode == 1

    # Spacing check (--check-spacing)
    pdf_space = tmp_path / "space.pdf"
    pdf_space.write_bytes(_build_pdf([b"BT /F1 6 Tf 1.5 Tc (Spaced) Tj ET\n"], compress=False))
    assert _run("pdf-text-check", "--pdf-files", str(pdf_space)).returncode == 0
    res_sp = _run("pdf-text-check", "--pdf-files", str(pdf_space), "--check-spacing", "--strict", "--json")
    assert res_sp.returncode == 1
    assert any(w["rule"] == "pdf_abnormal_spacing" for w in json.loads(res_sp.stdout)["warnings"])

    # Invalid PDF header -> exit 2
    not_pdf = tmp_path / "fake.pdf"
    not_pdf.write_text("not a pdf", encoding="utf-8")
    assert _run("pdf-text-check", "--pdf-files", str(not_pdf)).returncode == 2


# ---------------------------------------------------------------------------
# 4. fig-lint
# ---------------------------------------------------------------------------


def test_fig_lint_violations_warnings_and_clean(tmp_path: Path):
    py_clean = tmp_path / "clean_plot.py"
    py_clean.write_text(
        """
import matplotlib as mpl
import matplotlib.pyplot as plt

mpl.rcParams.update({
    "font.family": "sans-serif",
    "font.size": 7,
    "svg.fonttype": "none",
    "pdf.fonttype": 42,
})
fig, ax = plt.subplots(figsize=(89 / 25.4, 60 / 25.4))
ax.errorbar([1, 2], [0.8, 0.9], yerr=[0.02, 0.01], label="Ours")
fig.savefig("fig1.pdf", dpi=600)
fig.savefig("fig1.svg")
""",
        encoding="utf-8",
    )
    res_clean = _run("fig-lint", "--py-files", str(py_clean), "--strict", "--json")
    assert res_clean.returncode == 0
    d_clean = json.loads(res_clean.stdout)
    assert d_clean["passed"] is True
    assert d_clean["violations"] == []
    assert d_clean["warnings"] == []

    # Violations: jet colormap, low dpi, bad fonttype (both pdf.fonttype & svg.fonttype), fontsize < 5
    py_bad = tmp_path / "bad_plot.py"
    py_bad.write_text(
        """
import matplotlib as mpl
import matplotlib.pyplot as plt
mpl.rcParams["pdf.fonttype"] = 3
mpl.rcParams["svg.fonttype"] = "path"
fig, ax = plt.subplots()
ax.imshow([[1, 2], [3, 4]], cmap="jet")
ax.set_xlabel("X", fontsize=4)
fig.savefig("out.png", dpi=100)
""",
        encoding="utf-8",
    )
    res_bad = _run("fig-lint", "--py-files", str(py_bad), "--json")
    assert res_bad.returncode == 1
    bad_rules = {v["rule"] for v in json.loads(res_bad.stdout)["violations"]}
    assert {"unsafe_colormap", "low_raster_dpi", "bad_vector_fonttype", "font_size_below_floor"} <= bad_rules

    # Syntax error -> FAIL
    py_syn = tmp_path / "broken.py"
    py_syn.write_text("def f(:\n    pass\n", encoding="utf-8")
    res_syn = _run("fig-lint", "--py-files", str(py_syn), "--json")
    assert res_syn.returncode == 1
    assert json.loads(res_syn.stdout)["violations"][0]["rule"] == "syntax_error"

    # Warnings: seed+mean without errorbar, unlogged .dropna() & .sample(), np.interp without guard -> WARN + --strict FAIL
    py_warn = tmp_path / "warn_plot.py"
    py_warn.write_text(
        """
import numpy as np
import matplotlib.pyplot as plt

df = df.dropna().sample(100)
vals = np.mean(seed_scores, axis=0)
interp_x = np.interp(target, x_vals, y_vals)
fig, ax = plt.subplots()
ax.plot(x_vals, vals)
ax.text(0.5, 0.5, "lbl", rotation=45, bbox=dict(facecolor="white"))
fig.savefig("only_preview.png", dpi=600)
""",
        encoding="utf-8",
    )
    res_warn = _run("fig-lint", "--py-files", str(py_warn), "--json")
    assert res_warn.returncode == 0
    warn_rules = {w["rule"] for w in json.loads(res_warn.stdout)["warnings"]}
    assert {
        "missing_uncertainty_encoding",
        "unverified_interp_monotonicity",
        "unlogged_data_exclusion",
        "unlogged_data_sampling",
        "unanchored_rotated_text",
        "annotation_white_box_mask",
        "png_without_vector_export",
    } <= warn_rules

    assert _run("fig-lint", "--py-files", str(py_warn), "--strict").returncode == 1


# ---------------------------------------------------------------------------
# 5. consistency-sweep
# ---------------------------------------------------------------------------


def test_consistency_sweep_precision_rounding_terms_units_and_exclusions(tmp_path: Path):
    # Clean doc: Section 1 vs 1.0, v0.11, p < 0.05, 2024, code fences, % comments NOT false-flagged
    doc_ok = tmp_path / "clean.tex"
    doc_ok.write_text(
        r"""
        \section{Introduction}
        In Section 1, we evaluate v0.11 in 2024 with p < 0.05 and concentration 10 mM.
        The baseline score is 1.0 across runs in this study (SD = 0.12).
        % 8.260 in comment and this paper in comment must be ignored
        The distance is 10 mm and latency is 500 ms.
        ```python
        # code fence: 8.260 and Std should be ignored
        val = 8.260
        ```
        We confirm 1.0 on the validation split.
        """,
        encoding="utf-8",
    )
    res_ok = _run("consistency-sweep", "--files", str(doc_ok), "--strict", "--json")
    assert res_ok.returncode == 0
    d_ok = json.loads(res_ok.stdout)
    assert d_ok["passed"] is True
    assert d_ok["violations"] == []
    assert d_ok["warnings"] == []

    # Trailing-zero drift (8.26 vs 8.260), term mixing (SD vs Std), unit mixing (10 mm vs 1.0 cm, 500 ms vs 0.5 s) -> FAIL
    doc_bad = tmp_path / "bad.md"
    doc_bad.write_text(
        "Accuracy is 8.26 (SD = 0.10) over 10 mm and 500 ms.\n"
        "In Table 1, accuracy is 8.260 (Std = 0.10) over 1.0 cm and 0.5 s.\n",
        encoding="utf-8",
    )
    res_bad = _run("consistency-sweep", "--files", str(doc_bad), "--json")
    assert res_bad.returncode == 1
    d_bad = json.loads(res_bad.stdout)
    bad_rules = {v["rule"] for v in d_bad["violations"]}
    assert {
        "NUMERIC_PRECISION_VARIANT",
        "TERM_VARIANTS_PRESENT",
        "EQUIVALENT_UNIT_VARIANT",
    } <= bad_rules

    # Rounding drift (8.26 vs 8.258) -> WARN default (exit 0), FAIL under --strict (exit 1)
    doc_round = tmp_path / "rounding.md"
    doc_round.write_text(
        "Table 1 reports 8.26, while the text mentions 8.258.\n",
        encoding="utf-8",
    )
    res_round = _run("consistency-sweep", "--files", str(doc_round), "--json")
    assert res_round.returncode == 0
    d_round = json.loads(res_round.stdout)
    assert d_round["passed"] is True
    assert d_round["violations"] == []
    assert d_round["warnings"][0]["rule"] == "ROUNDING_PRECISION_DRIFT"

    res_round_strict = _run("consistency-sweep", "--files", str(doc_round), "--strict", "--json")
    assert res_round_strict.returncode == 1
    assert json.loads(res_round_strict.stdout)["passed"] is False
