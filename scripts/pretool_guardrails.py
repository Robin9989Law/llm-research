#!/usr/bin/env python3
"""PreToolUse guardrails for llm-research.

Enforces three lightweight, fail-open, zero-false-positive checks on stdin JSON:
1. ``schedule``: block subagent/peer polling timers while allowing GPU keepalive and user-requested schedules.
2. ``run_command``: block ``ConversationService/DeleteConversation`` RPC/HTTP calls while allowing read-only searches and tests.
3. ``write_file`` / ``edit_file`` / ``mcp_agy-fast_fast_apply_edits``: prompt confirmation (``ask``) before modifying/creating ``reviews/*.md`` (excluding ``*_response.md``), while allowing a blind-reviewer context to write a brand new review file.
"""

from __future__ import annotations

import json
import os
import posixpath
import re
import sys
from typing import Any

ALLOW_RESULT: dict[str, str] = {"decision": "allow"}

# Guardrail 1: schedule polling detection vs keepalive/user allowlist
_USER_SCHEDULE_RE = re.compile(
    r"(?:^|\s)/schedule\b|闹钟|定时提醒|设置定时",
    re.IGNORECASE,
)
_GPU_KEEPALIVE_RE = re.compile(
    r"\*/25|keepalive|保活|PRE_EVICTION_DRAIN|防掉线|防回收|eviction|uptime|nvidia-smi|抢卡",
    re.IGNORECASE,
)
_HIGH_FREQ_CRON_RE = re.compile(r"^\s*(?:\*|(?:\*|0)/[1-5])(?:\s|$)")
_POLLING_PROMPT_RE = re.compile(
    r"subagent|\bpeer\b|子智能体|盲审|评审会话|实验会话|轮询|\bpoll(?:ing)?\b|进度|回传|是否完成|run_state",
    re.IGNORECASE,
)

# Guardrail 2: DeleteConversation RPC/HTTP invocation detection
_DELETE_CONV_RE = re.compile(r"DeleteConversation")
_DELETE_CONV_ENDPOINT_RE = re.compile(
    r"(?:ConversationService|LanguageServerService)?/DeleteConversation",
)
_HTTP_CONTEXT_RE = re.compile(
    r"\b(?:curl|wget|urllib|requests|httpx|aiohttp|grpcurl|http|POST)\b|http\.client|https?://|fetch\(",
    re.IGNORECASE,
)
_SHELL_SEP_RE = re.compile(r"\s*(?:&&|\|\||[|;\n])\s*")
_SAFE_READONLY_CMDS = frozenset(
    {
        "cd",
        "env",
        "grep",
        "egrep",
        "fgrep",
        "rg",
        "ag",
        "ack",
        "pytest",
        "py.test",
        "cat",
        "head",
        "tail",
        "wc",
        "ls",
        "echo",
        "printf",
    }
)
_SAFE_GIT_SUBCMDS = frozenset({"diff", "show", "log", "grep", "status", "commit"})

# Guardrail 3: reviews/*.md protection
_REVIEWS_MD_RE = re.compile(r"(?:^|/)reviews/[^/]+\.md$")
_BLIND_REVIEWER_RE = re.compile(
    r"Blind\s+Reviewer|评审会话|独立盲审",
    re.IGNORECASE,
)
_WRITE_TOOLS = frozenset(
    {"write_file", "edit_file", "mcp_agy-fast_fast_apply_edits"}
)


def _deny(reason: str) -> dict[str, str]:
    return {"decision": "deny", "reason": reason}


def _ask(reason: str) -> dict[str, str]:
    return {"decision": "ask", "reason": reason}


def _as_str(value: Any) -> str:
    return value if isinstance(value, str) else ""


def _parse_args(raw_args: Any) -> dict[str, Any]:
    if isinstance(raw_args, dict):
        return raw_args
    if isinstance(raw_args, str):
        try:
            parsed = json.loads(raw_args)
            if isinstance(parsed, dict):
                return parsed
        except (json.JSONDecodeError, ValueError):
            pass
    return {}


