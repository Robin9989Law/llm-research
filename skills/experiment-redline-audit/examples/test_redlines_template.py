"""Reusable pytest redline counterexample templates.

Copy and adapt into a project's `tests/test_adversarial_redlines.py`.
Remember the Red-First rule: verify a test fails RED on the buggy code
before accepting a green pass.
"""

from __future__ import annotations

import json
import math
import random
import re
import sys
from typing import Any, Callable, Iterable, NoReturn, Sequence


class GoldAccessTrap(dict):
    """Dictionary proxy that logs any read/inspection of protected gold keys.

    Recursively wraps nested dicts (including dicts inside lists/tuples) so
    nested path reads append to the root trap's ``reads``. Immune to broad
    ``try ... except Exception`` swallowing because reads still record into
    ``self.reads`` even if an exception is raised or caught.
    """

    def __init__(
        self,
        data: dict[str, Any],
        protected_keys: Sequence[str] = ("answer", "gold"),
        *,
        _reads: list[str] | None = None,
        _path: str = "",
    ):
        if isinstance(protected_keys, str):
            raise TypeError("protected_keys must be a sequence of key strings, not a bare str")
        self.protected = set(protected_keys)
        self.reads: list[str] = _reads if _reads is not None else []
        self._path = _path
        wrapped = {k: self._wrap(v, self._child_path(k)) for k, v in dict(data).items()}
        super().__init__(wrapped)

    def _child_path(self, key: Any) -> str:
        return f"{self._path}.{key}" if self._path else str(key)

    def _wrap(self, value: Any, path: str) -> Any:
        if isinstance(value, GoldAccessTrap):
            if value.reads is self.reads and value.protected == self.protected:
                return value
            return GoldAccessTrap(
                {k: v for k, v in dict.items(value)},
                protected_keys=tuple(self.protected),
                _reads=self.reads,
                _path=path,
            )
        if isinstance(value, dict):
            return GoldAccessTrap(
                value,
                protected_keys=tuple(self.protected),
                _reads=self.reads,
                _path=path,
            )
        if isinstance(value, list):
            return [self._wrap(item, f"{path}[{i}]") for i, item in enumerate(value)]
        if isinstance(value, tuple):
            return tuple(self._wrap(item, f"{path}[{i}]") for i, item in enumerate(value))
        return value

    def _hit(self, key: Any) -> None:
        if key in self.protected:
            self.reads.append(self._child_path(key))

    def _record_all_protected(self) -> None:
        def _walk(obj: Any, prefix: str) -> None:
            if isinstance(obj, dict):
                for k, v in dict.items(obj):
                    key_path = f"{prefix}.{k}" if prefix else str(k)
                    if k in self.protected:
                        self.reads.append(key_path)
                    _walk(v, key_path)
            elif isinstance(obj, (list, tuple)):
                for i, item in enumerate(obj):
                    _walk(item, f"{prefix}[{i}]")

        _walk(self, self._path)

    def __getitem__(self, key: str) -> Any:
        self._hit(key)
        return super().__getitem__(key)

    def __setitem__(self, key: str, value: Any) -> None:
        super().__setitem__(key, self._wrap(value, self._child_path(key)))

    def __delitem__(self, key: str) -> None:
        self._hit(key)
        super().__delitem__(key)

    def _merge_mapping(self, items: Iterable[tuple[Any, Any]]) -> None:
        for k, v in items:
            if super().__contains__(k):
                self._hit(k)
            super().__setitem__(k, self._wrap(v, self._child_path(k)))

    def update(self, *args: Any, **kwargs: Any) -> None:
        if len(args) > 1:
            raise TypeError(f"update expected at most 1 argument, got {len(args)}")
        items: list[tuple[Any, Any]] = []
        if args:
            arg = args[0]
            if isinstance(arg, GoldAccessTrap):
                arg._record_all_protected()
            if hasattr(arg, "keys"):
                for k in arg.keys():
                    items.append((k, arg[k]))
            else:
                for k, v in arg:
                    items.append((k, v))
        for k, v in kwargs.items():
            items.append((k, v))
        self._merge_mapping(items)

    def __ior__(self, other: Any) -> GoldAccessTrap:
        if isinstance(other, GoldAccessTrap):
            other._record_all_protected()
        if hasattr(other, "keys"):
            items = [(k, other[k]) for k in other.keys()]
        else:
            try:
                it = iter(other)
            except TypeError:
                return NotImplemented
            items = [(k, v) for k, v in it]
        self._merge_mapping(items)
        return self

    def clear(self) -> None:
        self._record_all_protected()
        super().clear()

    def get(self, key: str, default: Any = None) -> Any:
        self._hit(key)
        return super().get(key, default)

    def __contains__(self, key: object) -> bool:
        self._hit(key)
        return super().__contains__(key)

    def pop(self, key: str, *args: Any) -> Any:
        self._hit(key)
        return super().pop(key, *args)

    def popitem(self) -> tuple[str, Any]:
        key, val = super().popitem()
        self._hit(key)
        return key, val

    def setdefault(self, key: str, default: Any = None) -> Any:
        self._hit(key)
        if not super().__contains__(key):
            wrapped = self._wrap(default, self._child_path(key))
            super().__setitem__(key, wrapped)
            return wrapped
        return super().__getitem__(key)

    def copy(self) -> GoldAccessTrap:
        return GoldAccessTrap(
            {k: v for k, v in dict.items(self)},
            protected_keys=tuple(self.protected),
            _reads=self.reads,
            _path=self._path,
        )

    def keys(self):
        for k in super().keys():
            self._hit(k)
        return super().keys()

    def items(self):
        for k in super().keys():
            self._hit(k)
        return super().items()

    def values(self):
        for k in super().keys():
            self._hit(k)
        return super().values()

    def __iter__(self):
        for k in super().__iter__():
            self._hit(k)
            yield k

    def __reversed__(self):
        for k in super().__reversed__():
            self._hit(k)
            yield k

    def __str__(self) -> str:
        self._record_all_protected()
        return super().__str__()

    def __repr__(self) -> str:
        self._record_all_protected()
        return super().__repr__()

    def __format__(self, format_spec: str) -> str:
        self._record_all_protected()
        return super().__format__(format_spec)

    def __eq__(self, other: object) -> bool:
        self._record_all_protected()
        if isinstance(other, GoldAccessTrap):
            other._record_all_protected()
        return super().__eq__(other)

    def __ne__(self, other: object) -> bool:
        self._record_all_protected()
        if isinstance(other, GoldAccessTrap):
            other._record_all_protected()
        return super().__ne__(other)

    def assert_zero_reads(self) -> None:
        assert not self.reads, f"Online pipeline accessed protected gold fields: {self.reads}"


