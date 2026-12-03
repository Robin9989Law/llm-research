"""Self-test suite for llm-research redline utilities, dataset auditor, hooks, and templates."""

from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_PATH = REPO_ROOT / "skills" / "experiment-redline-audit" / "examples" / "test_redlines_template.py"
AUDITOR_PATH = REPO_ROOT / "skills" / "experiment-redline-audit" / "scripts" / "audit_dataset.py"
HOOK_PATH = REPO_ROOT / "scripts" / "ensure_global_rules.py"
HANDOFF_PATH = REPO_ROOT / "skills" / "multi-session-research-ops" / "references" / "handoff_templates.md"


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


redlines = _load_module("test_redlines_template", TEMPLATE_PATH)
auditor = _load_module("audit_dataset", AUDITOR_PATH)


# ---------------------------------------------------------------------------
# 1. GoldAccessTrap hardening
# ---------------------------------------------------------------------------


def test_gold_access_trap_nested_and_collection_reads():
    trap = redlines.GoldAccessTrap(
        {
            "question": "What is 2+2?",
            "meta": {"source": "math", "answer": "4"},
            "items": [{"id": 1, "gold": "secret_list"}],
            "tup": ({"answer": "secret_tuple"},),
        }
    )
    assert trap["question"] == "What is 2+2?"
    assert trap["meta"]["source"] == "math"
    trap.assert_zero_reads()

    assert trap["meta"]["answer"] == "4"
    assert trap["items"][0]["gold"] == "secret_list"
    assert trap["tup"][0]["answer"] == "secret_tuple"
    assert len(trap.reads) == 3
    with pytest.raises(AssertionError):
        trap.assert_zero_reads()


def test_gold_access_trap_dynamic_setitem_and_copy():
    trap = redlines.GoldAccessTrap({"question": "q", "meta": {"answer": "B"}})
    trap["added"] = {"gold": "C"}
    trap.assert_zero_reads()

    copied = trap.copy()
    assert isinstance(copied, redlines.GoldAccessTrap)
    trap.assert_zero_reads()

    assert copied["meta"]["answer"] == "B"
    assert copied["added"]["gold"] == "C"
    assert len(trap.reads) == 2


def test_gold_access_trap_pop_popitem_setdefault_do_not_leak_silently():
    t1 = redlines.GoldAccessTrap({"question": "q", "answer": "B"})
    assert t1.pop("answer") == "B"
    assert t1.reads == ["answer"]

    t2 = redlines.GoldAccessTrap({"question": "q", "gold": "C"})
    key, val = t2.popitem()
    assert (key, val) == ("gold", "C")
    assert t2.reads == ["gold"]

    t3 = redlines.GoldAccessTrap({"question": "q"})
    assert t3.setdefault("answer", "D") == "D"
    assert t3.reads == ["answer"]


def test_gold_access_trap_update_ior_del_reversed_clear_and_str_guard():
    with pytest.raises(TypeError, match="bare str"):
        redlines.GoldAccessTrap({"answer": "A"}, protected_keys="answer")

    # update() wraps newly added nested dicts and hits overwritten protected keys
    trap = redlines.GoldAccessTrap({"question": "q", "answer": "B"})
    trap.update({"meta": {"gold": "G"}})
    trap.assert_zero_reads()
    assert trap["meta"]["gold"] == "G"
    assert trap.reads == ["meta.gold"]

    trap_overwrite = redlines.GoldAccessTrap({"question": "q", "answer": "B"})
    trap_overwrite.update({"answer": "C"})
    assert trap_overwrite.reads == ["answer"]

    # |= (__ior__) wraps newly added nested dicts and hits overwritten protected keys
    trap_ior = redlines.GoldAccessTrap({"question": "q", "gold": "G1"})
    trap_ior |= {"extra": {"answer": "A1"}}
    trap_ior.assert_zero_reads()
    assert trap_ior["extra"]["answer"] == "A1"
    assert trap_ior.reads == ["extra.answer"]

    trap_ior |= {"gold": "G2"}
    assert "gold" in trap_ior.reads

    # reversed() hits protected keys during reverse iteration
    trap_rev = redlines.GoldAccessTrap({"question": "q", "answer": "B"})
    assert list(reversed(trap_rev)) == ["answer", "question"]
    assert trap_rev.reads == ["answer"]

    # del hits protected keys
    trap_del = redlines.GoldAccessTrap({"question": "q", "answer": "B"})
    del trap_del["answer"]
    assert trap_del.reads == ["answer"]

    # clear() records all nested protected keys
    trap_clr = redlines.GoldAccessTrap({"question": "q", "nested": {"gold": "Z"}})
    trap_clr.clear()
    assert trap_clr.reads == ["nested.gold"]
    assert len(trap_clr) == 0


