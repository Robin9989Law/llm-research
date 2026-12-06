#!/usr/bin/env python3
"""PreToolUse and PreInvocation guardrails for llm-research.

Enforces lightweight, fail-open, zero-false-positive checks on stdin JSON:
1. ``PreToolUse / schedule``: block subagent/peer polling, coordinator/reviewer
   self-schedules, high-frequency ``DurationSeconds < 1200`` polling/keepalive,
   and ``< 20`` min crons (regardless of ``IsDaemon``), while allowing GPU
   ``>= 20`` min keepalive/``PRE_EVICTION_DRAIN`` crons and explicit user
   ``/schedule`` or pure non-agent user reminders.
2. ``PreToolUse / run_command``: block ``ConversationService/DeleteConversation``
   RPC/HTTP calls while allowing read-only searches and tests.
3. ``PreToolUse / write_file|edit_file|mcp_agy-fast_fast_apply_edits``: prompt
   confirmation (``ask``) before modifying/creating ``reviews/*.md``
   (excluding ``*_response.md``), while allowing a blind-reviewer context to
   write a brand new review file.
4. ``PreInvocation``: sub-millisecond, once-per-conversation alert when the
   transcript exceeds the bloat threshold (default 400 KB) or when the plugin
   was upgraded after the conversation started.
"""

from __future__ import annotations

import hashlib
import json
import os
import posixpath
import re
import shlex
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ALLOW_RESULT: dict[str, str] = {"decision": "allow"}
DEFAULT_ROTATE_BYTES = 400_000
MIN_GPU_KEEPALIVE_CRON_MINUTES = 20
MIN_DURATION_SECONDS_BYPASS_GUARD = 1200

# Guardrail 1: schedule polling & frequency detection vs keepalive/user allowlist
_USER_SCHEDULE_RE = re.compile(
    r"(?<![A-Za-z0-9_./-])/schedule(?![A-Za-z0-9_/-])|闹钟|定时提醒|设置定时",
    re.IGNORECASE,
)
_USER_SCHEDULE_NEGATION_RE = re.compile(
    r"(?:禁止|严禁|不要|勿|不可|不得|别|切勿|do\s+not|don't|never|forbid(?:den)?)"
    r"[^\n，,。.;；!！?？]{0,24}(?:/?schedule|闹钟|定时)",
    re.IGNORECASE,
)
_GPU_KEEPALIVE_PROMPT_RE = re.compile(
    r"\*/25|keepalive|保活|PRE_EVICTION_DRAIN|防掉线|防回收|eviction|uptime|vm_uptime|nvidia-smi|\bGPU\b|\bColab\b|远端",
    re.IGNORECASE,
)
_GPU_TOKEN_GRAB_OR_WAIT_RE = re.compile(
    r"抢卡|\bgrab\b|\btoken\b|刷新|refresh|REMOTE_GPU|倒计时|countdown|链式|探测|probe|quota|配额|guard|\bwait(?:ing)?\b|等待|重试|retry",
    re.IGNORECASE,
)
_POLLING_PROMPT_RE = re.compile(
    r"subagent|worker\s+agent|\bpeer\b|子智能体|盲审|评审会话|实验会话|轮询|\bpoll(?:ing)?\b|进度|回传|是否完成|run_state",
    re.IGNORECASE,
)
_USER_REMINDER_PROMPT_RE = re.compile(
    r"提醒(?:我|用户)|remind\s+(?:me|the\s+user)\b",
    re.IGNORECASE,
)
_NON_USER_REMINDER_TARGET_RE = re.compile(
    r"subagent|worker\s+agent|\bpeer\b|子智能体|盲审|评审会话|实验会话|轮询|\bpoll(?:ing)?\b|"
    r"run_state|回传|是否完成|\bGPU\b|\bColab\b|\btoken\b|抢卡|保活|eviction|uptime|"
    r"nvidia-smi|防掉线|防回收|REMOTE_GPU|倒计时|countdown",
    re.IGNORECASE,
)

