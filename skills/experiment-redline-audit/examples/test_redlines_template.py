"""Reusable pytest redline counterexample templates.

Copy and adapt into a project's `tests/test_adversarial_redlines.py`.
Remember the Red-First rule: verify a test fails RED on the buggy code
before accepting a green pass.
"""

from __future__ import annotations

import json
import random
import re
from typing import Any, Callable, Sequence


class GoldAccessTrap(dict):
    """Dictionary proxy that logs any read/inspection of protected gold keys.

    Immune to broad ``try ... except Exception`` swallowing because reads
    still record into ``self.reads`` even if an exception is raised or caught.
    """

    def __init__(self, data: dict[str, Any], protected_keys: Sequence[str] = ("answer", "gold")):
        super().__init__(data)
        self.protected = set(protected_keys)
        self.reads: list[str] = []

    def _hit(self, key: Any) -> None:
        if key in self.protected:
            self.reads.append(str(key))

    def __getitem__(self, key: str) -> Any:
        self._hit(key)
        return super().__getitem__(key)

    def get(self, key: str, default: Any = None) -> Any:
        self._hit(key)
        return super().get(key, default)

    def __contains__(self, key: object) -> bool:
        self._hit(key)
        return super().__contains__(key)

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

    def assert_zero_reads(self) -> None:
        assert not self.reads, f"Online pipeline accessed protected gold fields: {self.reads}"


# Counterexamples every thinking-model MCQ / answer parser must handle cleanly.
# Format: (raw_model_output, expected_parsed_letter_or_None)
THINK_PARSER_CASES: list[tuple[str, str | None]] = [
    ("答案:B", "B"),
    ("答案：B", "B"),  # Chinese full-width colon
    ("答案：**B**", "B"),  # Markdown bold
    ("Answer: **C**", "C"),  # English Markdown bold
    ("<think>Wait, could the answer is B? Let me re-check...", None),  # Unclosed truncation must fail
    ("<think>Maybe answer is B? No, wait.</think>\nAnswer: C", "C"),  # Closed think block stripped first
    ("The answer is A good approximation, so choose C.\nAnswer: C", "C"),
    ("The answer is A good approximation, so choose C.", None),  # Do not match prose "A good"
    ("<think>Outer <think>inner B</think> still thinking</think>\nAnswer: C", "C"),  # Nested closed think blocks
    ("<think>Outer <think>inner</think> unclosed outer\nAnswer: B", None),  # Nested unclosed truncation must fail
]


def check_parser_redlines(parse_fn: Callable[[str], tuple[str | None, str]]) -> None:
    """Run THINK_PARSER_CASES against a project's ``parse_fn(text) -> (pred, reason)``."""
    failures = []
    for text, expected in THINK_PARSER_CASES:
        got, reason = parse_fn(text)
        if got != expected:
            failures.append((text, expected, got, reason))
    assert not failures, f"Parser redline failures: {failures}"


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
    pos_verdict = evaluate_fn(make_extreme_positive_rows())
    assert pos_verdict.get("passed") is True, f"Gate missed extreme positive case: {pos_verdict}"

    rng = random.Random(seed)
    null_passes = 0
    for _ in range(n_null_trials):
        trial_rng = random.Random(rng.randrange(10**9))
        verdict = evaluate_fn(make_paired_null_rows(trial_rng))
        null_passes += int(bool(verdict.get("passed")))
    fpr = null_passes / n_null_trials
    assert fpr <= max_false_positive_rate, (
        f"Gate false-positive rate too high under paired null: {null_passes}/{n_null_trials} ({fpr:.1%})"
    )


def check_prompt_examples_valid_json(
    prompts: Sequence[str],
    *,
    fence_pattern: str = r"```json\s*(.*?)\s*```",
    require_at_least_one: bool = True,
) -> int:
    """Verify every embedded JSON example across rendered prompts parses cleanly."""
    pattern = re.compile(fence_pattern, re.DOTALL)
    total_blocks = 0
    for idx, prompt in enumerate(prompts):
        for block_idx, raw_block in enumerate(pattern.findall(prompt)):
            total_blocks += 1
            try:
                json.loads(raw_block.strip())
            except Exception as exc:
                raise AssertionError(
                    f"Invalid embedded JSON example at prompt[{idx}] block[{block_idx}]: {exc}"
                ) from exc
    if require_at_least_one:
        assert total_blocks > 0, "Expected at least one embedded JSON example across prompts, found 0"
    return total_blocks


def check_prompt_no_gold_leak(
    prompt_records: Sequence[dict[str, Any]],
    *,
    text_key: str = "prompt",
    forbidden_key: str = "forbidden_substrings",
) -> None:
    """Assert no protected gold answer or optimal-value string appears in rendered prompts."""
    leaks: list[tuple[int, str]] = []
    for idx, rec in enumerate(prompt_records):
        rendered = str(rec[text_key])
        forbidden = rec.get(forbidden_key, ())
        if isinstance(forbidden, str):
            forbidden = (forbidden,)
        for token in forbidden:
            s = str(token)
            if s and s in rendered:
                leaks.append((idx, s))
    assert not leaks, f"Rendered prompts leaked protected gold substrings: {leaks}"


def check_resume_idempotency(
    run_full_fn: Callable[[], Sequence[dict[str, Any]]],
    run_partial_then_resume_fn: Callable[[], Sequence[dict[str, Any]]],
    *,
    key_fn: Callable[[dict[str, Any]], Any],
) -> None:
    """Assert interrupted + ``--resume`` execution matches an uninterrupted full run."""
    full_rows = list(run_full_fn())
    resumed_rows = list(run_partial_then_resume_fn())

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
    diffs = [k for k in full_map if full_map[k] != resumed_map[k]]
    assert not diffs, f"Resumed run payload differs from full run on keys: {diffs[:10]}"