@pytest.mark.parametrize(
    "caller",
    [
        lambda t: str(t),
        lambda t: repr(t),
        lambda t: f"{t}",
        lambda t: t == {"question": "q", "nested": {"items": [{"gold": "Z"}]}},
        lambda t: t != {"question": "q"},
    ],
)
def test_gold_access_trap_str_repr_format_eq_ne_record_nested_keys(caller):
    trap = redlines.GoldAccessTrap({"question": "q", "nested": {"items": [{"gold": "Z"}]}})
    _ = caller(trap)
    assert trap.reads, "Expected str/repr/format/eq/ne to record nested protected key"


# ---------------------------------------------------------------------------
# 2. THINK_PARSER_CASES & PREFILLED_THINK_PARSER_CASES
# ---------------------------------------------------------------------------


def _reference_strip_think(text: str, *, initial_depth: int = 0) -> tuple[str, bool]:
    depth = initial_depth
    out: list[str] = []
    i = 0
    tag_re = re.compile(r"<(/?)think\b[^>]*>", re.IGNORECASE)
    for m in tag_re.finditer(text):
        if depth == 0:
            out.append(text[i : m.start()])
        if m.group(1) == "/":
            depth = max(0, depth - 1)
        else:
            depth += 1
        i = m.end()
    if depth == 0:
        out.append(text[i:])
    return "".join(out), depth > 0


def _reference_parse(text: str, *, initial_depth: int = 0) -> tuple[str | None, str]:
    stripped, unclosed = _reference_strip_think(text, initial_depth=initial_depth)
    if unclosed:
        return None, "unclosed_think"
    m = re.search(r"(?:答案|Answer)\s*[:：]\s*\*{0,2}([A-D])\*{0,2}", stripped)
    if m:
        return m.group(1), "ok"
    return None, "no_match"


def test_think_parser_cases_and_prefilled_cases():
    cases_text = [c[0] for c in redlines.THINK_PARSER_CASES]
    assert all("could the answer is B?" not in t for t in cases_text)
    assert any("could the answer be B?" in t for t in cases_text)
    assert ('<think type="cot">inner</think>\nAnswer: C', "C") in redlines.THINK_PARSER_CASES

    redlines.check_parser_redlines(lambda t: _reference_parse(t, initial_depth=0))
    redlines.check_prefilled_parser_redlines(lambda t: _reference_parse(t, initial_depth=1))

    # Optional custom cases override
    redlines.check_parser_redlines(
        lambda t: _reference_parse(t, initial_depth=0),
        cases=[('<think type="cot">inner</think>\nAnswer: C', "C")],
    )


# ---------------------------------------------------------------------------
# 3. dual_counterexample_gate_check
# ---------------------------------------------------------------------------


class _NonBoolTruthy:
    def __bool__(self) -> bool:
        return True