# Counterexamples every thinking-model MCQ / answer parser must handle cleanly.
# Format: (raw_model_output, expected_parsed_letter_or_None)
THINK_PARSER_CASES: list[tuple[str, str | None]] = [
    ("", None),
    ("   \n\t  ", None),
    ("答案:B", "B"),
    ("答案：B", "B"),  # Chinese full-width colon
    ("答案：**B**", "B"),  # Markdown bold
    ("Answer: **C**", "C"),  # English Markdown bold
    ("<think>Answer: B</think>", None),  # Closed think block with no outside text
    ("<think>Wait, could the answer be B? Let me re-check...", None),  # Unclosed truncation must fail
    ("<think>Maybe answer is B? No, wait.</think>\nAnswer: C", "C"),  # Closed think block stripped first
    ("<THINK>Internal Answer: A</THINK>\nAnswer: D", "D"),  # Case-insensitive think tags
    ("<think >Internal Answer: A</think >\nAnswer: B", "B"),  # Spaces/attributes in think tags
    ("<think>First Answer: A</think><think>Second Answer: B</think>\nAnswer: D", "D"),  # Sequential closed blocks
    ("<think>First</think>\n<think>Unclosed tail Answer: B", None),  # Closed + unclosed truncation must fail
    ("The answer is A good approximation, so choose C.\nAnswer: C", "C"),
    ("The answer is A good approximation, so choose C.", None),  # Do not match prose "A good"
    ("<think>Outer <think>inner B</think> still thinking</think>\nAnswer: C", "C"),  # Nested closed think blocks
    ("<think>Outer <think>inner</think> unclosed outer\nAnswer: B", None),  # Nested unclosed truncation must fail
    ('<think type="cot">inner</think>\nAnswer: C', "C"),  # Attributes in think tag
]

