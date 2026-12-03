"""Tests for skills/experiment-redline-audit/scripts/audit_stats.py."""

from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT = REPO_ROOT / "skills" / "experiment-redline-audit" / "scripts" / "audit_stats.py"


def _run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
    )


def _write_jsonl(path: Path, rows: list[dict | str]) -> Path:
    lines = [r if isinstance(r, str) else json.dumps(r) for r in rows]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def test_executable_permissions_and_shebang():
    assert SCRIPT.is_file()
    assert os.access(SCRIPT, os.X_OK)
    mode = stat.S_IMODE(SCRIPT.stat().st_mode)
    assert mode & 0o111 == 0o111
    first_line = SCRIPT.read_text(encoding="utf-8").splitlines()[0]
    assert first_line == "#!/usr/bin/env python3"


# ---------------------------------------------------------------------------
# mcnemar
# ---------------------------------------------------------------------------


def test_mcnemar_exact_fraction_and_exit_contract():
    # b01=5, b10=0 -> exact two-sided p = 2/32 = 0.0625 > 0.05 -> negative, default exit 0
    res_neg = _run("mcnemar", "--b01", "5", "--b10", "0", "--alpha", "0.05", "--json")
    assert res_neg.returncode == 0
    data_neg = json.loads(res_neg.stdout)
    assert data_neg["significant"] is False
    assert data_neg["p_value"] == pytest.approx(0.0625)
    assert data_neg["alpha_adjusted"] == pytest.approx(0.05)
    assert data_neg["n_discordant"] == 5

    # Explicit gate --require-significant turns negative result into exit 1
    res_gate = _run(
        "mcnemar", "--b01", "5", "--b10", "0", "--alpha", "0.05", "--require-significant", "--json"
    )
    assert res_gate.returncode == 1
    assert json.loads(res_gate.stdout)["significant"] is False

    # Exact Fraction boundary: 0.0625 <= Fraction("0.0625") is True (no float drift)
    res_eq = _run(
        "mcnemar", "--b01", "5", "--b10", "0", "--alpha", "0.0625", "--require-significant", "--json"
    )
    assert res_eq.returncode == 0
    assert json.loads(res_eq.stdout)["significant"] is True

    # b01=6, b10=0 -> p = 2/64 = 0.03125 <= 0.05
    res_pos = _run(
        "mcnemar", "--b01", "6", "--b10", "0", "--alpha", "0.05", "--require-significant", "--json"
    )
    assert res_pos.returncode == 0
    assert json.loads(res_pos.stdout)["significant"] is True


def test_mcnemar_one_sided_bonferroni_and_jsonl_validation(tmp_path: Path):
    # b01=5, b10=0 one-sided greater: p = 1/32 = 0.03125 <= 0.05
    res_one = _run("mcnemar", "--b01", "5", "--b10", "0", "--alternative", "greater", "--json")
    assert res_one.returncode == 0
    d_one = json.loads(res_one.stdout)
    assert d_one["significant"] is True
    assert d_one["p_value"] == pytest.approx(1 / 32)

    # correction=none with n_tests > 1 -> exit 2
    res_bad_corr = _run("mcnemar", "--b01", "6", "--b10", "0", "--n-tests", "2", "--correction", "none")
    assert res_bad_corr.returncode == 2

    # bonferroni with n_tests=2 -> alpha_adj = 0.025
    res_bonf = _run(
        "mcnemar", "--b01", "6", "--b10", "0", "--n-tests", "2", "--correction", "bonferroni", "--json"
    )
    assert res_bonf.returncode == 0
    d_bonf = json.loads(res_bonf.stdout)
    assert d_bonf["alpha_adjusted"] == pytest.approx(0.025)
    assert d_bonf["significant"] is False

    # Valid JSONL input
    good_jsonl = _write_jsonl(
        tmp_path / "paired.jsonl",
        [
            {"baseline_correct": False, "method_correct": True},
            {"baseline_correct": False, "method_correct": True},
            {"baseline_correct": True, "method_correct": True},
            {"baseline_correct": True, "method_correct": False},
        ],
    )
    res_jsonl = _run("mcnemar", "--input", str(good_jsonl), "--json")
    assert res_jsonl.returncode == 0
    d_jsonl = json.loads(res_jsonl.stdout)
    assert (d_jsonl["b01"], d_jsonl["b10"], d_jsonl["n_discordant"]) == (2, 1, 3)

    # Non-bool int (1/0) must be rejected with exit 2
    bad_bool = _write_jsonl(
        tmp_path / "bad_bool.jsonl",
        [{"baseline_correct": 0, "method_correct": 1}],
    )
    assert _run("mcnemar", "--input", str(bad_bool), "--json").returncode == 2

    # NaN in JSONL rejected with exit 2
    nan_jsonl = _write_jsonl(
        tmp_path / "nan.jsonl",
        ['{"baseline_correct": true, "method_correct": false, "extra": NaN}'],
    )
    assert _run("mcnemar", "--input", str(nan_jsonl), "--json").returncode == 2