# Guardrail 2: DeleteConversation RPC/HTTP & subagent transcript/task-log peek detection
_DELETE_CONV_RE = re.compile(r"DeleteConversation")
_DELETE_CONV_ENDPOINT_RE = re.compile(
    r"(?:ConversationService|LanguageServerService)/DeleteConversation",
)
_HTTP_CONTEXT_RE = re.compile(
    r"\b(?:curl|wget|urllib|requests|httpx|aiohttp|grpcurl|http|POST|ANTIGRAVITY_LS_ADDRESS)\b|http\.client|https?://|fetch\(",
    re.IGNORECASE,
)
_TRANSCRIPT_OR_TASK_LOG_RE = re.compile(
    r"\.system_generated[\\/](?:logs[\\/]transcript|tasks[\\/]task-)",
    re.IGNORECASE,
)
_TRANSCRIPT_USER_AUTH_RE = re.compile(
    r"(?:transcript|转录|对话记录|任务日志)"
    r"|(?:跟踪|取证|复盘|审计)[^\n，,。.;；!！?？]{0,24}(?:transcript|转录|对话记录|任务日志)",
    re.IGNORECASE,
)
_TRANSCRIPT_AUTH_NEGATION_RE = re.compile(
    r"(?:禁止|严禁|不要|勿|不可|不得|别|切勿|不用|无需|不必|do\s+not|don't|never|forbid(?:den)?)"
    r"[^\n，,。.;；!！?？]{0,24}(?:transcript|转录|对话记录|任务日志|日志|跟踪|取证|复盘|审计|偷看)",
    re.IGNORECASE,
)
_PYTEST_WRAPPER_RE = re.compile(r"^python(?:3(?:\.\d+)?)?$")
_PYTEST_INLINE_READ_RE = re.compile(
    r"(?:\b(?:cat|tail|head|less|more|sed|awk)\b|open\s*\()",
    re.IGNORECASE,
)
_SHELL_SEP_RE = re.compile(r"\s*(?:&&|\|\||(?<![<>])&(?!>)|[|;\n])\s*")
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