# Separate boundary cases for prompts prefilled inside an open `<think>` block (`depth >= 1`).
PREFILLED_THINK_PARSER_CASES: list[tuple[str, str | None]] = [
    ("Still reasoning without closing tag\nAnswer: B", None),
    ("Reasoning finished</think>\nAnswer: B", "B"),
    ("Inner <think>nested</think> then close</think>\nAnswer: C", "C"),
    ("Closed</think>\n<think>Reopened without closing\nAnswer: D", None),
]


def check_parser_redlines(
    parse_fn: Callable[[str], tuple[str | None, str]],
    cases: Sequence[tuple[str, str | None]] = THINK_PARSER_CASES,
) -> None:
    """Run parser redline cases against a project's ``parse_fn(text) -> (pred, reason)``."""
    failures = []
    for text, expected in cases:
        got, reason = parse_fn(text)
        if got != expected:
            failures.append((text, expected, got, reason))
    assert not failures, f"Parser redline failures: {failures}"


def check_prefilled_parser_redlines(
    parse_fn: Callable[[str], tuple[str | None, str]],
    cases: Sequence[tuple[str, str | None]] = PREFILLED_THINK_PARSER_CASES,
) -> None:
    """Run prefilled open-``<think>`` cases against ``parse_fn(text) -> (pred, reason)``."""
    check_parser_redlines(parse_fn, cases=cases)


def _require_bool_passed(verdict: Any, label: str) -> bool:
    assert isinstance(verdict, dict), f"{label} verdict must be a dict, got {type(verdict).__name__}"
    assert "passed" in verdict, f"{label} verdict missing required 'passed' key: {verdict}"
    passed = verdict["passed"]
    np_mod = sys.modules.get("numpy")
    bool_types: tuple[type, ...] = (
        (bool, np_mod.bool_) if np_mod is not None and hasattr(np_mod, "bool_") else (bool,)
    )
    if not isinstance(passed, bool_types):
        cls = type(passed)
        if not (cls.__module__ == "numpy" and cls.__name__ in ("bool_", "bool")):
            raise AssertionError(
                f"{label} verdict['passed'] must be bool or numpy.bool_, "
                f"got {type(passed).__name__}: {passed!r}"
            )
    return bool(passed)


def dual_counterexample_gate_check(
    evaluate_fn: Callable[[Sequence[dict]], dict],
    make_extreme_positive_rows: Callable[[], Sequence[dict]],
    make_paired_null_rows: Callable[[random.Random], Sequence[dict]],
    *,
    n_null_trials: int = 50,
    max_false_positive_rate: float = 0.10,
    seed: int = 0,
) -> None:
    """0-compute stress check for any decomposed metric + pre-registered gate.

    1. Extreme positive case: pure target signal must pass ``evaluate_fn``.
    2. Paired null Monte Carlo: realistic noise with zero true effect must
       keep gate false-positive pass rate <= ``max_false_positive_rate``.
    """
    if n_null_trials < 1:
        raise ValueError(f"n_null_trials must be >= 1, got {n_null_trials}")
    if not (0.0 <= max_false_positive_rate <= 1.0):
        raise ValueError(
            f"max_false_positive_rate must be in [0.0, 1.0], got {max_false_positive_rate}"
        )

    pos_verdict = evaluate_fn(make_extreme_positive_rows())
    assert _require_bool_passed(pos_verdict, "extreme_positive") is True, (
        f"Gate missed extreme positive case: {pos_verdict}"
    )

    rng = random.Random(seed)
    null_passes = 0
    for trial_idx in range(n_null_trials):
        trial_rng = random.Random(rng.randrange(10**9))
        verdict = evaluate_fn(make_paired_null_rows(trial_rng))
        null_passes += int(_require_bool_passed(verdict, f"paired_null[{trial_idx}]"))
    fpr = null_passes / n_null_trials
    assert fpr <= max_false_positive_rate, (
        f"Gate false-positive rate too high under paired null: {null_passes}/{n_null_trials} ({fpr:.1%})"
    )