def test_dual_counterexample_gate_check():
    with pytest.raises(ValueError):
        redlines.dual_counterexample_gate_check(
            lambda rows: {"passed": True},
            lambda: [{}],
            lambda rng: [{}],
            n_null_trials=0,
        )

    for bad_fpr in (-0.01, 1.01, float("nan")):
        with pytest.raises(ValueError, match="max_false_positive_rate"):
            redlines.dual_counterexample_gate_check(
                lambda rows: {"passed": True},
                lambda: [{}],
                lambda rng: [{}],
                n_null_trials=2,
                max_false_positive_rate=bad_fpr,
            )

    with pytest.raises(AssertionError):
        redlines.dual_counterexample_gate_check(
            lambda rows: {"score": 1.0},
            lambda: [{}],
            lambda rng: [{}],
            n_null_trials=5,
        )

    # Reject truthy non-bool strings/ints/custom objects in extreme_positive and null trials
    for bad_val in ("false", "true", 1, 0, _NonBoolTruthy()):
        with pytest.raises(AssertionError, match="must be bool or numpy.bool_"):
            redlines.dual_counterexample_gate_check(
                lambda rows, v=bad_val: {"passed": v},
                lambda: [{}],
                lambda rng: [{}],
                n_null_trials=2,
            )

    # Reject missing "passed" in paired null verdict
    null_missing_calls = {"n": 0}

    def eval_missing_in_null(rows):
        null_missing_calls["n"] += 1
        if null_missing_calls["n"] == 1:
            return {"passed": True}
        return {"score": 0.0}

    with pytest.raises(AssertionError, match="missing required 'passed' key"):
        redlines.dual_counterexample_gate_check(
            eval_missing_in_null,
            lambda: [{}],
            lambda rng: [{}],
            n_null_trials=2,
        )

    # Reject "false" string in paired null verdict (bool("false") used to count as True!)
    null_str_calls = {"n": 0}

    def eval_str_in_null(rows):
        null_str_calls["n"] += 1
        if null_str_calls["n"] == 1:
            return {"passed": True}
        return {"passed": "false"}

    with pytest.raises(AssertionError, match="must be bool or numpy.bool_"):
        redlines.dual_counterexample_gate_check(
            eval_str_in_null,
            lambda: [{}],
            lambda rng: [{}],
            n_null_trials=2,
        )

    # Compatible with real numpy.bool_ when numpy is available
    np = pytest.importorskip("numpy")
    calls = {"n": 0}

    def eval_fn(rows):
        calls["n"] += 1
        if calls["n"] == 1:
            return {"passed": np.bool_(True)}
        return {"passed": np.bool_(False)}

    redlines.dual_counterexample_gate_check(
        eval_fn,
        lambda: [{"x": 1}],
        lambda rng: [{"x": 0}],
        n_null_trials=10,
        max_false_positive_rate=0.10,
    )


# ---------------------------------------------------------------------------
# 4. check_prompt_examples_valid_json
# ---------------------------------------------------------------------------


def test_check_prompt_examples_valid_json():
    ok_prompt = (
        "Ignore jsonl:\n```jsonl\n{\"a\": 1}\n{\"b\": 2}\n```\n"
        "Ignore json5:\n```json5\n{a: 1}\n```\n"
        "Valid upper:\n```JSON\n{\"answer\": \"<letter>\"}\n```\n"
        "Inline:\n```json {\"ok\": true} ```\n"
        "Backticks inside JSON string:\n```json\n{\"snippet\": \"```python\\nx=1\\n```\"}\n```"
    )
    assert redlines.check_prompt_examples_valid_json([ok_prompt]) == 3

    with pytest.raises(AssertionError, match="Non-standard JSON constant"):
        redlines.check_prompt_examples_valid_json(['```json\n{"x": NaN}\n```'])

    with pytest.raises(AssertionError, match="Non-standard JSON constant"):
        redlines.check_prompt_examples_valid_json(['```json\n{"x": Infinity}\n```'])

    with pytest.raises(AssertionError, match="Unclosed ```json fence"):
        redlines.check_prompt_examples_valid_json(['```json\n{"x": 1}\n'])

    with pytest.raises(AssertionError, match="Unclosed ```json fence"):
        redlines.check_prompt_examples_valid_json(['```json\n{"x": 1}\n```python\nprint(1)\n```'])


# ---------------------------------------------------------------------------
# 5. check_prompt_no_gold_leak
# ---------------------------------------------------------------------------


