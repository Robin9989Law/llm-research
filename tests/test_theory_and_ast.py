"""Tests for Phase 1C: 4-witness theory guard, AST/runtime call guards, and holdout ledger."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_PATH = REPO_ROOT / "skills" / "experiment-redline-audit" / "examples" / "test_redlines_template.py"
AUDITOR_PATH = REPO_ROOT / "skills" / "experiment-redline-audit" / "scripts" / "audit_dataset.py"
CHECKLIST_PATH = REPO_ROOT / "skills" / "experiment-redline-audit" / "references" / "builder_preflight_checklist.md"


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


redlines = _load_module("test_redlines_template", TEMPLATE_PATH)
auditor = _load_module("audit_dataset", AUDITOR_PATH)


# ---------------------------------------------------------------------------
# 1. check_theory_four_witnesses
# ---------------------------------------------------------------------------


def test_check_theory_four_witnesses_passes_valid_witnesses():
    def w_pos():
        return {"passed": True, "bound": 0.1}

    def w_nuis():
        return 0.35

    def w_ctrl():
        return 0.10

    def w_bound():
        assert 1e-6 < 1e-3
        return True

    def w_premise_removed():
        raise AssertionError("Lipschitz bound violated when assumption A1 is dropped")

    res = redlines.check_theory_four_witnesses(
        w_pos,
        w_nuis,
        w_bound,
        w_premise_removed,
        sensitivity_control=w_ctrl,
        mechanism="非恒真：移除条件 A1 后梯度步长不再收敛到唯一不动点",
    )
    assert res["passed"] is True
    assert "非恒真" in res["mechanism"]

    # Also passes with dict-returning nonzero_nuisance + dict/bool-false premise_removal
    res2 = redlines.check_theory_four_witnesses(
        lambda: True,
        lambda: {"nuisance": 0.2, "delta": 0.15, "sensitivity_control": "sigma=0.2 vs sigma=0.0"},
        lambda: None,
        lambda: {"passed": False, "mechanism": "Dropping Assumption 2 breaks contraction so iterates diverge."},
    )
    assert res2["passed"] is True


def test_check_theory_four_witnesses_rejects_zero_nuisance():
    # Zero nuisance via dict field
    with pytest.raises(AssertionError, match="零"):
        redlines.check_theory_four_witnesses(
            lambda: True,
            lambda: {"nuisance": 0.0, "delta": 0.1, "sensitivity_control": "sigma=0.0"},
            lambda: True,
            lambda: False,
            mechanism="Removing Assumption 2 breaks contraction and diverges.",
        )

    # Zero delta between nonzero_nuisance and sensitivity_control callable
    with pytest.raises(AssertionError, match="差值为零"):
        redlines.check_theory_four_witnesses(
            lambda: 0.25,
            lambda: 0.25,
            lambda: True,
            lambda: False,
            sensitivity_control=lambda: 0.25,
            mechanism="Removing Assumption 2 breaks contraction and diverges.",
        )

    # Missing sensitivity_control entirely
    with pytest.raises(AssertionError, match="sensitivity_control"):
        redlines.check_theory_four_witnesses(
            lambda: True,
            lambda: True,
            lambda: True,
            lambda: False,
            mechanism="Removing Assumption 2 breaks contraction and diverges.",
        )

    # Reject bool / None / empty-dict returns from nonzero_nuisance when sensitivity_control is str
    for bad_nuis in (lambda: True, lambda: None, lambda: {"other": 1.0}):
        with pytest.raises(AssertionError, match="nonzero_nuisance"):
            redlines.check_theory_four_witnesses(
                lambda: True,
                bad_nuis,
                lambda: True,
                lambda: False,
                sensitivity_control="sigma=0.2 vs sigma=0.0",
                mechanism="Removing Assumption 2 breaks contraction and diverges.",
            )

    # Dict with finite non-zero "effect" + numeric baseline comparison
    with pytest.raises(AssertionError, match="差值为零"):
        redlines.check_theory_four_witnesses(
            lambda: True,
            lambda: {"effect": 0.4},
            lambda: True,
            lambda: False,
            sensitivity_control=0.4,
            mechanism="Removing Assumption 2 breaks contraction and diverges.",
        )

    ok_effect = redlines.check_theory_four_witnesses(
        lambda: True,
        lambda: {"effect": 0.4},
        lambda: True,
        lambda: False,
        sensitivity_control=0.1,
        mechanism="Removing Assumption 2 breaks contraction and diverges.",
    )
    assert ok_effect["passed"] is True


def test_check_theory_four_witnesses_rejects_non_failing_premise_removal():
    with pytest.raises(AssertionError, match="撤掉关键前提必败验证"):
        redlines.check_theory_four_witnesses(
            lambda: True,
            lambda: 0.4,
            lambda: True,
            lambda: {"passed": True},
            sensitivity_control=lambda: 0.1,
            mechanism="Removing Assumption 2 breaks contraction and diverges.",
        )

    # Accidental coding bugs (NameError / SyntaxError) in premise_removal must surface, NOT pass!
    def broken_name_error():
        return undefined_symbol_in_witness  # noqa: F821

    with pytest.raises(NameError):
        redlines.check_theory_four_witnesses(
            lambda: True,
            lambda: 0.4,
            lambda: True,
            broken_name_error,
            sensitivity_control=lambda: 0.1,
            mechanism="Removing Assumption 2 breaks contraction and diverges.",
        )

    def broken_syntax_error():
        compile("def bad(:", "<string>", "exec")

    with pytest.raises(SyntaxError):
        redlines.check_theory_four_witnesses(
            lambda: True,
            lambda: 0.4,
            lambda: True,
            broken_syntax_error,
            sensitivity_control=lambda: 0.1,
            mechanism="Removing Assumption 2 breaks contraction and diverges.",
        )


@pytest.mark.parametrize(
    "bad_mechanism",
    [
        "该命题在移除前提后仍然恒真成立。",
        "This holds as a tautology regardless of input.",
        "This property is always true under any setting.",
        "Holds by construction of the benchmark.",
        "Fails trivially without further argument.",
        "True by definition of the operator.",
    ],
)
def test_check_theory_four_witnesses_rejects_tautological_mechanism(bad_mechanism: str):
    with pytest.raises(AssertionError, match="同义反复"):
        redlines.check_theory_four_witnesses(
            lambda: True,
            lambda: 0.4,
            lambda: True,
            lambda: False,
            sensitivity_control=lambda: 0.1,
            mechanism=bad_mechanism,
        )


@pytest.mark.parametrize(
    "valid_negated_mechanism",
    [
        "该命题在移除前提后不是恒真式，存在明确反例。",
        "并非恒真命题，去掉假设 A1 后收敛失败。",
        "This bound is not a tautology once assumption A1 is removed.",
        "The invariant is never always true under positive noise.",
        "Does not hold trivially when the Lipschitz constant exceeds 1.",
    ],
)
def test_check_theory_four_witnesses_allows_negated_tautology_explanations(
    valid_negated_mechanism: str,
):
    def _raise_value_error():
        raise ValueError("Premise A1 violated")

    res = redlines.check_theory_four_witnesses(
        lambda: True,
        lambda: 0.4,
        lambda: True,
        _raise_value_error,
        sensitivity_control=lambda: 0.1,
        mechanism=valid_negated_mechanism,
    )
    assert res["passed"] is True


# ---------------------------------------------------------------------------
# 2. check_tests_reference_symbols (AST static check)
# ---------------------------------------------------------------------------


def test_check_tests_reference_symbols_imports_aliases_and_dead_branches(tmp_path: Path):
    good_test = tmp_path / "test_good.py"
    good_test.write_text(
        "\n".join(
            [
                "from pkg.core import evaluate_item as eval_fn",
                "import pkg.metrics as m",
                "",
                "def test_ok():",
                "    assert eval_fn(1) == 1",
                "    assert m.compute_gain(2, 1) > 0",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    found = redlines.check_tests_reference_symbols(
        [good_test], ["evaluate_item", "pkg.metrics.compute_gain"]
    )
    assert found["evaluate_item"] == [str(good_test)]
    assert found["pkg.metrics.compute_gain"] == [str(good_test)]

    # Dead `if False:` branch must NOT count as a reachable call
    dead_branch_test = tmp_path / "test_dead.py"
    dead_branch_test.write_text(
        "\n".join(
            [
                "from pkg.core import evaluate_item",
                "",
                "def test_fake():",
                "    if False:",
                "        evaluate_item(1)",
                "    assert True",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    with pytest.raises(AssertionError, match="evaluate_item"):
        redlines.check_tests_reference_symbols([dead_branch_test], ["evaluate_item"])

    # Local stub defining same name without import must NOT pass
    stub_test = tmp_path / "test_stub.py"
    stub_test.write_text(
        "\n".join(
            [
                "def evaluate_item(x):",
                "    return 1",
                "",
                "def test_stub():",
                "    assert evaluate_item(1) == 1",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    with pytest.raises(AssertionError, match="evaluate_item"):
        redlines.check_tests_reference_symbols([stub_test], ["evaluate_item"])

    # Shadowing an imported symbol before call must NOT pass
    shadowed_test = tmp_path / "test_shadow.py"
    shadowed_test.write_text(
        "\n".join(
            [
                "from pkg.core import evaluate_item",
                "evaluate_item = lambda x: 1",
                "",
                "def test_shadowed():",
                "    assert evaluate_item(1) == 1",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    with pytest.raises(AssertionError, match="evaluate_item"):
        redlines.check_tests_reference_symbols([shadowed_test], ["evaluate_item"])

    # Dead `if not True:` and `if 0:` branches must NOT count as reachable calls
    dead_not_true_test = tmp_path / "test_dead_not_true.py"
    dead_not_true_test.write_text(
        "\n".join(
            [
                "from pkg.core import evaluate_item",
                "",
                "def test_dead_not_true():",
                "    if not True:",
                "        evaluate_item(1)",
                "    if 0:",
                "        evaluate_item(2)",
                "    assert True",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    with pytest.raises(AssertionError, match="evaluate_item"):
        redlines.check_tests_reference_symbols([dead_not_true_test], ["evaluate_item"])

    # Branch-local shadowing in `if` must NOT clobber sibling `else` branch
    branch_isolated_ok = tmp_path / "test_branch_isolated_ok.py"
    branch_isolated_ok.write_text(
        "\n".join(
            [
                "from pkg.core import evaluate_item",
                "",
                "def test_branch_ok(flag):",
                "    if flag:",
                "        evaluate_item = lambda x: 1",
                "        evaluate_item(1)",
                "    else:",
                "        assert evaluate_item(2) == 2",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    found_branch = redlines.check_tests_reference_symbols([branch_isolated_ok], ["evaluate_item"])
    assert found_branch["evaluate_item"] == [str(branch_isolated_ok)]

    # Import inside `if` branch must NOT leak into sibling `else` branch
    branch_import_leak = tmp_path / "test_branch_import_leak.py"
    branch_import_leak.write_text(
        "\n".join(
            [
                "def test_branch_leak(flag):",
                "    if flag:",
                "        from pkg.core import evaluate_item",
                "    else:",
                "        evaluate_item(2)",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    with pytest.raises(AssertionError, match="evaluate_item"):
        redlines.check_tests_reference_symbols([branch_import_leak], ["evaluate_item"])


# ---------------------------------------------------------------------------
# 3. ImplementationCallGuard (runtime proof including importlib modules)
# ---------------------------------------------------------------------------


def test_implementation_call_guard_with_importlib_and_object_wrapper(tmp_path: Path):
    impl_file = tmp_path / "dynamic_impl.py"
    impl_file.write_text(
        "\n".join(
            [
                "def score_candidate(x):",
                "    return x * 2",
                "",
                "def run_pipeline(x):",
                "    return score_candidate(x) + 1",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    mod = _load_module("dynamic_impl", impl_file)

    # Empty stub test fails assert_called()
    unused_guard = redlines.ImplementationCallGuard(mod.score_candidate)
    assert unused_guard.call_count == 0
    with pytest.raises(AssertionError, match="expected at least 1 call"):
        unused_guard.assert_called()

    # Direct wrapped callable succeeds after real invocation
    assert unused_guard(5) == 10
    assert unused_guard.call_count == 1
    unused_guard.assert_called(min_calls=1)
    with pytest.raises(AssertionError, match="expected at least 2 call"):
        unused_guard.assert_called(min_calls=2)

    # Module/object wrapper tracks attribute calls cleanly
    mod_guard = redlines.ImplementationCallGuard(mod)
    assert mod_guard.score_candidate(3) == 6
    assert mod_guard.call_count == 1
    assert mod_guard.method_calls == {"score_candidate": 1}
    mod_guard.assert_called(min_calls=1)

    # Patch context manager catches internal calls on importlib-loaded modules
    with redlines.ImplementationCallGuard.patch(mod, "score_candidate", min_calls=1) as g:
        assert mod.run_pipeline(4) == 9
        assert g.call_count == 1

    with pytest.raises(AssertionError, match="expected at least 1 call"):
        with redlines.ImplementationCallGuard.patch(mod, "score_candidate", min_calls=1):
            pass


# ---------------------------------------------------------------------------
# 4. audit_dataset.py Holdout Access Ledger (--record-holdout / --check-holdout)
# ---------------------------------------------------------------------------


def test_audit_dataset_holdout_ledger_contamination_and_no_append(tmp_path: Path):
    ds = tmp_path / "holdout.jsonl"
    ds.write_text(json.dumps({"id": "h1", "question": "q", "answer": "A"}) + "\n", encoding="utf-8")
    expected_sha = hashlib.sha256(ds.read_bytes()).hexdigest()
    ledger = tmp_path / ".research" / "holdout_access.jsonl"

    # Standalone --check-holdout before any record exists -> clean (exit 0) and does NOT create file
    chk0 = subprocess.run(
        [
            sys.executable,
            str(AUDITOR_PATH),
            "--check-holdout",
            "--dataset-file",
            str(ds),
            "--holdout-ledger",
            str(ledger),
            "--json",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    chk0_data = json.loads(chk0.stdout)
    assert chk0_data["passed"] is True
    assert chk0_data["holdout"]["status"] == "CLEAN"
    assert not ledger.exists()

    # Record an exploratory/smoke access (standalone, no --input/--splits/--parallel)
    rec_exp = subprocess.run(
        [
            sys.executable,
            str(AUDITOR_PATH),
            "--record-holdout",
            "--dataset-file",
            str(ds),
            "--split",
            "dev_holdout",
            "--run-kind",
            "smoke",
            "--note",
            "initial smoke probe",
            "--holdout-ledger",
            str(ledger),
            "--json",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    rec_exp_data = json.loads(rec_exp.stdout)
    assert rec_exp_data["passed"] is True
    assert rec_exp_data["holdout"]["recorded"] is True
    assert rec_exp_data["holdout"]["dataset_sha256"] == expected_sha
    ledger_before = ledger.read_text(encoding="utf-8")
    assert len(ledger_before.splitlines()) == 1

    # Attempting to record confirm on the same dataset_sha256 MUST fail with HOLDOUT_CONTAMINATION
    # and MUST NOT append to the ledger!
    rec_conf = subprocess.run(
        [
            sys.executable,
            str(AUDITOR_PATH),
            "--record-holdout",
            "--dataset-sha256",
            expected_sha,
            "--split",
            "test",
            "--run-kind",
            "confirm",
            "--holdout-ledger",
            str(ledger),
            "--json",
        ],
        capture_output=True,
        text=True,
    )
    assert rec_conf.returncode == 1
    conf_data = json.loads(rec_conf.stdout)
    assert conf_data["passed"] is False
    assert conf_data["holdout"]["status"] == "HOLDOUT_CONTAMINATION"
    assert conf_data["holdout"]["recorded"] is False
    assert ledger.read_text(encoding="utf-8") == ledger_before

    # --check-holdout for final_eval also fails with exit 1
    chk_final = subprocess.run(
        [
            sys.executable,
            str(AUDITOR_PATH),
            "--check-holdout",
            "--dataset-sha256",
            expected_sha,
            "--run-kind",
            "final_eval",
            "--holdout-ledger",
            str(ledger),
        ],
        capture_output=True,
        text=True,
    )
    assert chk_final.returncode == 1
    assert "HOLDOUT_CONTAMINATION" in chk_final.stdout
    assert ledger.read_text(encoding="utf-8") == ledger_before

    # Unseen dataset SHA-256 can be recorded cleanly as confirm
    fresh_ds = tmp_path / "fresh_test.jsonl"
    fresh_ds.write_text(json.dumps({"id": "t1", "question": "q2", "answer": "B"}) + "\n", encoding="utf-8")
    rec_fresh = subprocess.run(
        [
            sys.executable,
            str(AUDITOR_PATH),
            "--record-holdout",
            "--dataset-file",
            str(fresh_ds),
            "--split",
            "test",
            "--run-kind",
            "confirm",
            "--holdout-ledger",
            str(ledger),
            "--json",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(rec_fresh.stdout)["passed"] is True
    assert len(ledger.read_text(encoding="utf-8").splitlines()) == 2


# ---------------------------------------------------------------------------
# 5. builder_preflight_checklist.md contract checks
# ---------------------------------------------------------------------------


def test_builder_preflight_checklist_contains_required_gates():
    text = CHECKLIST_PATH.read_text(encoding="utf-8")
    assert "正对照" in text
    assert "负对照" in text
    assert "确定性单测无望早停门槛" in text
    assert "只追加不篡改的保留集访问账本" in text
    assert ".research/holdout_access.jsonl" in text
    assert "--record-holdout" in text
    assert "--check-holdout" in text
    assert "HOLDOUT_CONTAMINATION" in text
    assert "(s + (N - n)) / N < q" in text
    assert "p-value peeking" in text.lower()