def _reject_nonfinite_json_constant(token: str) -> NoReturn:
    raise ValueError(f"Non-standard JSON constant {token!r} is not allowed")


def check_prompt_examples_valid_json(
    prompts: Sequence[str],
    *,
    fence_pattern: str | None = None,
    require_at_least_one: bool = True,
) -> int:
    """Verify every embedded JSON example across rendered prompts parses cleanly."""
    total_blocks = 0
    if fence_pattern is not None:
        pattern = re.compile(fence_pattern, re.DOTALL | re.IGNORECASE)
        for idx, prompt in enumerate(prompts):
            for block_idx, raw_block in enumerate(pattern.findall(prompt)):
                total_blocks += 1
                try:
                    json.loads(raw_block.strip(), parse_constant=_reject_nonfinite_json_constant)
                except Exception as exc:
                    raise AssertionError(
                        f"Invalid embedded JSON example at prompt[{idx}] block[{block_idx}]: {exc}"
                    ) from exc
    else:
        open_line_re = re.compile(r"^[ \t]*```[jJ][sS][oO][nN][ \t]*$")
        close_line_re = re.compile(r"^[ \t]*```[ \t]*$")
        inline_re = re.compile(r"^[ \t]*```[jJ][sS][oO][nN][ \t]+(.+)[ \t]*```[ \t]*$")
        other_open_re = re.compile(r"^[ \t]*```[a-zA-Z0-9_-]+[ \t]*$")
        for idx, prompt in enumerate(prompts):
            block_idx = 0
            in_block = False
            open_lineno = 0
            buf: list[str] = []
            for lineno, line in enumerate(prompt.splitlines(), start=1):
                if not in_block:
                    inline_match = inline_re.match(line)
                    if inline_match is not None:
                        raw_block = inline_match.group(1).strip()
                        total_blocks += 1
                        try:
                            json.loads(raw_block, parse_constant=_reject_nonfinite_json_constant)
                        except Exception as exc:
                            raise AssertionError(
                                f"Invalid embedded JSON example at prompt[{idx}] block[{block_idx}]: {exc}"
                            ) from exc
                        block_idx += 1
                    elif open_line_re.match(line):
                        in_block = True
                        open_lineno = lineno
                        buf = []
                else:
                    if close_line_re.match(line):
                        raw_block = "\n".join(buf).strip()
                        total_blocks += 1
                        try:
                            json.loads(raw_block, parse_constant=_reject_nonfinite_json_constant)
                        except Exception as exc:
                            raise AssertionError(
                                f"Invalid embedded JSON example at prompt[{idx}] block[{block_idx}]: {exc}"
                            ) from exc
                        block_idx += 1
                        in_block = False
                        buf = []
                    elif other_open_re.match(line):
                        raise AssertionError(
                            f"Unclosed ```json fence at prompt[{idx}] block[{block_idx}] (line {open_lineno})"
                        )
                    else:
                        buf.append(line)
            if in_block:
                raise AssertionError(
                    f"Unclosed ```json fence at prompt[{idx}] block[{block_idx}] (line {open_lineno})"
                )

    if require_at_least_one:
        assert total_blocks > 0, "Expected at least one embedded JSON example across prompts, found 0"
    return total_blocks


def _extract_forbidden_tokens(obj: Any) -> list[str]:
    if obj is None:
        return []
    if isinstance(obj, dict):
        out: list[str] = []
        for v in obj.values():
            out.extend(_extract_forbidden_tokens(v))
        return out
    if isinstance(obj, (list, tuple, set, frozenset)):
        out = []
        for item in obj:
            out.extend(_extract_forbidden_tokens(item))
        return out
    s = str(obj)
    return [s] if s.strip() else []