def _check_schedule(args: dict[str, Any], last_user_input: str) -> dict[str, str]:
    if args.get("IsDaemon") is True:
        return ALLOW_RESULT

    if last_user_input and _USER_SCHEDULE_RE.search(last_user_input):
        return ALLOW_RESULT

    prompt = _as_str(args.get("Prompt"))
    cron_expr = _as_str(args.get("CronExpression"))
    if _GPU_KEEPALIVE_RE.search(prompt) or "*/25" in cron_expr:
        return ALLOW_RESULT

    duration = args.get("DurationSeconds")
    has_duration = False
    if isinstance(duration, (int, float)) and not isinstance(duration, bool):
        has_duration = duration >= 0
    elif isinstance(duration, str):
        try:
            has_duration = float(duration.strip()) >= 0
        except ValueError:
            has_duration = False

    is_high_freq_cron = bool(cron_expr and _HIGH_FREQ_CRON_RE.search(cron_expr))
    if (has_duration or is_high_freq_cron) and _POLLING_PROMPT_RE.search(prompt):
        return _deny(
            "等待子智能体或同行会话回传时系统会自动唤醒，严禁使用 schedule 设轮询闹钟。"
            "请直接结束本轮等待自动通知（仅用户显式要求 /schedule 定时或远端 GPU */25 保活巡检允许定时）。"
        )
    return ALLOW_RESULT


def _strip_shell_quotes(cmd: str) -> str:
    """Replace single/double-quoted spans with spaces to inspect outer commands safely."""
    out: list[str] = []
    quote: str | None = None
    escaped = False
    for ch in cmd:
        if escaped:
            if quote is None:
                out.append(" ")
            escaped = False
            continue
        if ch == "\\" and quote != "'":
            escaped = True
            if quote is None:
                out.append(" ")
            continue
        if quote is not None:
            if ch == quote:
                quote = None
                out.append(" ")
            continue
        if ch in ("'", '"'):
            quote = ch
            out.append(" ")
        else:
            out.append(ch)
    return "".join(out)


def _is_safe_readonly_or_meta_command(cmd: str) -> bool:
    """Return True only if every outer command segment is a safe read-only/test/git-meta command."""
    stripped = _strip_shell_quotes(cmd)
    if "$(" in stripped or "`" in stripped:
        return False

    segments = [seg.strip() for seg in _SHELL_SEP_RE.split(stripped) if seg.strip()]
    if not segments:
        return True

    for seg in segments:
        tokens = seg.split()
        idx = 0
        while idx < len(tokens) and "=" in tokens[idx] and not tokens[idx].startswith("-"):
            idx += 1
        while idx < len(tokens) and tokens[idx] == "env":
            idx += 1
            while idx < len(tokens) and (
                tokens[idx].startswith("-")
                or ("=" in tokens[idx] and not tokens[idx].startswith("-"))
            ):
                if tokens[idx] == "-u" and idx + 1 < len(tokens):
                    idx += 2
                else:
                    idx += 1
        if idx >= len(tokens):
            continue

        exe = posixpath.basename(tokens[idx])
        rest = tokens[idx + 1 :]
        if exe in _SAFE_READONLY_CMDS:
            continue
        if exe == "git":
            sub = next((tok for tok in rest if not tok.startswith("-")), "")
            if sub in _SAFE_GIT_SUBCMDS:
                continue
            return False
        if exe in ("python", "python3"):
            # Allow `python -m pytest ...`, reject arbitrary inline `-c` / script execution
            if len(rest) >= 2 and rest[0] == "-m" and rest[1] in ("pytest", "py.test"):
                continue
            return False
        return False
    return True


def _check_run_command(args: dict[str, Any]) -> dict[str, str]:
    cmd = _as_str(args.get("CommandLine"))
    if not cmd or not _DELETE_CONV_RE.search(cmd):
        return ALLOW_RESULT

    if _is_safe_readonly_or_meta_command(cmd):
        return ALLOW_RESULT

    if _DELETE_CONV_ENDPOINT_RE.search(cmd) or _HTTP_CONTEXT_RE.search(cmd):
        return _deny(
            "禁止使用 DeleteConversation 删除对话历史，请改用 UpdateConversation 设置 archived: true 归档。"
        )
    return ALLOW_RESULT


def _normalize_target_path(raw_path: str, base_cwd: str) -> tuple[str, str]:
    """Return (normalized_posix_for_match, resolved_fs_path)."""
    cleaned = raw_path.strip().replace("\\", "/")
    if not cleaned:
        return "", ""
    if base_cwd and not posixpath.isabs(cleaned):
        joined = posixpath.join(base_cwd.replace("\\", "/"), cleaned)
    else:
        joined = cleaned
    norm_for_match = posixpath.normpath(joined)
    fs_path = os.path.normpath(joined)
    return norm_for_match, fs_path