# ---------------------------------------------------------------------------
# power
# ---------------------------------------------------------------------------


def test_power_connor_1987_and_boundary_rejections():
    res = _run("power", "--p01", "0.05", "--p10", "0.20", "--alpha", "0.05", "--power", "0.80", "--json")
    assert res.returncode == 0
    data = json.loads(res.stdout)
    assert data["citation"] == "Connor (1987)"
    assert isinstance(data["required_n"], int) and data["required_n"] == 85

    # power <= 0.5 MUST be rejected with exit 2 (fixes negative-width^2 bug)
    for bad_power in ("0.5", "0.4", "0.1", "1.0", "NaN"):
        bad = _run("power", "--p01", "0.05", "--p10", "0.20", "--power", bad_power, "--json")
        assert bad.returncode == 2

    # Invalid p01/p10/alpha -> exit 2
    assert _run("power", "--p01", "0.10", "--p10", "0.10").returncode == 2
    assert _run("power", "--p01", "0.60", "--p10", "0.50").returncode == 2
    assert _run("power", "--p01", "-0.01", "--p10", "0.20").returncode == 2
    assert _run("power", "--p01", "0.05", "--p10", "0.20", "--alpha", "1.0").returncode == 2


# ---------------------------------------------------------------------------
# null-check
# ---------------------------------------------------------------------------