def check_prompt_no_gold_leak(
    prompt_records: Sequence[dict[str, Any]],
    *,
    text_key: str = "prompt",
    forbidden_key: str = "forbidden_substrings",
    min_token_len: int = 1,
    allow_empty: bool = False,
    require_forbidden_key: bool = True,
) -> None:
    """Assert no protected gold answer or optimal-value string appears in rendered prompts.

    ``forbidden_key`` values may be ``None``, scalar ``int``/``float``/``str``,
    nested ``dict`` (values inspected recursively; keys ignored), or a sequence/set.
    Matches are whitespace-normalized and case-folded (plus comma-stripped numeric
    comparison, e.g. ``1000.0`` vs ``"1,000.0"``). Tokens shorter than
    ``min_token_len`` (default ``1``) are skipped; pass ``min_token_len=2`` when
    prompts list single-letter MCQ choices and ``forbidden_key`` contains single letters.
    """
    assert allow_empty or prompt_records, "prompt_records must not be empty unless allow_empty=True"
    leaks: list[tuple[int, str]] = []
    numeric_re = re.compile(r"[-+]?\d+(?:,\d+)*(?:\.\d+)?")
    for idx, rec in enumerate(prompt_records):
        if require_forbidden_key:
            assert forbidden_key in rec, f"prompt_records[{idx}] missing required {forbidden_key!r} key"
        rendered = str(rec[text_key])
        norm_rendered = re.sub(r"\s+", " ", rendered).strip().casefold()
        norm_rendered_nocomma = re.sub(r"(?<=\d),(?=\d)", "", norm_rendered)
        tokens = _extract_forbidden_tokens(rec.get(forbidden_key))
        for raw_tok in tokens:
            norm_tok = re.sub(r"\s+", " ", raw_tok).strip().casefold()
            if len(norm_tok) < min_token_len:
                continue
            leaked = norm_tok in norm_rendered
            if not leaked and numeric_re.fullmatch(norm_tok):
                tok_nocomma = norm_tok.replace(",", "")
                if len(tok_nocomma) >= min_token_len and tok_nocomma in norm_rendered_nocomma:
                    leaked = True
            if leaked:
                leaks.append((idx, raw_tok))
    assert not leaks, f"Rendered prompts leaked protected gold substrings: {leaks}"


def _values_equal(a: Any, b: Any, ignore_keys: set[str]) -> bool:
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    if isinstance(a, float) and isinstance(b, float):
        if math.isnan(a) and math.isnan(b):
            return True
        return a == b
    if isinstance(a, dict) and isinstance(b, dict):
        keys_a = {k for k in a if k not in ignore_keys}
        keys_b = {k for k in b if k not in ignore_keys}
        if keys_a != keys_b:
            return False
        return all(_values_equal(a[k], b[k], ignore_keys) for k in keys_a)
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return False
        return all(_values_equal(x, y, ignore_keys) for x, y in zip(a, b))
    if isinstance(a, tuple) and isinstance(b, tuple):
        if len(a) != len(b):
            return False
        return all(_values_equal(x, y, ignore_keys) for x, y in zip(a, b))
    return a == b


def check_resume_idempotency(
    run_full_fn: Callable[[], Sequence[dict[str, Any]]],
    run_partial_then_resume_fn: Callable[[], Sequence[dict[str, Any]]],
    *,
    key_fn: Callable[[dict[str, Any]], Any],
    ignore_keys: Sequence[str] = (),
    allow_empty: bool = False,
) -> None:
    """Assert interrupted + ``--resume`` execution matches an uninterrupted full run."""
    if isinstance(ignore_keys, str):
        raise TypeError("ignore_keys must be a sequence of key strings, not a bare str")
    full_rows = list(run_full_fn())
    resumed_rows = list(run_partial_then_resume_fn())
    assert allow_empty or full_rows, "full_rows must not be empty unless allow_empty=True"
    ignore_set = set(ignore_keys)

    def _index(rows: list[dict[str, Any]], label: str) -> dict[Any, dict[str, Any]]:
        seen: dict[Any, dict[str, Any]] = {}
        for row in rows:
            key = key_fn(row)
            assert key not in seen, f"Duplicate record key in {label} run: {key!r}"
            seen[key] = row
        return seen

    full_map = _index(full_rows, "full")
    resumed_map = _index(resumed_rows, "resumed")
    assert set(full_map.keys()) == set(resumed_map.keys()), (
        f"Key-set mismatch between full ({len(full_map)}) and resumed ({len(resumed_map)}) runs"
    )
    diffs = [k for k in full_map if not _values_equal(full_map[k], resumed_map[k], ignore_set)]
    assert not diffs, f"Resumed run payload differs from full run on keys: {diffs[:10]}"