def test_check_prompt_no_gold_leak():
    # Empty prompt_records fails unless allow_empty=True
    with pytest.raises(AssertionError, match="must not be empty"):
        redlines.check_prompt_no_gold_leak([])
    redlines.check_prompt_no_gold_leak([], allow_empty=True)

    # Missing forbidden_key fails loudly by default (typo protection)
    with pytest.raises(AssertionError, match="missing required 'forbidden_substrings'"):
        redlines.check_prompt_no_gold_leak([{"prompt": "hello", "forbiden": "secret"}])

    # Dict keys must NOT trigger leak; None/empty ignored; min_token_len respected
    redlines.check_prompt_no_gold_leak(
        [
            {
                "prompt": "Provide your answer for A, B, C, or D.",
                "forbidden_substrings": {"answer": "secret_gold", "extra": [None, "", "  ", "B"]},
            }
        ],
        min_token_len=2,
    )

    # Whitespace/case normalization
    with pytest.raises(AssertionError):
        redlines.check_prompt_no_gold_leak(
            [{"prompt": "Target is   PARIS\n  France.", "forbidden_substrings": "paris france"}]
        )

    # Comma-stripped numeric match (int and float)
    with pytest.raises(AssertionError):
        redlines.check_prompt_no_gold_leak(
            [{"prompt": "Budget equals 12,500 USD.", "forbidden_substrings": 12500}]
        )
    with pytest.raises(AssertionError):
        redlines.check_prompt_no_gold_leak(
            [{"prompt": "Score equals 1,000.0 points.", "forbidden_substrings": 1000.0}]
        )

    # Scalar float
    with pytest.raises(AssertionError):
        redlines.check_prompt_no_gold_leak(
            [{"prompt": "Optimal is 3.1415.", "forbidden_substrings": 3.1415}]
        )


# ---------------------------------------------------------------------------
# 6. check_resume_idempotency
# ---------------------------------------------------------------------------


def test_check_resume_idempotency_nan_and_ignore_keys():
    with pytest.raises(AssertionError, match="must not be empty"):
        redlines.check_resume_idempotency(
            lambda: [],
            lambda: [],
            key_fn=lambda r: r["id"],
        )
    redlines.check_resume_idempotency(
        lambda: [],
        lambda: [],
        key_fn=lambda r: r["id"],
        allow_empty=True,
    )

    with pytest.raises(TypeError, match="bare str"):
        redlines.check_resume_idempotency(
            lambda: [{"id": 1}],
            lambda: [{"id": 1}],
            key_fn=lambda r: r["id"],
            ignore_keys="latency_ms",  # type: ignore[arg-type]
        )

    full = [
        {"id": 1, "val": float("nan"), "latency_ms": 10.2, "meta": {"latency_ms": 1}},
        {"id": 2, "val": 0.5, "latency_ms": 20.0},
    ]
    resumed = [
        {"id": 1, "val": float("nan"), "latency_ms": 99.9, "meta": {"latency_ms": 5}},
        {"id": 2, "val": 0.5, "latency_ms": 12.1},
    ]
    redlines.check_resume_idempotency(
        lambda: full,
        lambda: resumed,
        key_fn=lambda r: r["id"],
        ignore_keys=("latency_ms",),
    )

    with pytest.raises(AssertionError):
        redlines.check_resume_idempotency(
            lambda: [{"id": 1, "flag": True}],
            lambda: [{"id": 1, "flag": 1}],
            key_fn=lambda r: r["id"],
        )


# ---------------------------------------------------------------------------
# 7. audit_dataset.py fixes
# ---------------------------------------------------------------------------