# Guardrail 3 & shared session role classification
_REVIEWS_MD_RE = re.compile(r"(?:^|/)reviews/.+\.md$", re.IGNORECASE)
_BLIND_REVIEWER_ROLE_RE = re.compile(
    r"(?:"
    r"You\s+are\s+(?:the\s+|a\s+)?(?:(?:fresh|new|zero-prior|independent|readonly|read-only|isolated)\s+){0,4}Blind\s+Reviewer"
    r"|[你我]是(?:(?!(?:主控|实验|等待|向))[^，,。.;；!！\n]){0,20}(?:独立盲审|评审会话)"
    r"|作为(?:(?!(?:主控|实验|等待|向))[^，,。.;；!！\n]){0,20}(?:独立盲审|评审会话)"
    r"|Role\s*[:：]\s*(?:(?:fresh|new|zero-prior|independent|readonly|read-only|isolated)\s+){0,4}Blind\s+Reviewer"
    r"|llm-research\s*\|\s*评审会话"
    r"|\|\s*评审会话\s*\(Blind\s+Reviewer\)"
    r"|[\"']?tags[\"']?\s*[:：]\s*\[[^\]]*[\"']research-reviewer[\"']"
    r")",
    re.IGNORECASE,
)
_COORDINATOR_ROLE_RE = re.compile(
    r"(?:"
    r"You\s+are\s+(?:the\s+)?Coordinator(?:\s+Hub)?\b"
    r"|[你我]是[^，,。.;；!！\n]{0,12}(?:主控会话|主控)"
    r"|作为[^，,。.;；!！\n]{0,6}主控会话"
    r"|Role\s*[:：]\s*Coordinator(?:\s+Hub)?\b"
    r"|主控会话|Coordinator\s+Hub"
    r"|\|\s*Coordinator(?:\s+Hub)?(?:\s*\(|$)"
    r"|[\"']?tags[\"']?\s*[:：]\s*\[[^\]]*[\"']research-coordinator[\"']"
    r")",
    re.IGNORECASE,
)
_GPU_RUNNER_ROLE_RE = re.compile(
    r"(?:"
    r"You\s+are\s+(?:the\s+)?Remote\s+GPU\s+Experiment\s+Runner"
    r"|[你我]是[^，,。.;；!！\n]{0,12}(?:实验执行会话|GPU\s*执行会话|实验会话)"
    r"|作为[^，,。.;；!！\n]{0,6}(?:实验执行会话|GPU\s*执行会话|实验会话)"
    r"|Role\s*[:：]\s*(?:Remote\s+)?GPU\s+(?:Experiment\s+)?Runner"
    r"|GPU\s*执行会话|实验执行会话"
    r"|\|\s*实验会话(?:\s*\(|$)"
    r"|[\"']?tags[\"']?\s*[:：]\s*\[[^\]]*[\"']research-gpu-runner[\"']"
    r")",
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


def _parse_duration_seconds(raw: Any) -> float | None:
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        val = float(raw)
        return val if val >= 0 else None
    if isinstance(raw, str):
        try:
            val = float(raw.strip())
            return val if val >= 0 else None
        except ValueError:
            return None
    return None


def _parse_minute_cron_part(part: str) -> tuple[bool, int | None, list[int]]:
    """Parse one comma-separated cron minute part.

    Returns ``(ok, step_minutes_if_step_expr, discrete_minutes)``.
    """
    token = part.strip()
    if not token:
        return False, None, []

    if "/" in token:
        base, step_raw = token.split("/", 1)
        if not step_raw.isdigit():
            return False, None, []
        step = int(step_raw)
        if step <= 0:
            return False, None, []
        if base == "*":
            return True, step, list(range(0, 60, step))
        if "-" in base:
            start_s, end_s = base.split("-", 1)
            if not (start_s.isdigit() and end_s.isdigit()):
                return False, None, []
            start, end = int(start_s), int(end_s)
            if not (0 <= start <= end <= 59):
                return False, None, []
            return True, step, list(range(start, end + 1, step))
        if base.isdigit():
            start = int(base)
            if not (0 <= start <= 59):
                return False, None, []
            return True, step, list(range(start, 60, step))
        return False, None, []

    if token == "*":
        return True, 1, list(range(60))

    if "-" in token:
        start_s, end_s = token.split("-", 1)
        if not (start_s.isdigit() and end_s.isdigit()):
            return False, None, []
        start, end = int(start_s), int(end_s)
        if not (0 <= start <= end <= 59):
            return False, None, []
        return True, None, list(range(start, end + 1))

    if token.isdigit():
        val = int(token)
        if not (0 <= val <= 59):
            return False, None, []
        return True, None, [val]

    return False, None, []


def _cron_min_interval_minutes(cron_expr: str) -> int | None:
    """Return the effective trigger interval in minutes for a 5-field cron, or None if invalid."""
    fields = cron_expr.strip().split()
    if len(fields) != 5:
        return None
    minute_field, hour_field = fields[0], fields[1]
    parts = minute_field.split(",")

    # Fast path for single step expression like */25, */20, */60, 0-59/25
    if len(parts) == 1:
        ok, step, mins = _parse_minute_cron_part(parts[0])
        if not ok:
            return None
        if step is not None:
            return step
        if len(mins) == 1:
            if hour_field == "*":
                return 60
            if hour_field.startswith("*/") and hour_field[2:].isdigit():
                return max(1, int(hour_field[2:])) * 60
            return 60

    all_mins: set[int] = set()
    for part in parts:
        ok, _, mins = _parse_minute_cron_part(part)
        if not ok or not mins:
            return None
        all_mins.update(mins)

    sorted_mins = sorted(all_mins)
    if len(sorted_mins) == 1:
        return 60
    gaps = [sorted_mins[i + 1] - sorted_mins[i] for i in range(len(sorted_mins) - 1)]
    gaps.append(60 - sorted_mins[-1] + sorted_mins[0])
    return min(gaps)


def _classify_session_role_text(text: str) -> str | None:
    """Return 'coordinator', 'reviewer', 'gpu_runner', or None based on earliest header match."""
    if not text:
        return None
    candidates: list[tuple[int, int, str]] = []
    # Lower tie-break priority ensures non-reviewer wins on exact offset ties
    for priority, role_name, pattern in (
        (0, "coordinator", _COORDINATOR_ROLE_RE),
        (1, "gpu_runner", _GPU_RUNNER_ROLE_RE),
        (2, "reviewer", _BLIND_REVIEWER_ROLE_RE),
    ):
        match = pattern.search(text)
        if match is not None:
            candidates.append((match.start(), priority, role_name))
    if not candidates:
        return None
    candidates.sort()
    return candidates[0][2]


def _classify_role_text(text: str) -> bool | None:
    """Return True if blind-reviewer role leads, False if non-reviewer role leads, else None."""
    role = _classify_session_role_text(text)
    if role is None:
        return None
    return role == "reviewer"


def _detect_session_role(payload: dict[str, Any]) -> str | None:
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
            head_role = _classify_session_role_text("".join(head_lines))
            if head_role is not None:
                return head_role
        except OSError:
            pass

    last_user_input = _as_str(payload.get("lastUserInput"))
    return _classify_session_role_text(last_user_input)


def _is_blind_reviewer_context(payload: dict[str, Any]) -> bool:
    return _detect_session_role(payload) == "reviewer"


def _check_schedule(args: dict[str, Any], payload: dict[str, Any]) -> dict[str, str]:
    last_user_input = _as_str(payload.get("lastUserInput"))
    if (
        last_user_input
        and _USER_SCHEDULE_RE.search(last_user_input)
        and not _USER_SCHEDULE_NEGATION_RE.search(last_user_input)
    ):
        return ALLOW_RESULT

    prompt = _as_str(args.get("Prompt"))
    cron_expr = _as_str(args.get("CronExpression")).strip()
    duration_sec = _parse_duration_seconds(args.get("DurationSeconds"))
    is_daemon = args.get("IsDaemon") is True
    role = _detect_session_role(payload)

    is_pure_user_reminder = bool(
        _USER_REMINDER_PROMPT_RE.search(prompt)
        and not _NON_USER_REMINDER_TARGET_RE.search(prompt)
    )

    if role in ("coordinator", "reviewer"):
        return _deny(
            "主控与盲审会话禁止自建 schedule 定时轮询、倒计时或 GPU 保活。"
            "等待子智能体或同行回传时系统会自动唤醒，请直接结束本轮等待自动通知（GPU 保活仅由 GPU 执行会话使用 */25 cron）。"
        )

    if cron_expr:
        interval_min = _cron_min_interval_minutes(cron_expr)
        if interval_min is not None and interval_min >= MIN_GPU_KEEPALIVE_CRON_MINUTES:
            if _GPU_KEEPALIVE_PROMPT_RE.search(prompt):
                return ALLOW_RESULT
            if _POLLING_PROMPT_RE.search(prompt):
                return _deny(
                    "等待子智能体或同行会话回传时系统会自动唤醒，严禁使用 schedule 设轮询闹钟。"
                )
            if not _GPU_TOKEN_GRAB_OR_WAIT_RE.search(prompt):
                return ALLOW_RESULT
            return _deny(
                "改用 scripts/colab_fleet_ctl / 单次并发探测或 */25 保活 cron，严禁高频 DurationSeconds 轮询或非保活抢卡定时。"
            )

        if _POLLING_PROMPT_RE.search(prompt):
            return _deny(
                "等待子智能体或同行会话回传时系统会自动唤醒，严禁使用高频 schedule cron 轮询。"
            )
        return _deny(
            "改用 scripts/colab_fleet_ctl / 单次并发探测或 */25 保活 cron（>= 20 分钟且仅用于远端 GPU 保活或 PRE_EVICTION_DRAIN），"
            "严禁 <20 分钟高频 cron（无论 IsDaemon 是否为 True）用于抢卡、保活或轮询等待。"
        )

    if duration_sec is not None:
        if is_pure_user_reminder:
            return ALLOW_RESULT
        if _POLLING_PROMPT_RE.search(prompt):
            return _deny(
                "等待子智能体或同行会话回传时系统会自动唤醒，严禁使用 schedule 设轮询闹钟。"
                "请直接结束本轮等待自动通知（仅用户显式要求 /schedule 定时或远端 GPU */25 保活巡检允许定时）。"
            )
        if duration_sec < MIN_DURATION_SECONDS_BYPASS_GUARD and (
            _GPU_KEEPALIVE_PROMPT_RE.search(prompt)
            or _GPU_TOKEN_GRAB_OR_WAIT_RE.search(prompt)
            or is_daemon
        ):
            return _deny(
                "改用 scripts/colab_fleet_ctl / 单次并发探测或 */25 保活 cron，严禁高频 DurationSeconds (<1200s) 轮询、倒计时堆叠或抢卡/保活/Token 刷新。"
            )
        if _GPU_KEEPALIVE_PROMPT_RE.search(prompt) or _GPU_TOKEN_GRAB_OR_WAIT_RE.search(prompt):
            return _deny(
                "改用 scripts/colab_fleet_ctl / 单次并发探测或 */25 保活 cron，严禁使用 DurationSeconds 定时执行 GPU 保活/抢卡/Token 刷新。"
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
    if any(tok in stripped for tok in ("$(", "`", "<(", ">(")):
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
            if len(rest) >= 2 and rest[0] == "-m" and rest[1] in ("pytest", "py.test"):
                continue
            return False
        return False
    return True


def _split_shell_segments_safely(cmd: str) -> list[str] | None:
    """Split shell command into raw segments; return None on substitution or unclosed quotes."""
    segments: list[str] = []
    buf: list[str] = []
    quote: str | None = None
    escaped = False
    at_word_start = True
    i = 0
    n = len(cmd)

    while i < n:
        ch = cmd[i]
        if escaped:
            buf.append(ch)
            escaped = False
            at_word_start = False
            i += 1
            continue

        if ch == "\\" and quote != "'":
            buf.append(ch)
            escaped = True
            at_word_start = False
            i += 1
            continue

        if quote is not None:
            if quote == '"' and (ch == "`" or cmd[i : i + 2] == "$("):
                return None
            buf.append(ch)
            if ch == quote:
                quote = None
            i += 1
            continue

        if ch in ("'", '"'):
            quote = ch
            buf.append(ch)
            at_word_start = False
            i += 1
            continue

        if ch == "`" or cmd[i : i + 2] in ("$(", "<(", ">("):
            return None

        if ch == "#" and at_word_start:
            while i < n and cmd[i] != "\n":
                i += 1
            continue

        if cmd[i : i + 2] in ("&&", "||"):
            seg = "".join(buf).strip()
            if seg:
                segments.append(seg)
            buf.clear()
            at_word_start = True
            i += 2
            continue

        if ch in ("|", ";", "\n"):
            seg = "".join(buf).strip()
            if seg:
                segments.append(seg)
            buf.clear()
            at_word_start = True
            i += 1
            continue

        if ch == "&":
            prev_ch = cmd[i - 1] if i > 0 else ""
            next_ch = cmd[i + 1] if i + 1 < n else ""
            if prev_ch not in ("<", ">") and next_ch != ">":
                seg = "".join(buf).strip()
                if seg:
                    segments.append(seg)
                buf.clear()
                at_word_start = True
                i += 1
                continue

        buf.append(ch)
        at_word_start = ch.isspace()
        i += 1

    if quote is not None or escaped:
        return None
    last = "".join(buf).strip()
    if last:
        segments.append(last)
    return segments


def _is_safe_git_transcript_segment(rest: list[str]) -> bool:
    """Allow safe git subcommands only without --no-index or direct transcript/task-log path args."""
    sub = next((tok for tok in rest if not tok.startswith("-")), "")
    if sub not in ("diff", "log", "show", "status", "commit"):
        return False
    if any(tok == "--no-index" or tok.startswith("--no-index=") for tok in rest):
        return False

    skip_next = False
    for tok in rest:
        if skip_next:
            skip_next = False
            continue
        if sub == "commit":
            if tok in ("-m", "--message") or (
                tok.startswith("-") and not tok.startswith("--") and tok.endswith("m")
            ):
                skip_next = True
                continue
            if tok.startswith("--message=") or (tok.startswith("-m") and len(tok) > 2):
                continue
        elif sub == "log":
            if tok in ("-S", "-G", "--grep"):
                skip_next = True
                continue
            if tok.startswith(("-S", "-G", "--grep=")) and len(tok) > 2:
                continue
        if _TRANSCRIPT_OR_TASK_LOG_RE.search(tok):
            return False
    return True


def _is_excluded_transcript_peek_cmd(cmd: str) -> bool:
    """Return True only when every command segment is an isolated pytest/ls/cd or safe git command."""
    segments = _split_shell_segments_safely(cmd)
    if not segments:
        return False

    for seg in segments:
        try:
            tokens = shlex.split(seg)
        except ValueError:
            return False
        if not tokens:
            continue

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
        is_pytest = exe in ("pytest", "py.test") or (
            bool(_PYTEST_WRAPPER_RE.match(exe))
            and len(rest) >= 2
            and rest[0] == "-m"
            and rest[1] in ("pytest", "py.test")
        )
        if is_pytest:
            if _TRANSCRIPT_OR_TASK_LOG_RE.search(seg) and _PYTEST_INLINE_READ_RE.search(seg):
                return False
            continue
        if exe in ("ls", "cd"):
            continue
        if exe == "git":
            if _is_safe_git_transcript_segment(rest):
                continue
            return False
        return False
    return True


def _check_run_command(
    args: dict[str, Any], payload: dict[str, Any] | None = None
) -> dict[str, str]:
    cmd = _as_str(args.get("CommandLine"))
    if not cmd:
        return ALLOW_RESULT

    if _TRANSCRIPT_OR_TASK_LOG_RE.search(cmd):
        last_user_input = _as_str(payload.get("lastUserInput")) if isinstance(payload, dict) else ""
        user_authorized = bool(
            last_user_input
            and _TRANSCRIPT_USER_AUTH_RE.search(last_user_input)
            and not _TRANSCRIPT_AUTH_NEGATION_RE.search(last_user_input)
        )
        if not user_authorized and not _is_excluded_transcript_peek_cmd(cmd):
            return _deny(
                "等待子智能体自动唤醒即可，严禁偷看子智能体 `transcript.jsonl` 或任务日志进度。"
            )

    if not _DELETE_CONV_RE.search(cmd):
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
        if filename.lower().endswith("_response.md"):
            continue

        if modifying or (fs_path and os.path.exists(fs_path)):
            return _ask(
                "主控与编码子智能体严禁直接修改或覆盖 reviews/*.md，整改回复请写为 *_response.md；"
                "仅独立盲审会话写新评审报告时放行。"
            )

        if blind_ctx is None:
            blind_ctx = _is_blind_reviewer_context(payload)
        if not blind_ctx:
            return _ask(
                "检测到向 reviews/*.md 写入新文件：主控与编码子智能体严禁直接代写或覆盖 reviews/*.md，"
                "整改回复请写为 *_response.md；若确属独立盲审会话写入新评审报告，请确认放行。"
            )

    return ALLOW_RESULT


# ---------------------------------------------------------------------------
# PreInvocation: sub-millisecond context bloat & stale-plugin-version guard
# ---------------------------------------------------------------------------


def _resolve_plugin_root(plugin_root: Path | str | None = None) -> Path:
    if plugin_root is not None:
        return Path(plugin_root)
    for key in ("PLUGIN_ROOT", "AGY_PLUGIN_ROOT"):
        val = os.environ.get(key)
        if not val:
            continue
        candidate = Path(val)
        if (candidate / "plugin.json").is_file():
            return candidate
    return Path(os.path.abspath(__file__)).parent.parent


def _resolve_mark_dir(state_dir: Path | str | None = None) -> Path:
    if state_dir is not None:
        return Path(state_dir)
    for key in ("LLM_RESEARCH_GUARD_STATE_DIR", "PLUGIN_DATA"):
        val = os.environ.get(key)
        if val:
            return Path(val) / "preinvocation_marks"
    return Path(tempfile.gettempdir()) / "llm-research-preinvocation-marks"


def _parse_iso_ts(value: Any) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if cleaned.endswith("Z"):
        cleaned = cleaned[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(cleaned)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp()


_TS_FALLBACK_RE = re.compile(
    r'"(?:timestamp|createTime|createdAt|ts|time)"\s*:\s*(?:"([^"\n]{1,64})"|(\d{9,13}(?:\.\d+)?))'
)


def _inspect_transcript_head(transcript_path: str) -> tuple[bool, float | None]:
    """Read first 3 transcript lines once to detect subagent transcripts and start timestamp."""
    max_read_chars = 262_144
    remaining = max_read_chars
    chunks: list[str] = []
    start_ts: float | None = None
    record_idx = 0
    try:
        with open(transcript_path, "r", encoding="utf-8", errors="replace") as fh:
            for _ in range(3):
                if remaining <= 0:
                    break
                line = fh.readline(remaining)
                if not line:
                    break
                remaining -= len(line)
                stripped = line.strip()
                if not stripped:
                    continue
                chunks.append(stripped)
                cur_idx = record_idx
                record_idx += 1
                try:
                    obj = json.loads(stripped)
                except (json.JSONDecodeError, ValueError):
                    continue
                if not isinstance(obj, dict):
                    continue
                src = obj.get("source")
                rec_type = obj.get("type")
                if cur_idx == 0 and src == "SYSTEM_SDK" and rec_type == "SYSTEM_MESSAGE":
                    return True, None
                if start_ts is None:
                    for key in ("timestamp", "createTime", "createdAt", "ts", "time"):
                        parsed = _parse_iso_ts(obj.get(key))
                        if parsed is not None:
                            start_ts = parsed
                            break
    except OSError:
        return False, None

    if start_ts is None:
        for chunk in chunks:
            for match in _TS_FALLBACK_RE.finditer(chunk):
                raw_val: Any = match.group(1)
                if raw_val is None and match.group(2) is not None:
                    raw_val = float(match.group(2))
                parsed = _parse_iso_ts(raw_val)
                if parsed is not None:
                    start_ts = parsed
                    break
            if start_ts is not None:
                break
    return False, start_ts


def _read_transcript_start_ts(transcript_path: str) -> float | None:
    return _inspect_transcript_head(transcript_path)[1]


def _read_install_meta_fast(
    plugin_root: Path, gemini_home: Path | str | None = None
) -> dict[str, Any]:
    local_meta = plugin_root / ".install-meta.json"
    if local_meta.is_file():
        try:
            data = json.loads(local_meta.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except (OSError, json.JSONDecodeError, ValueError):
            pass

    eff_home = (
        Path(gemini_home)
        if gemini_home is not None
        else Path(os.environ.get("GEMINI_HOME") or (Path.home() / ".gemini"))
    )
    cache_meta = eff_home / "cache" / "llm-research" / "install-meta.json"
    if cache_meta.is_file():
        try:
            data = json.loads(cache_meta.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                dst = _as_str(data.get("plugin_dst"))
                if not dst or os.path.abspath(dst) == os.path.abspath(str(plugin_root)):
                    return data
        except (OSError, json.JSONDecodeError, ValueError):
            pass
    return {}


def _try_claim_once_marker(mark_dir: Path, conv_key: str, reason_key: str) -> bool:
    """Atomically claim a one-time notification marker; return True iff newly claimed."""
    try:
        mark_dir.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256(f"{conv_key}\n{reason_key}".encode("utf-8")).hexdigest()[:24]
        marker_path = mark_dir / f"{digest}.mark"
        fd = os.open(str(marker_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
        try:
            os.write(fd, f"{conv_key}:{reason_key}\n".encode("utf-8"))
        finally:
            os.close(fd)
        return True
    except FileExistsError:
        return False
    except OSError:
        return False


def _get_rotate_threshold_bytes() -> int:
    raw = os.environ.get("LLM_RESEARCH_ROTATE_BYTES", "").strip()
    if raw:
        try:
            val = int(raw)
            if val > 0:
                return val
        except ValueError:
            pass
    return DEFAULT_ROTATE_BYTES


def evaluate_pre_invocation(
    payload: Any,
    *,
    plugin_root: Path | str | None = None,
    gemini_home: Path | str | None = None,
    state_dir: Path | str | None = None,
) -> dict[str, Any]:
    """Check transcript bloat (3 tiers) and post-start plugin upgrades (<1 ms, fail-open to {})."""
    try:
        if not isinstance(payload, dict):
            return {}
        if payload.get("isSubagent") is True:
            return {}
        if _as_str(payload.get("parentConversationId")).strip():
            return {}
        conv_id_raw = _as_str(payload.get("conversationId")).strip()
        root_conv_id = _as_str(payload.get("rootConversationId")).strip()
        if root_conv_id and root_conv_id != conv_id_raw:
            return {}

        transcript_path = _as_str(payload.get("transcriptPath"))
        if not transcript_path or not os.path.isfile(transcript_path):
            return {}

        is_subagent, session_start_ts = _inspect_transcript_head(transcript_path)
        if is_subagent:
            return {}

        conv_id = conv_id_raw or transcript_path
        base_threshold = _get_rotate_threshold_bytes()
        mark_dir = _resolve_mark_dir(state_dir)

        alerts: list[str] = []

        tx_size = os.path.getsize(transcript_path)
        tier1_bytes = base_threshold
        tier2_bytes = max(750_000, int(base_threshold * 1.875))
        tier3_bytes = max(1_100_000, int(base_threshold * 2.75))
        tiers = (
            ("bloat_1100k", tier3_bytes, "严重上下文膨胀/高危自动压缩区（第 3 档）"),
            ("bloat_750k", tier2_bytes, "重度上下文膨胀区（第 2 档）"),
            ("bloat_400k", tier1_bytes, "接近上下文膨胀/自动压缩失忆区（第 1 档）"),
        )
        for idx, (reason_key, tier_bytes, tier_desc) in enumerate(tiers):
            if tx_size >= tier_bytes:
                if _try_claim_once_marker(mark_dir, conv_id, reason_key):
                    alerts.append(
                        f"当前会话转录已达 {tx_size:,} B（>= {tier_desc}阈值 {tier_bytes:,} B）。"
                    )
                    for lower_key, _, _ in tiers[idx + 1 :]:
                        _try_claim_once_marker(mark_dir, conv_id, lower_key)
                break

        eff_root = _resolve_plugin_root(plugin_root)
        meta = _read_install_meta_fast(eff_root, gemini_home=gemini_home)
        installed_at_ts = _parse_iso_ts(meta.get("installed_at"))
        installed_version = _as_str(meta.get("installed_version")) or "unknown"
        if installed_at_ts is not None:
            if session_start_ts is not None and installed_at_ts > session_start_ts:
                reason_key = f"upgrade_{installed_version}_{int(installed_at_ts)}"
                if _try_claim_once_marker(mark_dir, conv_id, reason_key):
                    alerts.append(
                        f"检测到插件已在本会话启动后升级至 v{installed_version}（{meta.get('installed_at')}），当前窗口仍可能沿用旧规则。"
                    )

        if not alerts:
            return {}

        rotate_script = eff_root / "scripts" / "session_rotate.py"
        msg = (
            "[llm-research 会话轮换一次性提醒] "
            + " ".join(alerts)
            + f" 请在合适断点立即使用 `python3 {rotate_script}`（`inspect` / `anchor` / `archive`）轮换至新窗口，加载最新规则并防止自动压缩失忆。"
        )
        return {"injectSteps": [{"systemMessage": {"systemMessage": msg}}]}
    except Exception:
        return {}


def evaluate_hook(payload: Any) -> dict[str, Any]:
    """Evaluate a PreToolUse or PreInvocation JSON payload (fail-open on invalid input)."""
    if not isinstance(payload, dict):
        return ALLOW_RESULT

    if (
        payload.get("hookEventName") == "PreInvocation"
        or os.environ.get("LLM_RESEARCH_HOOK_EVENT") == "PreInvocation"
    ):
        return evaluate_pre_invocation(payload)

    tool_call = payload.get("toolCall")
    if not isinstance(tool_call, dict):
        return ALLOW_RESULT

    tool_name = _as_str(tool_call.get("name"))
    if not tool_name:
        return ALLOW_RESULT

    args = _parse_args(tool_call.get("args"))

    if tool_name == "schedule":
        return _check_schedule(args, payload)
    if tool_name == "run_command":
        return _check_run_command(args, payload)
    if tool_name in _WRITE_TOOLS:
        return _check_reviews_write(tool_name, args, payload)
    return ALLOW_RESULT


def main() -> int:
    is_pre_invocation = (
        os.environ.get("LLM_RESEARCH_HOOK_EVENT") == "PreInvocation"
        or "--pre-invocation" in sys.argv[1:]
    )
    fallback: dict[str, Any] = {} if is_pre_invocation else ALLOW_RESULT
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
        if isinstance(payload, dict) and payload.get("hookEventName") == "PreInvocation":
            is_pre_invocation = True
            fallback = {}
        result = (
            evaluate_pre_invocation(payload)
            if is_pre_invocation
            else evaluate_hook(payload)
        )
    except Exception:
        result = fallback
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