def test_null_check_ties_zero_variance_and_draws_contract(tmp_path: Path):
    # Balanced diffs with ties (0 kept in n); 400 draws gives tight Clopper-Pearson upper CI <= 0.10
    res_ties = _run(
        "null-check",
        "--diffs",
        "0", "0", "0.5", "-0.4", "0.3", "-0.2", "0.1", "-0.1", "0", "0.6", "-0.5", "0.2",
        "0.3", "-0.3", "0", "0.4", "-0.4", "0.2", "-0.2", "0",
        "--draws", "400", "--min-draws", "50", "--max-fpr", "0.10", "--seed", "0", "--json",
    )
    assert res_ties.returncode == 0
    d_ties = json.loads(res_ties.stdout)
    assert d_ties["passed"] is True
    assert d_ties["empirical_fpr"] <= 0.10
    assert d_ties["ci_upper"] <= 0.10

    # All-zero diffs -> 0 hits, passed=True
    res_zero = _run(
        "null-check", "--diffs", "0", "0", "0", "0", "0",
        "--draws", "100", "--min-draws", "50", "--max-fpr", "0.10", "--json",
    )
    assert res_zero.returncode == 0
    d_zero = json.loads(res_zero.stdout)
    assert d_zero["hits"] == 0
    assert d_zero["empirical_fpr"] == 0.0
    assert d_zero["passed"] is True

    # Same-sign constant diffs (zero variance when all signs align):
    # - For n=2, exact sign test 2 * (0.5^2) = 0.5 > 0.05 -> hits=0
    res_const2 = _run(
        "null-check", "--diffs", "1.0", "1.0",
        "--draws", "100", "--min-draws", "50", "--max-fpr", "0.10", "--json",
    )
    assert res_const2.returncode == 0
    assert json.loads(res_const2.stdout)["hits"] == 0

    # - For n=20, true discrete z-test rejection rate is ~4.14% <= 0.10, and zero-variance aligned draws hit
    res_const20 = _run(
        "null-check", "--diffs", *(["1.0"] * 20),
        "--draws", "500", "--min-draws", "50", "--max-fpr", "0.10", "--seed", "0", "--json",
    )
    assert res_const20.returncode == 0
    d_const20 = json.loads(res_const20.stdout)
    assert d_const20["passed"] is True
    assert d_const20["ci_upper"] <= 0.10

    # Direct check of zero-variance same-sign exact binomial sign test branch (2 * 0.5^n <= alpha)
    import importlib.util
    spec = importlib.util.spec_from_file_location("audit_stats_mod", SCRIPT)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod._rademacher_draw_is_hit([1.0] * 4, z_crit=1.96, alpha=0.05) is False  # 2*0.5^4 = 0.125 > 0.05
    assert mod._rademacher_draw_is_hit([1.0] * 6, z_crit=1.96, alpha=0.05) is True   # 2*0.5^6 = 0.03125 <= 0.05
    assert mod._rademacher_draw_is_hit([0.0] * 6, z_crit=1.96, alpha=0.05) is False

    # Underflow regression: [1e-200]*8 with mixed signs previously underflowed ss=0.0 -> ~73% FPR
    assert mod._rademacher_draw_is_hit([1e-200] * 4 + [-1e-200] * 4, alpha=0.05) is False
    assert mod._rademacher_draw_is_hit([1e-200] * 5 + [-1e-200] * 3, alpha=0.05) is False
    res_tiny = _run(
        "null-check",
        "--diffs", *(["1e-200"] * 8),
        "--draws", "400", "--min-draws", "50", "--max-fpr", "0.10", "--seed", "0", "--json",
    )
    assert res_tiny.returncode == 0
    d_tiny = json.loads(res_tiny.stdout)
    assert d_tiny["passed"] is True
    assert d_tiny["empirical_fpr"] <= 0.10
    assert d_tiny["ci_upper"] <= 0.10

    # Small-n (n=4) null FPR control via exact Student-t critical value (t_{0.975, 3} ~ 3.1824 vs z=1.96)
    assert mod.student_t_quantile(0.975, 1) == pytest.approx(12.706204736, rel=1e-6)
    assert mod.student_t_quantile(0.975, 2) == pytest.approx(4.302652730, rel=1e-6)
    assert mod.student_t_quantile(0.975, 3) == pytest.approx(3.182446305, rel=1e-6)
    res_n4 = _run(
        "null-check",
        "--diffs", "0.0", "1.0", "1.0", "1.0",
        "--draws", "400", "--min-draws", "50", "--max-fpr", "0.10", "--seed", "0", "--json",
    )
    assert res_n4.returncode == 0
    d_n4 = json.loads(res_n4.stdout)
    assert d_n4["hits"] == 0
    assert d_n4["empirical_fpr"] == 0.0
    assert d_n4["passed"] is True

    # n=1 edge case handled cleanly via exact binomial (2 * 0.5 > alpha -> 0 hits)
    res_n1 = _run(
        "null-check", "--diffs", "1.5", "--draws", "100", "--min-draws", "50", "--max-fpr", "0.10", "--json",
    )
    assert res_n1.returncode == 0
    assert json.loads(res_n1.stdout)["hits"] == 0

    # draws < min_draws -> exit 2
    assert _run("null-check", "--diffs", "0", "1", "-1", "--draws", "10", "--min-draws", "50").returncode == 2

    # Clopper-Pearson upper bound fails when draws=50 and max_fpr=0.01 (even with 0 hits, ci_upper ~ 0.058 > 0.01)
    res_fail = _run(
        "null-check", "--diffs", "0", "0", "0", "0",
        "--draws", "50", "--min-draws", "50", "--max-fpr", "0.01", "--json",
    )
    assert res_fail.returncode == 1
    d_fail = json.loads(res_fail.stdout)
    assert d_fail["passed"] is False
    assert d_fail["ci_upper"] > 0.01

    # JSONL input + NaN rejection (20 paired scores so normal z-test has nominal ~5% FPR)
    nc_jsonl = _write_jsonl(
        tmp_path / "scores.jsonl",
        [
            {"baseline_score": 0.5, "method_score": 0.5 + d}
            for d in [0.0, 0.2, -0.2, 0.1, -0.1, 0.3, -0.3, 0.15, -0.15, 0.0] * 2
        ],
    )
    assert _run("null-check", "--input", str(nc_jsonl), "--draws", "400", "--json").returncode == 0

    bad_nc = _write_jsonl(
        tmp_path / "bad_scores.jsonl",
        ['{"baseline_score": 0.5, "method_score": Infinity}'],
    )
    assert _run("null-check", "--input", str(bad_nc), "--draws", "100", "--json").returncode == 2