def test_audit_dataset_executable_and_bom_and_id_types(tmp_path: Path):
    assert os.access(AUDITOR_PATH, os.X_OK), "audit_dataset.py must be executable (+x)"

    # UTF-8 BOM + integer 0 ID allowed, single-class emits warning
    bom_file = tmp_path / "bom.jsonl"
    bom_file.write_bytes(
        b"\xef\xbb\xbf"
        + (json.dumps({"id": 0, "question": "q0", "answer": "A"}) + "\n").encode("utf-8")
        + (json.dumps({"id": 1, "question": "q1", "answer": "A"}) + "\n").encode("utf-8")
    )
    res = auditor.audit_single(
        bom_file,
        id_field="id",
        text_field="question",
        label_field="answer",
        stratum_field=None,
        min_stratum_frac=0.05,
    )
    assert res["passed"] is True
    assert res["n_unique_ids"] == 2
    assert any("single-class dataset" in w for w in res["warnings"])

    # bool/dict/list rejected as IDs
    assert auditor._extract_id({"id": True}, "id") is None
    assert auditor._extract_id({"id": False}, "id") is None
    assert auditor._extract_id({"id": {"k": 1}}, "id") is None
    assert auditor._extract_id({"id": [1]}, "id") is None
    assert auditor._extract_id({"id": 0}, "id") == "0"


