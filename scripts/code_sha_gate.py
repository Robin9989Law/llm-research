#!/usr/bin/env python3
"""Commit-SHA review gate and static AST false-negative scanner.

Pure Python standard library CLI + importable module:
1. ``verify``: ensure git workspace is clean (unless ``--allow-dirty``), locate
   the latest ``reviews/*.md`` (excluding ``*_response.md``), block ``STOP & FIX``
   or ``HOLD`` verdicts, and require the signed commit SHA to match
   ``git rev-parse HEAD``.
2. ``ast-scan``: statically scan Python experiment scripts for silent
   checkpoint/load exception swallowing, unchecked ``ckpt`` defaults/arguments,
   and silent truncation skips lacking truncation-rate threshold enforcement.
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

_HEADER_VERDICT_RE = re.compile(
    r"(?:^|\n)\s*(?:[-*#>`]+\s*)?\[GATE\s+AUDIT\s+VERDICT\]\s*[:：]?\s*(.+)",
    re.IGNORECASE,
)
_VERDICT_LINE_RE = re.compile(
    r"(?:^|\n)\s*(?:[-*#>]+\s*)?(?:\*\*)?(?:Final\s+|最终\s*)?(?:Verdict|Gate|Decision|结论|裁决|门禁)(?:\*\*)?\s*[:：](?:\*\*)?\s*(.+)",
    re.IGNORECASE,
)
_BLOCKING_VERDICT_RE = re.compile(
    r"\b(?:STOP\s*&\s*FIX|HOLD|BLOCKED|REVISE_PLAN)\b",
    re.IGNORECASE,
)
_GO_VERDICT_RE = re.compile(
    r"\b(?:GO_PLAN|GO_SMOKE|GO_FULL|GO_CLOSEOUT|CONDITIONAL(?:\s*\([^)\n]+\))?|GO)\b"
)
_PROMINENT_VERDICT_RE = re.compile(
    r"(?:\*\*|^#+\s+[^\n]*?\b)(STOP\s*&\s*FIX|HOLD|BLOCKED|REVISE_PLAN|GO_FULL|GO_SMOKE|GO_PLAN|GO_CLOSEOUT|CONDITIONAL(?:\s*\([^)\n]+\))?|GO)\b",
    re.IGNORECASE | re.MULTILINE,
)

_BASE_SHA_LABEL_RE = re.compile(
    r"^\s*(?:[-*#>]+\s*)?(?:\*\*|__)?(?:\b(?:Base|Prior|Original(?:\s+Base)?|Previous|Parent|Baseline|Old)\b|基线|原|旧)[^\n:：]{0,45}[:：]",
    re.IGNORECASE,
)
_TARGET_SHA_LABEL_RE = re.compile(
    r"^\s*(?:[-*#>]+\s*)?(?:\*\*|__)?(?:"
    r"(?:Target|Approved|Pinned|Reviewed|Signed)\s+(?:Commit\s+)?SHA(?:\s*/\s*Doc)?"
    r"|签发\s*(?:Commit\s*)?SHA"
    r"|目标\s*(?:Commit\s*)?SHA"
    r"|审定\s*(?:Commit\s*)?SHA"
    r")(?:\s*\([^)\n]{1,30}\))?(?:\*\*|__)?\s*[:：](?:\*\*|__)?\s*(.*)$",
    re.IGNORECASE,
)
_GENERIC_SHA_LABEL_RE = re.compile(
    r"^\s*(?:[-*#>]+\s*)?(?:\*\*|__)?(?:Commit\s+SHA|Commit|SHA)(?:\s*\([^)\n]{1,30}\))?(?:\*\*|__)?\s*[:：](?:\*\*|__)?\s*(.*)$",
    re.IGNORECASE,
)
_SHA_VALUE_RE = re.compile(r"^[`*_]{0,4}\b([0-9a-fA-F]{7,40})\b[`*_]{0,4}")
_FULL_SHA_RE = re.compile(r"\b([0-9a-fA-F]{40})\b")
_BACKTICK_SHA_RE = re.compile(r"`([0-9a-fA-F]{7,12})`")

_LOAD_CONTEXT_RE = re.compile(
    r"ckpt|checkpoint|model_weight|weights?\b|state_dict|load_state_dict|from_pretrained|"
    r"torch\.load|load_ckpt|load_checkpoint|load_model|load_weights|load_adapter|"
    r"safetensors|adapter|lora|peft|mapper",
    re.IGNORECASE,
)
_CKPT_NAME_RE = re.compile(r"ckpt|checkpoint|weight_path|weights_path|mapper_ckpt", re.IGNORECASE)
_EXISTENCE_CHECK_NAMES = frozenset({"exists", "is_file", "isfile", "FileNotFoundError"})
_TRUNC_NAME_RE = re.compile(r"truncat|finish_reason", re.IGNORECASE)
_RATE_GUARD_RE = re.compile(
    r"truncation_rate|trunc_rate|max_trunc|strict_no_truncation|trunc_limit",
    re.IGNORECASE,
)
_SKIP_DIRS = frozenset({".git", "__pycache__", ".venv", "venv", "node_modules", ".pytest_cache"})


def _run_git(repo: Path, args: list[str]) -> tuple[int, str, str]:
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        timeout=5,
        check=False,
    )
    return proc.returncode, proc.stdout.strip(), proc.stderr.strip()


def find_latest_review_file(reviews_dir: Path) -> Path | None:
    """Return latest reviews/*.md excluding *_response.md, or None."""
    if not reviews_dir.is_dir():
        return None
    candidates = [
        p
        for p in reviews_dir.glob("*.md")
        if p.is_file() and not p.name.lower().endswith("_response.md")
    ]
    if not candidates:
        return None
    candidates.sort(key=lambda p: (p.stat().st_mtime, p.name), reverse=True)
    return candidates[0]


def extract_verdict(text: str) -> tuple[str | None, bool]:
    """Extract (verdict_label, is_blocking) from review markdown text."""
    def _norm_blocking(raw: str) -> str:
        return re.sub(r"\s+", " ", raw.strip().upper())

    header_go: str | None = None
    for match in _HEADER_VERDICT_RE.finditer(text):
        line = match.group(1).strip()
        blk = _BLOCKING_VERDICT_RE.search(line)
        if blk is not None:
            return _norm_blocking(blk.group(0)), True
        if header_go is None:
            go_m = _GO_VERDICT_RE.search(line)
            if go_m is not None:
                header_go = go_m.group(0)
    if header_go is not None:
        for match in _VERDICT_LINE_RE.finditer(text):
            blk = _BLOCKING_VERDICT_RE.search(match.group(1).strip())
            if blk is not None:
                return _norm_blocking(blk.group(0)), True
        return header_go, False

    first_go: str | None = None
    for match in _VERDICT_LINE_RE.finditer(text):
        line = match.group(1).strip()
        blk = _BLOCKING_VERDICT_RE.search(line)
        if blk is not None:
            return _norm_blocking(blk.group(0)), True
        if first_go is None:
            go_m = _GO_VERDICT_RE.search(line)
            if go_m is not None:
                first_go = go_m.group(0)
    if first_go is not None:
        return first_go, False

    prominent_go: str | None = None
    for match in _PROMINENT_VERDICT_RE.finditer(text):
        token = match.group(1).strip()
        if _BLOCKING_VERDICT_RE.fullmatch(token):
            return _norm_blocking(token), True
        if prominent_go is None and _GO_VERDICT_RE.fullmatch(token):
            prominent_go = token
    if prominent_go is not None:
        return prominent_go, False

    return None, False


def extract_signed_sha(text: str) -> str | None:
    """Extract the signed commit SHA (lowercased) from review markdown text."""
    non_base_lines: list[str] = []
    saw_target_label = False
    target_sha: str | None = None
    saw_generic_label = False
    generic_sha: str | None = None

    for line in text.splitlines():
        if _BASE_SHA_LABEL_RE.match(line):
            continue
        non_base_lines.append(line)

        m_target = _TARGET_SHA_LABEL_RE.match(line)
        if m_target is not None:
            saw_target_label = True
            if target_sha is None:
                m_val = _SHA_VALUE_RE.match(m_target.group(1).strip())
                if m_val is not None:
                    target_sha = m_val.group(1).lower()
            continue

        m_gen = _GENERIC_SHA_LABEL_RE.match(line)
        if m_gen is not None:
            saw_generic_label = True
            if generic_sha is None:
                m_val = _SHA_VALUE_RE.match(m_gen.group(1).strip())
                if m_val is not None:
                    generic_sha = m_val.group(1).lower()

    if saw_target_label:
        return target_sha
    if saw_generic_label:
        return generic_sha

    non_base_text = "\n".join(non_base_lines)
    m_full = _FULL_SHA_RE.search(non_base_text)
    if m_full:
        return m_full.group(1).lower()
    m_bt = _BACKTICK_SHA_RE.search(non_base_text)
    if m_bt:
        return m_bt.group(1).lower()
    return None


def verify_code_sha_gate(
    repo_path: Path | str,
    *,
    review_file: Path | str | None = None,
    reviews_dir: Path | str | None = None,
    allow_dirty: bool = False,
) -> dict[str, Any]:
    """Verify clean git tree, non-blocking review verdict, and HEAD SHA match."""
    repo = Path(repo_path)
    rc_head, head_sha, err_head = _run_git(repo, ["rev-parse", "HEAD"])
    if rc_head != 0 or not head_sha:
        return {
            "ok": False,
            "code": "NOT_A_GIT_REPO",
            "error": err_head or f"Failed to resolve git HEAD in {repo}",
        }
    head_sha = head_sha.lower()

    rc_st, status_out, err_st = _run_git(repo, ["status", "--porcelain"])
    if rc_st != 0:
        return {
            "ok": False,
            "code": "GIT_STATUS_FAILED",
            "error": err_st or "git status failed",
        }
    dirty_files = [line for line in status_out.splitlines() if line.strip()]
    if dirty_files and not allow_dirty:
        return {
            "ok": False,
            "code": "DIRTY_WORKSPACE",
            "head_sha": head_sha,
            "dirty_files": dirty_files,
            "error": "Working tree has uncommitted/untracked files; commit cleanly or pass --allow-dirty.",
        }

    target_review: Path | None
    if review_file is not None:
        target_review = Path(review_file)
        if not target_review.is_file():
            return {
                "ok": False,
                "code": "NO_REVIEW_FILE",
                "head_sha": head_sha,
                "error": f"Review file not found: {target_review}",
            }
    else:
        rdir = Path(reviews_dir) if reviews_dir is not None else (repo / "reviews")
        target_review = find_latest_review_file(rdir)
        if target_review is None:
            return {
                "ok": False,
                "code": "NO_REVIEW_FILE",
                "head_sha": head_sha,
                "error": f"No review markdown found in {rdir} (excluding *_response.md).",
            }

    text = target_review.read_text(encoding="utf-8", errors="replace")
    verdict, is_blocking = extract_verdict(text)
    if is_blocking:
        return {
            "ok": False,
            "code": "REVIEW_BLOCKED",
            "head_sha": head_sha,
            "review_file": str(target_review),
            "verdict": verdict,
            "error": f"Latest review issued blocking verdict {verdict}; GPU launch forbidden.",
        }
    if not verdict:
        return {
            "ok": False,
            "code": "MISSING_GO_VERDICT",
            "head_sha": head_sha,
            "review_file": str(target_review),
            "error": f"No GO_* / CONDITIONAL verdict found in {target_review.name}.",
        }

    signed_sha = extract_signed_sha(text)
    if not signed_sha:
        return {
            "ok": False,
            "code": "MISSING_REVIEW_SHA",
            "head_sha": head_sha,
            "review_file": str(target_review),
            "verdict": verdict,
            "error": f"No signed commit SHA found in {target_review.name}.",
        }

    if not head_sha.startswith(signed_sha):
        return {
            "ok": False,
            "code": "CODE_SHA_MISMATCH",
            "head_sha": head_sha,
            "review_sha": signed_sha,
            "review_file": str(target_review),
            "verdict": verdict,
            "error": f"HEAD {head_sha[:12]} does not match review-signed SHA {signed_sha}.",
        }

    return {
        "ok": True,
        "code": "OK",
        "head_sha": head_sha,
        "review_sha": signed_sha,
        "review_file": str(target_review),
        "verdict": verdict,
        "dirty_files": dirty_files,
    }


def _is_silent_handler_body(body: list[ast.stmt]) -> bool:
    for stmt in body:
        if isinstance(stmt, (ast.Pass, ast.Continue)):
            continue
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant):
            continue
        if isinstance(stmt, ast.Return) and (
            stmt.value is None
            or (isinstance(stmt.value, ast.Constant) and stmt.value.value in (None, False))
        ):
            continue
        return False
    return True


def _node_has_existence_check(node: ast.AST) -> bool:
    for child in ast.walk(node):
        if isinstance(child, ast.Name) and child.id in _EXISTENCE_CHECK_NAMES:
            return True
        if isinstance(child, ast.Attribute) and child.attr in _EXISTENCE_CHECK_NAMES:
            return True
    return False


def _node_has_rate_guard(node: ast.AST) -> bool:
    src = ast.unparse(node) if hasattr(ast, "unparse") else ""
    if _RATE_GUARD_RE.search(src):
        return True
    for child in ast.walk(node):
        if isinstance(child, ast.Raise):
            for inner in ast.walk(child):
                if isinstance(inner, ast.Constant) and isinstance(inner.value, str):
                    if _TRUNC_NAME_RE.search(inner.value):
                        return True
                if isinstance(inner, ast.Name) and _TRUNC_NAME_RE.search(inner.id):
                    return True
    return False


def _scan_python_file(py_path: Path) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    try:
        source = py_path.read_text(encoding="utf-8", errors="replace")
        tree = ast.parse(source, filename=str(py_path))
    except (OSError, SyntaxError) as exc:
        return [
            {
                "rule": "SYNTAX_OR_READ_ERROR",
                "severity": "error",
                "file": str(py_path),
                "line": getattr(exc, "lineno", 1) or 1,
                "symbol": "<module>",
                "message": str(exc),
            }
        ]

    module_has_exist_check = _node_has_existence_check(tree)
    module_has_rate_guard = _node_has_rate_guard(tree)

    def _walk_scope_nodes(root: ast.AST) -> list[ast.AST]:
        nodes: list[ast.AST] = []
        stack = list(ast.iter_child_nodes(root))
        while stack:
            cur = stack.pop()
            if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            nodes.append(cur)
            stack.extend(ast.iter_child_nodes(cur))
        return nodes

    def _visit_fn_or_module(node: ast.AST, symbol: str, fn_has_rate_guard: bool) -> None:
        for child in _walk_scope_nodes(node):
            # 1. Silent except on ckpt/weight/load operations
            if isinstance(child, ast.Try):
                try_src = ast.unparse(child) if hasattr(ast, "unparse") else ""
                if _LOAD_CONTEXT_RE.search(try_src):
                    for handler in child.handlers:
                        if _is_silent_handler_body(handler.body):
                            findings.append(
                                {
                                    "rule": "SILENT_EXCEPT_PASS",
                                    "severity": "P0",
                                    "file": str(py_path),
                                    "line": handler.lineno,
                                    "symbol": symbol,
                                    "message": "Silent except handler swallows ckpt/weight/load failure without raising or warning.",
                                }
                            )

            # 2. argparse add_argument for ckpt without existence check
            if isinstance(child, ast.Call):
                func = child.func
                if isinstance(func, ast.Attribute) and func.attr == "add_argument":
                    opt_names = [
                        arg.value
                        for arg in child.args
                        if isinstance(arg, ast.Constant) and isinstance(arg.value, str)
                    ]
                    if any(_CKPT_NAME_RE.search(opt) for opt in opt_names):
                        default_kw = next(
                            (kw for kw in child.keywords if kw.arg == "default"), None
                        )
                        has_nonempty_str_default = bool(
                            default_kw is not None
                            and isinstance(default_kw.value, ast.Constant)
                            and isinstance(default_kw.value.value, str)
                            and default_kw.value.value.strip()
                        )
                        if has_nonempty_str_default and not module_has_exist_check:
                            findings.append(
                                {
                                    "rule": "UNCHECKED_CKPT_ARG",
                                    "severity": "P1",
                                    "file": str(py_path),
                                    "line": child.lineno,
                                    "symbol": opt_names[0],
                                    "message": "argparse ckpt option sets a hardcoded non-empty default without any file existence check.",
                                }
                            )

            # 3. Truncation skip inside loop without truncation-rate threshold guard
            if isinstance(child, (ast.For, ast.AsyncFor, ast.While)):
                for inner in _walk_scope_nodes(child):
                    if isinstance(inner, ast.If):
                        test_src = ast.unparse(inner.test) if hasattr(ast, "unparse") else ""
                        if _TRUNC_NAME_RE.search(test_src):
                            skips = any(isinstance(s, ast.Continue) for s in inner.body)
                            if skips and not fn_has_rate_guard and not module_has_rate_guard:
                                findings.append(
                                    {
                                        "rule": "TRUNCATION_SKIP_NO_RATE_GATE",
                                        "severity": "P0",
                                        "file": str(py_path),
                                        "line": inner.lineno,
                                        "symbol": symbol,
                                        "message": "Loop silently skips truncated items via `continue` without checking truncation_rate threshold.",
                                    }
                                )

    # Scan top-level module statements (excluding FunctionDef/AsyncFunctionDef/ClassDef)
    _visit_fn_or_module(tree, "<module>", module_has_rate_guard)

    # Scan function definitions for unchecked ckpt defaults + function-scoped checks
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            fn_exist = _node_has_existence_check(node)
            fn_rate = _node_has_rate_guard(node)

            pos_args = list(node.args.posonlyargs) + list(node.args.args)
            defaults = list(node.args.defaults)
            offset = len(pos_args) - len(defaults)
            param_defaults: list[tuple[ast.arg, ast.expr | None]] = []
            for idx, arg in enumerate(pos_args):
                d_idx = idx - offset
                param_defaults.append((arg, defaults[d_idx] if d_idx >= 0 else None))
            for arg, d_val in zip(node.args.kwonlyargs, node.args.kw_defaults):
                param_defaults.append((arg, d_val))

            for arg, d_val in param_defaults:
                if _CKPT_NAME_RE.search(arg.arg) and isinstance(d_val, ast.Constant):
                    if isinstance(d_val.value, str) and d_val.value.strip() and not fn_exist:
                        findings.append(
                            {
                                "rule": "UNCHECKED_CKPT_DEFAULT",
                                "severity": "P1",
                                "file": str(py_path),
                                "line": node.lineno,
                                "symbol": f"{node.name}({arg.arg})",
                                "message": f"Parameter `{arg.arg}` has hardcoded default path without existence check.",
                            }
                        )

            _visit_fn_or_module(node, node.name, fn_rate)

    # Deduplicate findings across nested AST walks
    seen: set[tuple[str, str, int, str]] = set()
    unique: list[dict[str, Any]] = []
    for item in findings:
        key = (item["rule"], item["file"], int(item["line"]), item["symbol"])
        if key not in seen:
            seen.add(key)
            unique.append(item)
    return unique


def scan_ast_false_negatives(target_path: Path | str) -> dict[str, Any]:
    """Scan a Python file or directory tree for static engineering false-negative patterns."""
    target = Path(target_path)
    if not target.exists():
        return {
            "ok": False,
            "files_scanned": 0,
            "findings": [],
            "error": f"Path not found: {target}",
        }

    py_files: list[Path] = []
    if target.is_file():
        py_files = [target]
    else:
        for path in sorted(target.rglob("*.py")):
            if any(part in _SKIP_DIRS for part in path.parts):
                continue
            py_files.append(path)

    all_findings: list[dict[str, Any]] = []
    for py_file in py_files:
        all_findings.extend(_scan_python_file(py_file))

    by_rule: dict[str, int] = {}
    for item in all_findings:
        by_rule[item["rule"]] = by_rule.get(item["rule"], 0) + 1

    return {
        "ok": len(all_findings) == 0,
        "files_scanned": len(py_files),
        "finding_count": len(all_findings),
        "by_rule": by_rule,
        "findings": all_findings,
    }


def _build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help="Emit JSON output")

    parser = argparse.ArgumentParser(
        description="Verify clean HEAD commit SHA against review sign-off and scan Python AST traps."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_verify = sub.add_parser("verify", parents=[common], help="Verify repo HEAD vs review verdict/SHA")
    p_verify.add_argument("--repo", required=True, help="Git repository path")
    p_verify.add_argument("--review-file", default=None, help="Explicit review markdown path")
    p_verify.add_argument("--reviews-dir", default=None, help="Reviews directory (default <repo>/reviews)")
    p_verify.add_argument("--allow-dirty", action="store_true", help="Allow dirty git working tree")

    p_scan = sub.add_parser("ast-scan", parents=[common], help="Static AST scan for silent traps")
    p_scan.add_argument("--path", required=True, help="Python file or directory to scan")

    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.command == "verify":
        res = verify_code_sha_gate(
            args.repo,
            review_file=args.review_file,
            reviews_dir=args.reviews_dir,
            allow_dirty=args.allow_dirty,
        )
        print(json.dumps(res, ensure_ascii=False))
        return 0 if res.get("ok") else 1

    if args.command == "ast-scan":
        res = scan_ast_false_negatives(args.path)
        print(json.dumps(res, ensure_ascii=False))
        return 0 if res.get("ok") else 1

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