# ---------------------------------------------------------------------------
# cluster-bootstrap
# ---------------------------------------------------------------------------


def test_cluster_bootstrap_complete_missing_mismatched_and_margins(tmp_path: Path):
    # 1. Strong positive effect clustered across multiple models per item_id
    pos_rows = []
    for i in range(12):
        for model in ("m1", "m2"):
            pos_rows.append({"item_id": f"q{i}", "arm": "base", "model": model, "correct": False})
            pos_rows.append({"item_id": f"q{i}", "arm": "ours", "model": model, "correct": True})
    pos_path = _write_jsonl(tmp_path / "pos.jsonl", pos_rows)

    res_pos = _run(
        "cluster-bootstrap", "--input", str(pos_path),
        "--treatment", "ours", "--control", "base",
        "--expected-arms", "base,ours", "--n-boot", "200", "--seed", "0",
        "--require-beat", "--json",
    )
    assert res_pos.returncode == 0
    d_pos = json.loads(res_pos.stdout)
    assert d_pos["status"] == "OK"
    assert d_pos["n_clusters"] == 12
    assert d_pos["observed_diff"] == pytest.approx(1.0)
    assert d_pos["beat"] is True
    assert d_pos["non_inferior"] is None
    assert d_pos["p_value"] == pytest.approx(1 / 201)

    # 2. Negative / null effect: default exit 0, --require-beat exit 1
    null_rows = []
    for i in range(10):
        b_val = 0.8 if i % 2 == 0 else 0.4
        t_val = 0.7 if i % 2 == 0 else 0.5
        null_rows.append({"item_id": f"q{i}", "arm": "base", "score": b_val})
        null_rows.append({"item_id": f"q{i}", "arm": "ours", "score": t_val})
    null_path = _write_jsonl(tmp_path / "null.jsonl", null_rows)

    res_null = _run(
        "cluster-bootstrap", "--input", str(null_path),
        "--treatment", "ours", "--control", "base", "--n-boot", "500", "--seed", "7", "--json",
    )
    assert res_null.returncode == 0
    d_null = json.loads(res_null.stdout)
    assert d_null["beat"] is False
    assert d_null["observed_diff"] == pytest.approx(0.0)
    assert 0.0 < d_null["p_value"] <= 1.0

    assert _run(
        "cluster-bootstrap", "--input", str(null_path),
        "--treatment", "ours", "--control", "base", "--n-boot", "500", "--require-beat", "--json",
    ).returncode == 1

    # Non-inferiority margin boundary tests
    res_ni_pass = _run(
        "cluster-bootstrap", "--input", str(null_path),
        "--treatment", "ours", "--control", "base", "--n-boot", "500", "--seed", "7",
        "--non-inferiority-margin", "0.20", "--require-non-inferior", "--json",
    )
    assert res_ni_pass.returncode == 0
    assert json.loads(res_ni_pass.stdout)["non_inferior"] is True

    res_ni_fail = _run(
        "cluster-bootstrap", "--input", str(null_path),
        "--treatment", "ours", "--control", "base", "--n-boot", "500", "--seed", "7",
        "--non-inferiority-margin", "0.01", "--require-non-inferior", "--json",
    )
    assert res_ni_fail.returncode == 1
    assert json.loads(res_ni_fail.stdout)["non_inferior"] is False

    # --require-non-inferior without margin -> exit 2
    assert _run(
        "cluster-bootstrap", "--input", str(null_path),
        "--treatment", "ours", "--control", "base", "--require-non-inferior",
    ).returncode == 2

    # 3. Missing arm in --expected-arms -> INCOMPLETE_MISSING_ARMS, exit 2
    res_missing_arm = _run(
        "cluster-bootstrap", "--input", str(null_path),
        "--treatment", "ours", "--control", "base",
        "--expected-arms", "base,ours,ablation", "--json",
    )
    assert res_missing_arm.returncode == 2
    assert json.loads(res_missing_arm.stdout)["status"] == "INCOMPLETE_MISSING_ARMS"

    # 4. Mismatched item_id sets across arms -> INCOMPLETE_MISSING_ARMS, exit 2
    mismatch_path = _write_jsonl(
        tmp_path / "mismatch.jsonl",
        [
            {"item_id": "q1", "arm": "base", "score": 1.0},
            {"item_id": "q2", "arm": "base", "score": 0.0},
            {"item_id": "q1", "arm": "ours", "score": 1.0},
        ],
    )
    res_mismatch = _run(
        "cluster-bootstrap", "--input", str(mismatch_path),
        "--treatment", "ours", "--control", "base", "--json",
    )
    assert res_mismatch.returncode == 2
    assert json.loads(res_mismatch.stdout)["status"] == "INCOMPLETE_MISSING_ARMS"

    # 5. n_clusters < 2 -> exit 2
    one_cluster_path = _write_jsonl(
        tmp_path / "one.jsonl",
        [
            {"item_id": "q1", "arm": "base", "score": 0.5},
            {"item_id": "q1", "arm": "ours", "score": 0.8},
        ],
    )
    assert _run(
        "cluster-bootstrap", "--input", str(one_cluster_path),
        "--treatment", "ours", "--control", "base", "--json",
    ).returncode == 2

    # 6. Per-item missing model / metadata multiset mismatch -> INCOMPLETE_MISSING_ARMS, exit 2
    dropped_model_path = _write_jsonl(
        tmp_path / "dropped_model.jsonl",
        [
            {"item_id": "q1", "arm": "base", "model": "m1", "template": "t1", "score": 0.4},
            {"item_id": "q1", "arm": "base", "model": "m2", "template": "t1", "score": 0.5},
            {"item_id": "q2", "arm": "base", "model": "m1", "template": "t1", "score": 0.6},
            {"item_id": "q2", "arm": "base", "model": "m2", "template": "t1", "score": 0.7},
            {"item_id": "q1", "arm": "ours", "model": "m1", "template": "t1", "score": 0.8},
            {"item_id": "q1", "arm": "ours", "model": "m2", "template": "t1", "score": 0.9},
            {"item_id": "q2", "arm": "ours", "model": "m1", "template": "t1", "score": 0.9},
        ],
    )
    res_dropped_model = _run(
        "cluster-bootstrap", "--input", str(dropped_model_path),
        "--treatment", "ours", "--control", "base", "--json",
    )
    assert res_dropped_model.returncode == 2
    d_dropped = json.loads(res_dropped_model.stdout)
    assert d_dropped["status"] == "INCOMPLETE_MISSING_ARMS"
    assert d_dropped["mismatched_arms"] == ["base"]

    # Same row count per item but mismatched (model, template) multiset -> INCOMPLETE_MISSING_ARMS, exit 2
    dup_model_path = _write_jsonl(
        tmp_path / "dup_model.jsonl",
        [
            {"item_id": "q1", "arm": "base", "model": "m1", "score": 0.4},
            {"item_id": "q1", "arm": "base", "model": "m2", "score": 0.5},
            {"item_id": "q2", "arm": "base", "model": "m1", "score": 0.6},
            {"item_id": "q1", "arm": "ours", "model": "m1", "score": 0.8},
            {"item_id": "q1", "arm": "ours", "model": "m1", "score": 0.9},
            {"item_id": "q2", "arm": "ours", "model": "m1", "score": 0.9},
        ],
    )
    res_dup = _run(
        "cluster-bootstrap", "--input", str(dup_model_path),
        "--treatment", "ours", "--control", "base", "--json",
    )
    assert res_dup.returncode == 2
    assert json.loads(res_dup.stdout)["status"] == "INCOMPLETE_MISSING_ARMS"

    # 7. --treatment / --control whitespace stripping
    res_ws = _run(
        "cluster-bootstrap", "--input", str(pos_path),
        "--treatment", " ours ", "--control", " base ",
        "--expected-arms", " base , ours ", "--n-boot", "200", "--seed", "0", "--json",
    )
    assert res_ws.returncode == 0
    assert json.loads(res_ws.stdout)["status"] == "OK"

    # Same arm name after stripping -> exit 2
    assert _run(
        "cluster-bootstrap", "--input", str(pos_path),
        "--treatment", "ours ", "--control", " ours", "--json",
    ).returncode == 2


def test_mcnemar_help_clarifies_direction():
    help_res = _run("mcnemar", "--help")
    assert help_res.returncode == 0
    normalized = " ".join(help_res.stdout.split())
    assert "baseline wrong, method right / method wins" in normalized
    assert "baseline right, method wrong / baseline wins" in normalized
    assert "b01 > b10" in normalized