def test_audit_dataset_empty_splits_and_parallel_failures(tmp_path: Path):
    empty = tmp_path / "empty.jsonl"
    empty.write_text("   \n\n", encoding="utf-8")

    # --input fails on 0-row file
    proc = subprocess.run(
        [sys.executable, str(AUDITOR_PATH), "--input", str(empty)],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 1

    # --splits fails on <2 files
    s1 = tmp_path / "s1.jsonl"
    s1.write_text(json.dumps({"id": "1", "question": "q1"}) + "\n", encoding="utf-8")
    assert auditor.audit_splits([s1], id_field="id", text_field="question")["passed"] is False

    # --splits ignores blank texts for overlap when other texts exist, but fails if 0 non-blank texts
    s2 = tmp_path / "s2.jsonl"
    s1.write_text(
        json.dumps({"id": "1", "question": "   "}) + "\n" + json.dumps({"id": "2", "question": "alpha"}) + "\n",
        encoding="utf-8",
    )
    s2.write_text(
        json.dumps({"id": "3", "question": ""}) + "\n" + json.dumps({"id": "4", "question": "beta"}) + "\n",
        encoding="utf-8",
    )
    assert auditor.audit_splits([s1, s2], id_field="id", text_field="question")["passed"] is True

    s_blank_only = tmp_path / "s_blank.jsonl"
    s_blank_only.write_text(json.dumps({"id": "5", "question": "   "}) + "\n", encoding="utf-8")
    sp_blank = auditor.audit_splits([s1, s_blank_only], id_field="id", text_field="question")
    assert sp_blank["passed"] is False
    assert str(s_blank_only) in sp_blank["empty_text_splits"]

    # --splits fails on missing ID
    s_noid = tmp_path / "s_noid.jsonl"
    s_noid.write_text(json.dumps({"id": False, "question": "gamma"}) + "\n", encoding="utf-8")
    assert auditor.audit_splits([s1, s_noid], id_field="id", text_field="question")["passed"] is False

    # --parallel: empty suffix, null label, bool-vs-int mismatch
    p_src = tmp_path / "src.jsonl"
    p_tgt = tmp_path / "tgt.jsonl"
    p_src.write_text(
        "\n".join(
            [
                json.dumps({"id": "ds/", "answer": "A"}),
                json.dumps({"id": "ds/1", "answer": None}),
                json.dumps({"id": "ds/2", "answer": True}),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    p_tgt.write_text(
        "\n".join(
            [
                json.dumps({"id": "zh/", "answer": "A"}),
                json.dumps({"id": "zh/1", "answer": None}),
                json.dumps({"id": "zh/2", "answer": 1}),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    pa = auditor.audit_parallel(p_src, p_tgt, id_field="id", label_field="answer")
    assert pa["passed"] is False
    assert pa["src_empty_id_suffix_rows"] == 1
    assert pa["tgt_empty_id_suffix_rows"] == 1
    assert pa["src_missing_label_rows"] == 1
    assert pa["tgt_missing_label_rows"] == 1
    assert pa["n_label_mismatches"] == 1


def test_audit_dataset_true_counts_beyond_sample_10(tmp_path: Path):
    bad = tmp_path / "bad15.jsonl"
    bad.write_text("not json\n" * 15, encoding="utf-8")
    res = auditor.audit_single(
        bad,
        id_field="id",
        text_field="question",
        label_field="answer",
        stratum_field=None,
        min_stratum_frac=0.05,
    )
    assert res["n_malformed_json_lines"] == 15
    assert len(res["malformed_json_lines"]) == 10

    proc = subprocess.run(
        [sys.executable, str(AUDITOR_PATH), "--input", str(bad)],
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 1
    assert "malformed=15" in proc.stdout


def test_audit_dataset_round2_nan_nested_bool_blank_label_and_oserror(tmp_path: Path):
    # NaN / Infinity rejected in JSONL
    nan_file = tmp_path / "nan.jsonl"
    nan_file.write_text('{"id": "1", "question": "q", "answer": NaN}\n', encoding="utf-8")
    res_nan = auditor.audit_single(
        nan_file,
        id_field="id",
        text_field="question",
        label_field="answer",
        stratum_field=None,
        min_stratum_frac=0.05,
    )
    assert res_nan["passed"] is False
    assert res_nan["n_malformed_json_lines"] == 1

    # 100% missing text_field / label_field warnings
    wrong_fields = tmp_path / "wrong_fields.jsonl"
    wrong_fields.write_text(
        json.dumps({"id": "1", "prompt": "hello", "gold": "A"}) + "\n",
        encoding="utf-8",
    )
    res_warn = auditor.audit_single(
        wrong_fields,
        id_field="id",
        text_field="question",
        label_field="answer",
        stratum_field=None,
        min_stratum_frac=0.05,
    )
    assert res_warn["passed"] is True
    assert any("lack non-empty `question`" in w for w in res_warn["warnings"])
    assert any("lack non-blank `answer`" in w for w in res_warn["warnings"])

    # audit_splits records full disambiguated path strings (not just basename)
    d1 = tmp_path / "a"
    d2 = tmp_path / "b"
    d1.mkdir()
    d2.mkdir()
    f1 = d1 / "split.jsonl"
    f2 = d2 / "split.jsonl"
    f1.write_text(json.dumps({"id": "1", "question": "same text"}) + "\n", encoding="utf-8")
    f2.write_text(json.dumps({"id": "1", "question": "same text"}) + "\n", encoding="utf-8")
    sp_ov = auditor.audit_splits([f1, f2], id_field="id", text_field="question")
    assert sp_ov["passed"] is False
    assert sp_ov["overlaps"][0]["pair"] == [str(f1), str(f2)]

    # audit_parallel nested [True] vs [1] and blank string label
    ps = tmp_path / "p_src.jsonl"
    pt = tmp_path / "p_tgt.jsonl"
    ps.write_text(
        json.dumps({"id": "en/1", "answer": [True]})
        + "\n"
        + json.dumps({"id": "en/2", "answer": "   "})
        + "\n",
        encoding="utf-8",
    )
    pt.write_text(
        json.dumps({"id": "zh/1", "answer": [1]})
        + "\n"
        + json.dumps({"id": "zh/2", "answer": "B"})
        + "\n",
        encoding="utf-8",
    )
    pa = auditor.audit_parallel(ps, pt, id_field="id", label_field="answer")
    assert pa["passed"] is False
    assert pa["n_label_mismatches"] == 1
    assert pa["src_missing_label_rows"] == 1

    # Missing file with --json returns exit code 1 with structured JSON error
    missing = tmp_path / "does_not_exist.jsonl"
    proc_err = subprocess.run(
        [sys.executable, str(AUDITOR_PATH), "--input", str(missing), "--json"],
        capture_output=True,
        text=True,
    )
    assert proc_err.returncode == 1
    err_payload = json.loads(proc_err.stdout)
    assert err_payload["passed"] is False
    assert "FileNotFoundError" in err_payload["error"]


# ---------------------------------------------------------------------------
# 8. ensure_global_rules.py, hooks.json, and install.sh
# ---------------------------------------------------------------------------


def test_ensure_global_rules_idempotent_and_broken_symlink(tmp_path: Path):
    env = os.environ.copy()
    env["GEMINI_HOME"] = str(tmp_path)
    env["PLUGIN_ROOT"] = str(REPO_ROOT)

    first = subprocess.run(
        [sys.executable, str(HOOK_PATH)],
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    payload1 = json.loads(first.stdout)
    assert "injectSteps" in payload1
    dst = tmp_path / "config" / "rules" / "epistemic-discipline.md"
    assert dst.is_file()

    # Customize and rerun -> must remain untouched and return "{}"
    dst.write_text("custom", encoding="utf-8")
    second = subprocess.run(
        [sys.executable, str(HOOK_PATH)],
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    assert json.loads(second.stdout) == {}
    assert dst.read_text(encoding="utf-8") == "custom"

    # Pre-existing broken symlink must NOT be clobbered
    dst.unlink()
    broken_target = tmp_path / "nonexistent_target.md"
    dst.symlink_to(broken_target)
    assert dst.is_symlink() and not dst.exists()
    third = subprocess.run(
        [sys.executable, str(HOOK_PATH)],
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    assert json.loads(third.stdout) == {}
    assert dst.is_symlink()
    assert os.readlink(dst) == str(broken_target)


def test_hooks_json_cwd_independent_and_fail_open(tmp_path: Path):
    hooks = json.loads((REPO_ROOT / "hooks.json").read_text(encoding="utf-8"))
    cmd = hooks["llm-research-global-rules"]["SessionStart"][0]["command"]

    # Case 1: Launched from cwd=/tmp with PLUGIN_ROOT unset, found via GEMINI_HOME
    gem1 = tmp_path / "gem1"
    plugin_link = gem1 / "config" / "plugins" / "llm-research"
    plugin_link.parent.mkdir(parents=True, exist_ok=True)
    plugin_link.symlink_to(REPO_ROOT)

    env1 = os.environ.copy()
    env1.pop("PLUGIN_ROOT", None)
    env1.pop("AGY_PLUGIN_ROOT", None)
    env1["GEMINI_HOME"] = str(gem1)

    res1 = subprocess.run(
        cmd,
        shell=True,
        cwd="/tmp",
        env=env1,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "injectSteps" in json.loads(res1.stdout)
    assert (gem1 / "config" / "rules" / "epistemic-discipline.md").is_file()

    # Case 2: Script not found anywhere -> fail open with {} and exit 0
    gem2 = tmp_path / "gem2"
    gem2.mkdir()
    env2 = os.environ.copy()
    env2.pop("PLUGIN_ROOT", None)
    env2.pop("AGY_PLUGIN_ROOT", None)
    env2["GEMINI_HOME"] = str(gem2)
    env2["HOME"] = str(tmp_path / "empty_home")

    res2 = subprocess.run(
        cmd,
        shell=True,
        cwd="/tmp",
        env=env2,
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(res2.stdout) == {}


def test_install_sh_broken_symlink_backup_outside_rules_and_symlink_self_sync(tmp_path: Path):
    install_sh = REPO_ROOT / "scripts" / "install.sh"
    gem = tmp_path / "gemini_home"
    rules_dir = gem / "config" / "rules"
    rules_dir.mkdir(parents=True, exist_ok=True)
    rule_dst = rules_dir / "epistemic-discipline.md"

    # Pre-existing broken symlink at RULE_DST
    rule_dst.symlink_to(tmp_path / "dangling_rule.md")
    assert rule_dst.is_symlink() and not rule_dst.exists()

    # Symlinked plugin destination pointing to REPO_ROOT (must NOT rsync --delete over itself)
    plugin_dst = gem / "config" / "plugins" / "llm-research"
    plugin_dst.parent.mkdir(parents=True, exist_ok=True)
    plugin_dst.symlink_to(REPO_ROOT)

    env = os.environ.copy()
    env["GEMINI_HOME"] = str(gem)
    env["PATH"] = "/usr/bin:/bin"  # avoid triggering external agy validate on temp dir

    res = subprocess.run(
        ["bash", str(install_sh)],
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "already running from" in res.stdout
    assert rule_dst.is_file() and not rule_dst.is_symlink()
    # Backup must live outside config/rules/
    assert list(rules_dir.iterdir()) == [rule_dst]
    backups = list((gem / "config" / "rules-backups").glob("epistemic-discipline.md.bak.*"))
    assert len(backups) == 1
    assert backups[0].is_symlink()

    # Also test missing RULE_SRC check in a copied repo without global-rules
    fake_repo = tmp_path / "fake_repo"
    (fake_repo / "scripts").mkdir(parents=True)
    shutil.copy2(install_sh, fake_repo / "scripts" / "install.sh")
    fail_res = subprocess.run(
        ["bash", str(fake_repo / "scripts" / "install.sh")],
        env=env,
        capture_output=True,
        text=True,
    )
    assert fail_res.returncode == 1
    assert "Global rule source not found" in fail_res.stderr


# ---------------------------------------------------------------------------
# 9. handoff_templates.md payload builders
# ---------------------------------------------------------------------------


def test_handoff_templates_payload_builders_self_contained():
    text = HANDOFF_PATH.read_text(encoding="utf-8")
    assert "PROJECT_FIELD" not in text
    assert "--data-binary @-" not in text
    assert "PROJECT_NAME='<project_name>'" in text

    bash_blocks = re.findall(r"```bash\n(.*?)\n```", text, flags=re.DOTALL)
    assert len(bash_blocks) == 3

    # Extract each `python3 -c '...'` snippet (4 snippets across the 3 blocks)
    py_snippets: list[str] = []
    for block in bash_blocks:
        assert "set -euo pipefail" in block
        assert '-d "$PAYLOAD"' in block
        snippets = re.findall(r"python3 -c '\n(.*?)\n'", block, flags=re.DOTALL)
        assert snippets, f"Expected python3 -c JSON builder in bash block:\n{block}"
        py_snippets.extend(snippets)
    assert len(py_snippets) == 4

    tricky_name = "Robin's Lab \"Alpha\" \\ v1\nline2"
    for pid_val in ("", "proj-123"):
        env = os.environ.copy()
        env["PROJECT_NAME"] = tricky_name
        env["ANTIGRAVITY_CONVERSATION_ID"] = "coord-001"
        if pid_val:
            env["ANTIGRAVITY_PROJECT_ID"] = pid_val
        else:
            env.pop("ANTIGRAVITY_PROJECT_ID", None)

        payloads = []
        for code in py_snippets:
            proc = subprocess.run(
                [sys.executable, "-c", code],
                capture_output=True,
                text=True,
                env=env,
                check=True,
            )
            payloads.append(json.loads(proc.stdout))

        # Step 1 ListConversations
        if pid_val:
            assert payloads[0]["projectId"] == pid_val
        else:
            assert "projectId" not in payloads[0]

        # Step 2 UpdateConversation
        assert payloads[1]["conversationId"] == "coord-001"
        assert payloads[1]["annotations"]["title"].startswith(tricky_name)

        # Step 3a Blind Reviewer
        assert payloads[2]["model"] == "gemini-4-neon-high"
        assert payloads[2]["title"].startswith(tricky_name)

        # Step 3b GPU Experiment Runner
        assert payloads[3]["model"] == "gemini-4-hydrogen-high"
        assert payloads[3]["title"].startswith(tricky_name)


def test_multi_session_skill_models_and_priority_parallel_dispatch():
    skill_text = (REPO_ROOT / "skills" / "multi-session-research-ops" / "SKILL.md").read_text(encoding="utf-8")
    assert "gemini-4-hydrogen-high" in skill_text
    assert "gemini-4-neon-high" in skill_text
    assert "Priority-Ordered Parallel Subagent Dispatch" in skill_text
    assert "P0" in skill_text and "P1" in skill_text and "P2" in skill_text