def _is_blind_reviewer_context(payload: dict[str, Any]) -> bool:
    last_user_input = _as_str(payload.get("lastUserInput"))
    if last_user_input and _BLIND_REVIEWER_RE.search(last_user_input):
        return True

    transcript_path = _as_str(payload.get("transcriptPath"))
    if transcript_path and os.path.isfile(transcript_path):
        try:
            with open(transcript_path, "r", encoding="utf-8", errors="replace") as fh:
                head_lines: list[str] = []
                for _ in range(20):
                    line = fh.readline(4096)
                    if not line:
                        break
                    head_lines.append(line)
            if _BLIND_REVIEWER_RE.search("".join(head_lines)):
                return True
        except OSError:
            pass
    return False


def _collect_write_targets(
    tool_name: str, args: dict[str, Any], hook_cwd: str
) -> list[tuple[str, str, bool]]:
    """Return list of (norm_path, fs_path, is_modifying_existing_intent)."""
    targets: list[tuple[str, str, bool]] = []
    if tool_name in ("write_file", "edit_file"):
        raw_path = _as_str(args.get("Path")) or _as_str(args.get("path"))
        if not raw_path:
            return targets
        norm_path, fs_path = _normalize_target_path(raw_path, hook_cwd)
        if tool_name == "edit_file":
            modifying = True
        else:
            modifying = bool(args.get("Overwrite") is True or args.get("Append") is True)
            if not modifying and fs_path and os.path.exists(fs_path):
                modifying = True
        targets.append((norm_path, fs_path, modifying))
        return targets

    if tool_name == "mcp_agy-fast_fast_apply_edits":
        raw_edits = args.get("edits")
        if isinstance(raw_edits, str):
            try:
                raw_edits = json.loads(raw_edits)
            except (json.JSONDecodeError, ValueError):
                raw_edits = None
        if not isinstance(raw_edits, list):
            return targets
        base_cwd = _as_str(args.get("cwd")) or hook_cwd
        for item in raw_edits:
            if not isinstance(item, dict):
                continue
            raw_path = _as_str(item.get("path")) or _as_str(item.get("Path"))
            if not raw_path:
                continue
            norm_path, fs_path = _normalize_target_path(raw_path, base_cwd)
            has_create = isinstance(item.get("create"), str)
            modifying = not has_create or item.get("overwrite") is True
            if not modifying and fs_path and os.path.exists(fs_path):
                modifying = True
            targets.append((norm_path, fs_path, modifying))
    return targets


def _check_reviews_write(
    tool_name: str, args: dict[str, Any], payload: dict[str, Any]
) -> dict[str, str]:
    hook_cwd = _as_str(payload.get("cwd"))
    targets = _collect_write_targets(tool_name, args, hook_cwd)
    if not targets:
        return ALLOW_RESULT

    blind_ctx: bool | None = None
    for norm_path, fs_path, modifying in targets:
        if not norm_path or not _REVIEWS_MD_RE.search(norm_path):
            continue
        filename = posixpath.basename(norm_path)
        if filename.endswith("_response.md"):
            continue

        # Modifying existing reviews/*.md always asks for confirmation
        if modifying or (fs_path and os.path.exists(fs_path)):
            return _ask(
                "主控与编码子智能体严禁直接修改或覆盖 reviews/*.md，整改回复请写为 *_response.md；"
                "仅独立盲审会话写新评审报告时放行。"
            )

        # New reviews/*.md file: allow only when clearly in blind reviewer context
        if blind_ctx is None:
            blind_ctx = _is_blind_reviewer_context(payload)
        if not blind_ctx:
            return _ask(
                "检测到向 reviews/*.md 写入新文件：主控与编码子智能体严禁直接代写或覆盖 reviews/*.md，"
                "整改回复请写为 *_response.md；若确属独立盲审会话写入新评审报告，请确认放行。"
            )

    return ALLOW_RESULT


def evaluate_hook(payload: Any) -> dict[str, str]:
    """Evaluate a PreToolUse JSON payload and return decision dict (fail-open on invalid input)."""
    if not isinstance(payload, dict):
        return ALLOW_RESULT

    tool_call = payload.get("toolCall")
    if not isinstance(tool_call, dict):
        return ALLOW_RESULT

    tool_name = _as_str(tool_call.get("name"))
    if not tool_name:
        return ALLOW_RESULT

    args = _parse_args(tool_call.get("args"))
    last_user_input = _as_str(payload.get("lastUserInput"))

    if tool_name == "schedule":
        return _check_schedule(args, last_user_input)
    if tool_name == "run_command":
        return _check_run_command(args)
    if tool_name in _WRITE_TOOLS:
        return _check_reviews_write(tool_name, args, payload)
    return ALLOW_RESULT


def main() -> int:
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
        result = evaluate_hook(payload)
    except Exception:
        result = ALLOW_RESULT
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
