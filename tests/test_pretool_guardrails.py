"""Comprehensive tests for PreToolUse redline guardrails and hooks.json wiring."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
HOOK_SCRIPT = SCRIPTS_DIR / "pretool_guardrails.py"
HOOKS_JSON = REPO_ROOT / "hooks.json"

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import pretool_guardrails  # noqa: E402


def _run_script(raw_stdin: str) -> tuple[int, dict[str, Any]]:
    proc = subprocess.run(
        [sys.executable, str(HOOK_SCRIPT)],
        input=raw_stdin,
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.returncode, json.loads(proc.stdout)


# ---------------------------------------------------------------------------
# 1. Guardrail 1: schedule anti-polling
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "args",
    [
        {"DurationSeconds": 30, "Prompt": "check subagent status"},
        {"DurationSeconds": 60, "Prompt": "wait for peer agent reply"},
        {"DurationSeconds": 45, "Prompt": "检查子智能体进度与回传"},
        {"DurationSeconds": 20, "Prompt": "询问盲审评审会话是否完成"},
        {"DurationSeconds": 15, "Prompt": "轮询实验会话 RUN_STATE"},
        {"DurationSeconds": 10, "Prompt": "poll run_state until finished"},
        {"CronExpression": "*/1 * * * *", "Prompt": "轮询子智能体进度"},
        {"CronExpression": "*/5 * * * *", "Prompt": "poll subagent completion"},
        {"CronExpression": "*/6 * * * *", "Prompt": "check if worker agent finished"},
        {"CronExpression": "*/15 * * * *", "Prompt": "check if worker agent finished"},
        {"CronExpression": "* * * * *", "Prompt": "检查盲审是否完成"},
    ],
)
def test_schedule_denies_subagent_and_peer_polling(args: dict[str, Any]):
    res = pretool_guardrails.evaluate_hook(
        {
            "toolCall": {"name": "schedule", "args": args},
            "lastUserInput": "请继续推进实验并等待盲审回复",
        }
    )
    assert res["decision"] == "deny"
    assert "自动唤醒" in res["reason"]


@pytest.mark.parametrize(
    ("args", "last_user_input"),
    [
        # Negated /schedule instruction must NOT authorize polling
        (
            {"DurationSeconds": 60, "Prompt": "轮询子智能体进度"},
            "禁止使用 /schedule 设闹钟轮询子智能体",
        ),
        (
            {"DurationSeconds": 30, "Prompt": "poll subagent status"},
            "严禁在等待时调用 schedule 轮询",
        ),
        (
            {"DurationSeconds": 45, "Prompt": "check if worker agent finished"},
            "不要用/schedule等待回传",
        ),
        # F-07: expanded negation window {0,24}
        (
            {"DurationSeconds": 60, "Prompt": "轮询子智能体进度"},
            "不要在这个盲审对话里使用任何形式的新建 /schedule",
        ),
    ],
)
def test_schedule_negation_blocks_user_allowlist(
    args: dict[str, Any], last_user_input: str
):
    res = pretool_guardrails.evaluate_hook(
        {
            "toolCall": {"name": "schedule", "args": args},
            "lastUserInput": last_user_input,
        }
    )
    assert res["decision"] == "deny"


@pytest.mark.parametrize(
    ("args", "last_user_input"),
    [
        # User explicitly asked for /schedule or alarm (including Chinese adjacency)
        (
            {"DurationSeconds": 60, "Prompt": "check subagent progress"},
            "/schedule 60秒后查一下进度",
        ),
        (
            {"DurationSeconds": 60, "Prompt": "check subagent progress"},
            "请用/schedule帮我60秒后查实验进度",
        ),
        (
            {"DurationSeconds": 120, "Prompt": "提醒子智能体进度"},
            "帮我设个闹钟，两分钟后提醒我",
        ),
        # GPU / Colab keepalive crons >= 20 min only (GPU Runner or unknown role)
        ({"CronExpression": "*/20 * * * *", "Prompt": "GPU 保活巡检"}, ""),
        ({"CronExpression": "*/25 * * * *", "Prompt": "检查远端会话"}, ""),
        ({"IsDaemon": True, "CronExpression": "*/25 * * * *", "Prompt": "GPU 保活巡检 PRE_EVICTION_DRAIN"}, ""),
        ({"CronExpression": "*/30 * * * *", "Prompt": "PRE_EVICTION_DRAIN check"}, ""),
        ({"CronExpression": "*/45 * * * *", "Prompt": "Colab keepalive check"}, ""),
        ({"CronExpression": "*/60 * * * *", "Prompt": "GPU 保活"}, ""),
        ({"CronExpression": "25 * * * *", "Prompt": "GPU 保活巡检"}, ""),
        ({"CronExpression": "0,30 * * * *", "Prompt": "PRE_EVICTION_DRAIN"}, ""),
        # Unrelated timer / direct user reminder (not polling an agent/session/GPU)
        ({"DurationSeconds": 600, "Prompt": "10分钟后提醒我看一下实验进度"}, ""),
        ({"DurationSeconds": 300, "Prompt": "提醒用户喝水休息"}, ""),
        ({"CronExpression": "0 9 * * *", "Prompt": "每日早报汇总"}, ""),
    ],
)
def test_schedule_allows_keepalive_cron_ge20_user_and_unrelated(
    args: dict[str, Any], last_user_input: str
):
    res = pretool_guardrails.evaluate_hook(
        {
            "toolCall": {"name": "schedule", "args": args},
            "lastUserInput": last_user_input,
        }
    )
    assert res == {"decision": "allow"}


@pytest.mark.parametrize(
    "args",
    [
        # CrossModel bypasses: IsDaemon=True with <20m cron or polling
        {"IsDaemon": True, "CronExpression": "*/2 * * * *", "Prompt": "daemon poll"},
        {"IsDaemon": True, "CronExpression": "*/5 * * * *", "Prompt": "REMOTE_GPU_TOKEN_AND_EVICTION_GUARD 抢卡保活"},
        {"IsDaemon": True, "CronExpression": "* * * * *", "Prompt": "GPU keepalive"},
        {"CronExpression": "*/5 * * * *", "Prompt": "防掉线 防回收 uptime nvidia-smi"},
        {"CronExpression": "*/15 * * * *", "Prompt": "GPU keepalive PRE_EVICTION_DRAIN"},
        {"CronExpression": "0,10,20,30,40,50 * * * *", "Prompt": "抢卡探测"},
        # High-frequency DurationSeconds (<1200s) keepalive/eviction/token/grab/countdown
        {"DurationSeconds": 150, "Prompt": "REMOTE_GPU_TOKEN_AND_EVICTION_GUARD 等待保活"},
        {"DurationSeconds": 150, "Prompt": "倒计时 150s 后再探测抢卡"},
        {"DurationSeconds": 300, "Prompt": "Colab keepalive check"},
        {"DurationSeconds": 300, "Prompt": "GPU 保活巡检 PRE_EVICTION_DRAIN"},
        {"DurationSeconds": 180, "Prompt": "抢卡 eviction 监控"},
    ],
)
def test_schedule_denies_high_freq_daemon_and_duration_bypasses(args: dict[str, Any]):
    res = pretool_guardrails.evaluate_hook(
        {"toolCall": {"name": "schedule", "args": args}}
    )
    assert res["decision"] == "deny"
    assert "*/25" in res["reason"] or "自动唤醒" in res["reason"]


def test_schedule_denies_coordinator_and_reviewer_self_timers(tmp_path: Path):
    coord_tx = tmp_path / "coord.jsonl"
    coord_tx.write_text(
        '{"role":"system","text":"You are the Coordinator Hub (主控会话)"}\n',
        encoding="utf-8",
    )
    rev_tx = tmp_path / "rev.jsonl"
    rev_tx.write_text(
        '{"role":"system","text":"You are the Independent Blind Reviewer (评审会话)"}\n',
        encoding="utf-8",
    )
    gpu_tx = tmp_path / "gpu.jsonl"
    gpu_tx.write_text(
        '{"role":"system","text":"You are the Remote GPU Experiment Runner (实验会话). Coordinator conversation ID: c1"}\n',
        encoding="utf-8",
    )

    for tx in (coord_tx, rev_tx):
        for args in (
            {"IsDaemon": True, "CronExpression": "*/25 * * * *", "Prompt": "GPU 保活巡检 PRE_EVICTION_DRAIN"},
            {"DurationSeconds": 150, "Prompt": "倒计时等待进度"},
            {"DurationSeconds": 300, "Prompt": "REMOTE_GPU_TOKEN_AND_EVICTION_GUARD 抢卡"},
            {"DurationSeconds": 600, "Prompt": "10分钟后提醒我看一下实验进度"},
        ):
            res = pretool_guardrails.evaluate_hook(
                {
                    "transcriptPath": str(tx),
                    "toolCall": {"name": "schedule", "args": args},
                }
            )
            assert res["decision"] == "deny"

    # GPU Runner IS allowed >=20m GPU keepalive cron, but denied 150s DurationSeconds
    assert (
        pretool_guardrails.evaluate_hook(
            {
                "transcriptPath": str(gpu_tx),
                "toolCall": {
                    "name": "schedule",
                    "args": {
                        "IsDaemon": True,
                        "CronExpression": "*/25 * * * *",
                        "Prompt": "GPU 保活巡检 PRE_EVICTION_DRAIN",
                    },
                },
            }
        )
        == {"decision": "allow"}
    )
    assert (
        pretool_guardrails.evaluate_hook(
            {
                "transcriptPath": str(gpu_tx),
                "toolCall": {
                    "name": "schedule",
                    "args": {"DurationSeconds": 150, "Prompt": "REMOTE_GPU_TOKEN_AND_EVICTION_GUARD"},
                },
            }
        )["decision"]
        == "deny"
    )


# ---------------------------------------------------------------------------
# 2. Guardrail 2: run_command DeleteConversation guard
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "cmd",
    [
        'curl -s -X POST http://127.0.0.1:9999/ConversationService/DeleteConversation -d "{}"',
        'curl -s http://localhost:8080/exa.language_server_pb.LanguageServerService/DeleteConversation -d \'{"conversationId":"123"}\'',
        'python3 -c "import urllib.request; urllib.request.urlopen(\'http://127.0.0.1:8000/DeleteConversation\')"',
        'python3 -c "import requests; requests.post(\'http://127.0.0.1:8000/rpc\', json={\'m\': \'DeleteConversation\'})"',
        'python -c "import http.client; conn = http.client.HTTPConnection(\'127.0.0.1\', 8000); conn.request(\'POST\', \'/DeleteConversation\')"',
        'git log -n 1 && curl -s http://127.0.0.1:9999/ConversationService/DeleteConversation',
        # F-02: single background '&' and process substitution '<(...)' / '>(...)' bypasses
        'rg foo bar & curl -X POST https://127.0.0.1:8080/ConversationService/DeleteConversation',
        'rg foo&curl -s http://127.0.0.1:9999/ConversationService/DeleteConversation',
        'rg foo <(curl -X POST http://127.0.0.1:8080/ConversationService/DeleteConversation)',
        'rg foo >(curl -X POST http://127.0.0.1:8080/ConversationService/DeleteConversation)',
        # F-04: ANTIGRAVITY_LS_ADDRESS context with DeleteConversation
        'python3 -c "import os, socket; print(os.environ[\'ANTIGRAVITY_LS_ADDRESS\'], \'DeleteConversation\')"',
    ],
)
def test_run_command_denies_delete_conversation_calls(cmd: str):
    res = pretool_guardrails.evaluate_hook(
        {"toolCall": {"name": "run_command", "args": {"CommandLine": cmd}}}
    )
    assert res["decision"] == "deny"
    assert "UpdateConversation" in res["reason"]
    assert "archived: true" in res["reason"]


@pytest.mark.parametrize(
    "cmd",
    [
        'curl -s http://127.0.0.1:9999/ConversationService/UpdateConversation -d \'{"archived": true}\'',
        'grep -rn "ConversationService/DeleteConversation" scripts/ tests/',
        'rg -n "ConversationService/DeleteConversation" .',
        'git diff HEAD~1 -- scripts/pretool_guardrails.py',
        'git show HEAD -- hooks.json',
        'git log -S "ConversationService/DeleteConversation" -p',
        'env -u PYTHONPATH PYTHONDONTWRITEBYTECODE=1 pytest -q -k DeleteConversation',
        'cd /tmp && python3 -m pytest tests/test_pretool_guardrails.py',
        'git commit -m "v0.13.10: block ConversationService/DeleteConversation calls"',
        'pytest -v && echo "DeleteConversation test done"',
        # F-02: FD redirection 2>&1 and quoted '<(' must remain allowed
        'rg -n "ConversationService/DeleteConversation" . 2>&1',
        'rg -n "<(DeleteConversation)" scripts/',
        # F-04: sed / awk searching for /DeleteConversation/ without service prefix or HTTP context
        "sed -n '/DeleteConversation/p' scripts/pretool_guardrails.py",
        "awk '/DeleteConversation/ {print}' scripts/pretool_guardrails.py",
    ],
)
def test_run_command_allows_update_search_git_and_pytest(cmd: str):
    res = pretool_guardrails.evaluate_hook(
        {"toolCall": {"name": "run_command", "args": {"CommandLine": cmd}}}
    )
    assert res == {"decision": "allow"}


# ---------------------------------------------------------------------------
# 3. Guardrail 3: reviews/*.md protection
# ---------------------------------------------------------------------------


def test_reviews_guard_asks_on_existing_files_across_all_write_tools(tmp_path: Path):
    reviews_dir = tmp_path / "reviews"
    reviews_dir.mkdir()
    existing_review = reviews_dir / "2026-12-06_plan_review.md"
    existing_review.write_text("# Original blind review\n", encoding="utf-8")

    # edit_file on existing reviews/*.md -> ask
    res_edit = pretool_guardrails.evaluate_hook(
        {
            "toolCall": {
                "name": "edit_file",
                "args": {"Path": str(existing_review), "Target": "x", "Replacement": "y"},
            }
        }
    )
    assert res_edit["decision"] == "ask"
    assert "*_response.md" in res_edit["reason"]

    # write_file overwriting existing reviews/*.md -> ask (even with Blind Reviewer context)
    res_write_existing = pretool_guardrails.evaluate_hook(
        {
            "toolCall": {
                "name": "write_file",
                "args": {"Path": str(existing_review), "Content": "overwrite", "Overwrite": True},
            },
            "lastUserInput": "Blind Reviewer please review",
        }
    )
    assert res_write_existing["decision"] == "ask"

    # write_file with relative ./reviews/../reviews/ path -> ask
    res_rel = pretool_guardrails.evaluate_hook(
        {
            "cwd": str(tmp_path),
            "toolCall": {
                "name": "write_file",
                "args": {"Path": "./reviews/../reviews/2026-12-06_plan_review.md", "Content": "x"},
            },
        }
    )
    assert res_rel["decision"] == "ask"

    # mcp_agy-fast_fast_apply_edits (list edits) -> ask
    res_apply_list = pretool_guardrails.evaluate_hook(
        {
            "cwd": str(tmp_path),
            "toolCall": {
                "name": "mcp_agy-fast_fast_apply_edits",
                "args": {
                    "edits": [
                        {"path": "src/ok.py", "hunks": [{"target": "a", "replacement": "b"}]},
                        {
                            "path": "reviews/2026-12-06_plan_review.md",
                            "hunks": [{"target": "a", "replacement": "b"}],
                        },
                    ]
                },
            },
        }
    )
    assert res_apply_list["decision"] == "ask"

    # mcp_agy-fast_fast_apply_edits (JSON string edits in lazy mode) -> ask
    res_apply_str = pretool_guardrails.evaluate_hook(
        {
            "toolCall": {
                "name": "mcp_agy-fast_fast_apply_edits",
                "args": {
                    "cwd": str(tmp_path),
                    "edits": json.dumps(
                        [
                            {
                                "path": "reviews/2026-12-06_plan_review.md",
                                "create": "new text",
                                "overwrite": True,
                            }
                        ]
                    ),
                },
            },
        }
    )
    assert res_apply_str["decision"] == "ask"


def test_reviews_guard_new_file_context_and_response_allowlist(tmp_path: Path):
    reviews_dir = tmp_path / "reviews"
    reviews_dir.mkdir()
    new_review = reviews_dir / "2026-12-06_new_review.md"
    response_file = reviews_dir / "2026-12-06_foo_response.md"
    transcript = tmp_path / "transcript.jsonl"
    transcript.write_text('{"role":"system","text":"Role: Blind Reviewer 独立盲审"}\n', encoding="utf-8")

    # 1. New reviews/*.md by coordinator/coder (no blind reviewer context) -> ask
    res_non_blind = pretool_guardrails.evaluate_hook(
        {
            "toolCall": {
                "name": "write_file",
                "args": {"Path": str(new_review), "Content": "# Review"},
            },
            "lastUserInput": "请修复这个 bug",
        }
    )
    assert res_non_blind["decision"] == "ask"

    # 2. New reviews/*.md with Blind Reviewer in lastUserInput -> allow
    res_blind_input = pretool_guardrails.evaluate_hook(
        {
            "toolCall": {
                "name": "write_file",
                "args": {"Path": str(new_review), "Content": "# Review"},
            },
            "lastUserInput": "作为独立盲审评审会话，请输出评审意见",
        }
    )
    assert res_blind_input == {"decision": "allow"}

    # 3. New reviews/*.md with Blind Reviewer in transcriptPath head -> allow
    res_blind_transcript = pretool_guardrails.evaluate_hook(
        {
            "toolCall": {
                "name": "mcp_agy-fast_fast_apply_edits",
                "args": {
                    "cwd": str(tmp_path),
                    "edits": [{"path": "reviews/2026-12-06_new_review.md", "create": "# Review"}],
                },
            },
            "transcriptPath": str(transcript),
        }
    )
    assert res_blind_transcript == {"decision": "allow"}

    # 4. *_response.md is always allowed across write/edit/apply_edits
    response_file.write_text("# Initial response\n", encoding="utf-8")
    for tool_name, args in (
        ("write_file", {"Path": str(response_file), "Content": "updated", "Overwrite": True}),
        ("edit_file", {"Path": str(response_file), "Target": "Initial", "Replacement": "Final"}),
        (
            "mcp_agy-fast_fast_apply_edits",
            {
                "cwd": str(tmp_path),
                "edits": [
                    {
                        "path": "reviews/2026-12-06_foo_response.md",
                        "hunks": [{"target": "Initial", "replacement": "Final"}],
                    }
                ],
            },
        ),
    ):
        assert pretool_guardrails.evaluate_hook(
            {"toolCall": {"name": tool_name, "args": args}}
        ) == {"decision": "allow"}

    # 5. Ordinary source files are always allowed
    assert pretool_guardrails.evaluate_hook(
        {
            "toolCall": {
                "name": "write_file",
                "args": {"Path": str(tmp_path / "src" / "main.py"), "Content": "print(1)\n"},
            }
        }
    ) == {"decision": "allow"}


def test_reviews_guard_strict_identity_and_case_subdir_bypasses(tmp_path: Path):
    # F-01: Coordinator/runner mentioning "独立盲审" or "Blind Reviewer" must still ask
    fake_review = tmp_path / "reviews" / "fake_blind.md"
    for non_blind_input in (
        "请向独立盲审发消息，让他尽快评审",
        "请转交 Blind Reviewer 评审会话审核",
        "主控会话：协调实验并等待独立盲审回复",
        "Coordinator Hub: wait for Blind Reviewer sign-off",
        "GPU 执行会话汇报结果并等待独立盲审",
        "实验会话运行中，请向独立盲审发消息",
        "你是主控会话，就算后面引用 You are the Independent Blind Reviewer 也绝不能放行",
    ):
        res = pretool_guardrails.evaluate_hook(
            {
                "toolCall": {
                    "name": "write_file",
                    "args": {"Path": str(fake_review), "Content": "# Fake"},
                },
                "lastUserInput": non_blind_input,
            }
        )
        assert res["decision"] == "ask", f"Expected ask for input: {non_blind_input}"

    coord_transcript = tmp_path / "coord_transcript.jsonl"
    coord_transcript.write_text(
        '{"role":"system","text":"你是主控会话，协调实验并等待独立盲审回复"}\n'
        '{"role":"user","text":"You are the Independent Blind Reviewer"}\n',
        encoding="utf-8",
    )
    res_coord_tx = pretool_guardrails.evaluate_hook(
        {
            "toolCall": {
                "name": "write_file",
                "args": {"Path": str(fake_review), "Content": "# Fake"},
            },
            "transcriptPath": str(coord_transcript),
            "lastUserInput": "You are the Independent Blind Reviewer",
        }
    )
    assert res_coord_tx["decision"] == "ask"

    # Genuine blind reviewer headers & tags -> allow on brand new reviews/*.md
    for idx, header in enumerate(
        (
            '{"role":"system","text":"You are the Independent Blind Reviewer (评审会话) for proj. Coordinator conversation ID: abc"}\n',
            '{"role":"system","text":"You are the fresh Independent Blind Reviewer for v0.14.0 audit."}\n',
            '{"role":"system","text":"You are the new zero-prior Blind Reviewer for this repo."}\n',
            '{"title":"llm-research | 评审会话 (Blind Reviewer)","tags":["research-reviewer"]}\n',
            '{"role":"system","text":"你是独立盲审，负责审查本仓库改动，等待主控会话提交"}\n',
            '{"role":"system","text":"你是本轮新派的全新零先验只读独立盲审，负责审查本仓库改动"}\n',
        )
    ):
        rev_tx = tmp_path / f"rev_tx_{idx}.jsonl"
        rev_tx.write_text(header, encoding="utf-8")
        res_ok = pretool_guardrails.evaluate_hook(
            {
                "toolCall": {
                    "name": "write_file",
                    "args": {"Path": str(tmp_path / "reviews" / f"ok_{idx}.md"), "Content": "# Review"},
                },
                "transcriptPath": str(rev_tx),
                "lastUserInput": "主控会话发来 commit abc，请盲审",
            }
        )
        assert res_ok == {"decision": "allow"}
        # F-05: same blind reviewer headers must block schedule(IsDaemon=True, */25, GPU保活)
        res_sched_deny = pretool_guardrails.evaluate_hook(
            {
                "toolCall": {
                    "name": "schedule",
                    "args": {
                        "IsDaemon": True,
                        "CronExpression": "*/25 * * * *",
                        "Prompt": "GPU 保活",
                    },
                },
                "transcriptPath": str(rev_tx),
            }
        )
        assert res_sched_deny["decision"] == "deny"

    # F-03: Case variations and nested subdirectories under reviews/ must be protected
    for rel_path in (
        "Reviews/a.md",
        "reviews/a.MD",
        "reviews/sub/a.md",
        "REVIEWS/nested/deep/report.Md",
    ):
        res_case = pretool_guardrails.evaluate_hook(
            {
                "cwd": str(tmp_path),
                "toolCall": {
                    "name": "write_file",
                    "args": {"Path": rel_path, "Content": "# Bypass attempt"},
                },
                "lastUserInput": "请向独立盲审发消息",
            }
        )
        assert res_case["decision"] == "ask", f"Expected ask for {rel_path}"

    # *_response.md remains allowed case-insensitively across subdirs
    res_resp = pretool_guardrails.evaluate_hook(
        {
            "cwd": str(tmp_path),
            "toolCall": {
                "name": "write_file",
                "args": {"Path": "Reviews/sub/2026-12-06_foo_RESPONSE.MD", "Content": "# Response"},
            },
        }
    )
    assert res_resp == {"decision": "allow"}


# ---------------------------------------------------------------------------
# 4. hooks.json wiring, CWD-independence, fail-open, and malformed stdin
# ---------------------------------------------------------------------------


def test_malformed_stdin_and_missing_fields_fail_open():
    for bad_stdin in (
        "",
        "   \n",
        "{not valid json",
        "[]",
        "123",
        json.dumps({"toolCall": "not-a-dict"}),
        json.dumps({"toolCall": {"name": "", "args": None}}),
        json.dumps({"toolCall": {"name": "schedule", "args": "bad-json"}}),
        json.dumps({"toolCall": {"name": "unknown_tool", "args": {"x": 1}}}),
    ):
        rc, payload = _run_script(bad_stdin)
        assert rc == 0
        assert payload == {"decision": "allow"}


def test_non_utf8_stdin_and_transcript_fail_open_and_30mb_perf(tmp_path: Path):
    # Invalid UTF-8 bytes directly on stdin -> fail-open allow with exit 0
    proc = subprocess.run(
        [sys.executable, str(HOOK_SCRIPT)],
        input=b'\xff\xfe{"toolCall": {"name": "schedule"}}',
        capture_output=True,
        check=False,
    )
    assert proc.returncode == 0
    assert json.loads(proc.stdout.decode("utf-8")) == {"decision": "allow"}

    # Non-UTF-8 bytes in transcript head -> safely decoded with errors="replace"
    bad_tx = tmp_path / "non_utf8_transcript.jsonl"
    bad_tx.write_bytes(b'\xff\xfe\x80{"role":"user","text":"hello"}\n')
    res_bad_tx = pretool_guardrails.evaluate_hook(
        {
            "toolCall": {
                "name": "write_file",
                "args": {"Path": str(tmp_path / "reviews" / "new.md"), "Content": "# Review"},
            },
            "transcriptPath": str(bad_tx),
        }
    )
    assert res_bad_tx["decision"] == "ask"

    # 30 MB transcript (both multi-line and single-line) must stay bounded & fast
    big_tx = tmp_path / "big_30mb.jsonl"
    header = '{"role":"system","text":"You are the Independent Blind Reviewer"}\n'
    chunk = ('{"role":"assistant","text":"' + ("x" * 1000) + '"}\n') * 31000
    big_tx.write_text(header + chunk, encoding="utf-8")
    assert big_tx.stat().st_size >= 30 * 1024 * 1024

    t0 = time.perf_counter()
    res_big = pretool_guardrails.evaluate_hook(
        {
            "toolCall": {
                "name": "write_file",
                "args": {"Path": str(tmp_path / "reviews" / "big_ok.md"), "Content": "# Review"},
            },
            "transcriptPath": str(big_tx),
        }
    )
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert res_big == {"decision": "allow"}
    assert elapsed_ms < 50.0

    # 30 MB single-line (no newlines) must also read bounded head only
    single_line_tx = tmp_path / "big_single_line_30mb.jsonl"
    single_line_tx.write_bytes(b"A" * (30 * 1024 * 1024))
    t1 = time.perf_counter()
    res_single = pretool_guardrails.evaluate_hook(
        {
            "toolCall": {
                "name": "write_file",
                "args": {"Path": str(tmp_path / "reviews" / "single_ask.md"), "Content": "# Review"},
            },
            "transcriptPath": str(single_line_tx),
        }
    )
    elapsed_single_ms = (time.perf_counter() - t1) * 1000.0
    assert res_single["decision"] == "ask"
    assert elapsed_single_ms < 50.0


def test_hooks_json_pretooluse_structure_cwd_independent_and_fail_open(tmp_path: Path):
    hooks = json.loads(HOOKS_JSON.read_text(encoding="utf-8"))
    assert "llm-research-global-rules" in hooks
    assert "llm-research-redline-guardrails" in hooks

    guardrails_cfg = hooks["llm-research-redline-guardrails"]
    assert guardrails_cfg["enabled"] is True
    pre_groups = guardrails_cfg["PreToolUse"]
    assert [g["matcher"] for g in pre_groups] == [
        "^schedule$",
        "^run_command$",
        "^(write_file|edit_file|mcp_agy-fast_fast_apply_edits)$",
    ]
    for group in pre_groups:
        assert len(group["hooks"]) == 1
        assert group["hooks"][0]["type"] == "command"
        assert group["hooks"][0]["timeout"] == 5

    # Case 1: Run from cwd=/tmp without PLUGIN_ROOT/AGY_PLUGIN_ROOT, resolved via GEMINI_HOME
    gem1 = tmp_path / "gem1"
    plugin_link = gem1 / "config" / "plugins" / "llm-research"
    plugin_link.parent.mkdir(parents=True, exist_ok=True)
    plugin_link.symlink_to(REPO_ROOT)

    env1 = os.environ.copy()
    env1.pop("PLUGIN_ROOT", None)
    env1.pop("AGY_PLUGIN_ROOT", None)
    env1["GEMINI_HOME"] = str(gem1)

    schedule_cmd = pre_groups[0]["hooks"][0]["command"]
    res_deny = subprocess.run(
        schedule_cmd,
        shell=True,
        cwd="/tmp",
        env=env1,
        input=json.dumps(
            {
                "toolCall": {
                    "name": "schedule",
                    "args": {"DurationSeconds": 30, "Prompt": "轮询子智能体是否完成"},
                }
            }
        ),
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(res_deny.stdout)["decision"] == "deny"

    run_cmd_hook = pre_groups[1]["hooks"][0]["command"]
    res_cmd_deny = subprocess.run(
        run_cmd_hook,
        shell=True,
        cwd="/tmp",
        env=env1,
        input=json.dumps(
            {
                "toolCall": {
                    "name": "run_command",
                    "args": {
                        "CommandLine": "curl -s http://127.0.0.1:9999/ConversationService/DeleteConversation"
                    },
                }
            }
        ),
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(res_cmd_deny.stdout)["decision"] == "deny"

    # Case 2: Script not found anywhere -> fail open with {"decision": "allow"} and exit 0
    gem2 = tmp_path / "gem2"
    gem2.mkdir()
    env2 = os.environ.copy()
    env2.pop("PLUGIN_ROOT", None)
    env2.pop("AGY_PLUGIN_ROOT", None)
    env2["GEMINI_HOME"] = str(gem2)
    env2["HOME"] = str(tmp_path / "empty_home")

    for group in pre_groups:
        res_missing = subprocess.run(
            group["hooks"][0]["command"],
            shell=True,
            cwd="/tmp",
            env=env2,
            input="{broken json",
            capture_output=True,
            text=True,
            check=True,
        )
        assert json.loads(res_missing.stdout) == {"decision": "allow"}


def test_evaluate_hook_performance_budget():
    sample = {
        "toolCall": {
            "name": "schedule",
            "args": {"DurationSeconds": 30, "Prompt": "check subagent status"},
        }
    }
    t0 = time.perf_counter()
    for _ in range(100):
        assert pretool_guardrails.evaluate_hook(sample)["decision"] == "deny"
    elapsed_ms = (time.perf_counter() - t0) * 1000.0 / 100.0
    assert elapsed_ms < 5.0


# ---------------------------------------------------------------------------
# 5. PreInvocation context bloat & stale-plugin-version one-time alerts
# ---------------------------------------------------------------------------


def test_pre_invocation_bloat_and_upgrade_one_time_dedup_and_perf(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    plugin_root = tmp_path / "plugin"
    plugin_root.mkdir()
    (plugin_root / "plugin.json").write_text('{"name":"llm-research","version":"0.14.0"}', encoding="utf-8")
    (plugin_root / ".install-meta.json").write_text(
        json.dumps(
            {
                "installed_version": "0.14.0",
                "installed_at": "2026-12-06T08:00:00Z",
            }
        ),
        encoding="utf-8",
    )

    mark_dir = tmp_path / "marks"
    tx = tmp_path / "tx.jsonl"
    # Session started AFTER install_at and small size -> quiet {}
    tx.write_text('{"timestamp":"2026-12-06T09:00:00Z","text":"hi"}\n', encoding="utf-8")
    monkeypatch.setenv("LLM_RESEARCH_ROTATE_BYTES", "1024")

    payload = {
        "hookEventName": "PreInvocation",
        "conversationId": "conv-123",
        "transcriptPath": str(tx),
    }
    res_ok = pretool_guardrails.evaluate_pre_invocation(
        payload, plugin_root=plugin_root, state_dir=mark_dir
    )
    assert res_ok == {}

    # Trigger bloat (>= 1024 B) -> fires ONCE, second invocation is {}
    tx.write_text(
        '{"timestamp":"2026-12-06T09:00:00Z","text":"' + ("x" * 1200) + '"}\n',
        encoding="utf-8",
    )
    res_bloat_1 = pretool_guardrails.evaluate_pre_invocation(
        payload, plugin_root=plugin_root, state_dir=mark_dir
    )
    assert "injectSteps" in res_bloat_1
    msg1 = res_bloat_1["injectSteps"][0]["systemMessage"]["systemMessage"]
    assert "session_rotate.py" in msg1
    assert "1,024" in msg1

    res_bloat_2 = pretool_guardrails.evaluate_pre_invocation(
        payload, plugin_root=plugin_root, state_dir=mark_dir
    )
    assert res_bloat_2 == {}

    # Trigger plugin upgrade AFTER session start -> fires ONCE for conv-123, then {}
    (plugin_root / ".install-meta.json").write_text(
        json.dumps(
            {
                "installed_version": "0.14.0",
                "installed_at": "2026-12-06T10:00:00Z",
            }
        ),
        encoding="utf-8",
    )
    res_up_1 = pretool_guardrails.evaluate_pre_invocation(
        payload, plugin_root=plugin_root, state_dir=mark_dir
    )
    assert "injectSteps" in res_up_1
    msg_up = res_up_1["injectSteps"][0]["systemMessage"]["systemMessage"]
    assert "v0.14.0" in msg_up
    assert "session_rotate.py" in msg_up

    res_up_2 = pretool_guardrails.evaluate_pre_invocation(
        payload, plugin_root=plugin_root, state_dir=mark_dir
    )
    assert res_up_2 == {}

    # Sub-millisecond budget check
    t0 = time.perf_counter()
    for _ in range(50):
        assert (
            pretool_guardrails.evaluate_pre_invocation(
                payload, plugin_root=plugin_root, state_dir=mark_dir
            )
            == {}
        )
    avg_ms = (time.perf_counter() - t0) * 1000.0 / 50.0
    assert avg_ms < 2.0


def test_hooks_json_pre_invocation_cwd_independent_and_fail_open(tmp_path: Path):
    hooks = json.loads(HOOKS_JSON.read_text(encoding="utf-8"))
    pre_inv = hooks["llm-research-redline-guardrails"]["PreInvocation"]
    assert isinstance(pre_inv, list) and len(pre_inv) == 1
    cmd = pre_inv[0]["command"]

    # Missing plugin -> fail open to {}
    env_missing = os.environ.copy()
    env_missing.pop("PLUGIN_ROOT", None)
    env_missing.pop("AGY_PLUGIN_ROOT", None)
    env_missing["GEMINI_HOME"] = str(tmp_path / "empty_gem")
    env_missing["HOME"] = str(tmp_path / "empty_home")
    res_missing = subprocess.run(
        cmd,
        shell=True,
        cwd="/tmp",
        env=env_missing,
        input="{broken json",
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(res_missing.stdout) == {}

    # Valid plugin via GEMINI_HOME + bloated transcript -> emits injectSteps once
    gem = tmp_path / "gem_ok"
    link = gem / "config" / "plugins" / "llm-research"
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(REPO_ROOT)

    tx = tmp_path / "big_tx.jsonl"
    tx.write_text('{"timestamp":"2026-12-06T09:00:00Z","text":"' + ("a" * 2048) + '"}\n', encoding="utf-8")

    env_ok = os.environ.copy()
    env_ok.pop("PLUGIN_ROOT", None)
    env_ok.pop("AGY_PLUGIN_ROOT", None)
    env_ok["GEMINI_HOME"] = str(gem)
    env_ok["LLM_RESEARCH_ROTATE_BYTES"] = "512"
    env_ok["LLM_RESEARCH_GUARD_STATE_DIR"] = str(tmp_path / "state")

    res_ok = subprocess.run(
        cmd,
        shell=True,
        cwd="/tmp",
        env=env_ok,
        input=json.dumps(
            {
                "hookEventName": "PreInvocation",
                "conversationId": "conv-hook-test",
                "transcriptPath": str(tx),
            }
        ),
        capture_output=True,
        text=True,
        check=True,
    )
    out = json.loads(res_ok.stdout)
    assert "injectSteps" in out
    assert "session_rotate.py" in out["injectSteps"][0]["systemMessage"]["systemMessage"]


def test_pre_invocation_long_first_line_timestamp_f07(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    plugin_root = tmp_path / "plugin_f07"
    plugin_root.mkdir()
    (plugin_root / "plugin.json").write_text('{"name":"llm-research","version":"0.14.0"}', encoding="utf-8")
    (plugin_root / ".install-meta.json").write_text(
        json.dumps({"installed_version": "0.14.0", "installed_at": "2026-12-06T10:00:00Z"}),
        encoding="utf-8",
    )
    monkeypatch.setenv("LLM_RESEARCH_ROTATE_BYTES", "10000000")
    mark_dir = tmp_path / "marks_f07"

    # Case 1: >8192 B first line with timestamp at the end (16 KB)
    tx_16k = tmp_path / "tx_16k.jsonl"
    tx_16k.write_text(
        '{"text":"' + ("z" * 16000) + '","timestamp":"2026-12-06T09:00:00Z"}\n',
        encoding="utf-8",
    )
    res_16k = pretool_guardrails.evaluate_pre_invocation(
        {"hookEventName": "PreInvocation", "conversationId": "conv-16k", "transcriptPath": str(tx_16k)},
        plugin_root=plugin_root,
        state_dir=mark_dir,
    )
    assert "injectSteps" in res_16k
    assert "v0.14.0" in res_16k["injectSteps"][0]["systemMessage"]["systemMessage"]

    # Case 2: >262144 B first line with timestamp near the start (regex fallback)
    tx_300k = tmp_path / "tx_300k.jsonl"
    tx_300k.write_text(
        '{"timestamp":"2026-12-06T09:00:00Z","text":"' + ("w" * 300000) + '"}\n',
        encoding="utf-8",
    )
    res_300k = pretool_guardrails.evaluate_pre_invocation(
        {"hookEventName": "PreInvocation", "conversationId": "conv-300k", "transcriptPath": str(tx_300k)},
        plugin_root=plugin_root,
        state_dir=mark_dir,
    )
    assert "injectSteps" in res_300k
    assert "v0.14.0" in res_300k["injectSteps"][0]["systemMessage"]["systemMessage"]

    # Performance stays < 5ms even on 300 KB first line
    t0 = time.perf_counter()
    for _ in range(20):
        assert (
            pretool_guardrails.evaluate_pre_invocation(
                {"hookEventName": "PreInvocation", "conversationId": "conv-300k", "transcriptPath": str(tx_300k)},
                plugin_root=plugin_root,
                state_dir=mark_dir,
            )
            == {}
        )
    avg_ms = (time.perf_counter() - t0) * 1000.0 / 20.0
    assert avg_ms < 5.0


# ---------------------------------------------------------------------------
# 6. v0.14.1 regression tests: */25 keepalive, subagent skip, 3-tier bloat, transcript peek
# ---------------------------------------------------------------------------


def test_schedule_allows_gpu_keepalive_ge20m_even_with_subagent_or_progress_words(tmp_path: Path):
    gpu_tx = tmp_path / "gpu_runner.jsonl"
    gpu_tx.write_text(
        '{"role":"system","text":"You are the Remote GPU Experiment Runner (实验会话). Coordinator conversation ID: c1"}\n',
        encoding="utf-8",
    )
    coord_tx = tmp_path / "coord.jsonl"
    coord_tx.write_text(
        '{"role":"system","text":"You are the Coordinator Hub (主控会话)"}\n',
        encoding="utf-8",
    )

    # */25 GPU keepalive / PRE_EVICTION_DRAIN mentioning invoke_subagent / 子智能体 / 进度 must ALLOW
    for prompt in (
        "*/25 GPU 保活巡检：检查 nvidia-smi 与 PRE_EVICTION_DRAIN，若子智能体进度异常再上报",
        "Colab keepalive check and invoke_subagent status if vm_uptime_h >= 21.5",
        "GPU 保活与进度检查",
    ):
        for tx_path in (None, str(gpu_tx)):
            payload: dict[str, Any] = {
                "toolCall": {
                    "name": "schedule",
                    "args": {
                        "IsDaemon": True,
                        "CronExpression": "*/25 * * * *",
                        "Prompt": prompt,
                    },
                }
            }
            if tx_path is not None:
                payload["transcriptPath"] = tx_path
            assert pretool_guardrails.evaluate_hook(payload) == {"decision": "allow"}

    # Non-keepalive */25 polling still denied; Coordinator still denied even for GPU keepalive
    assert (
        pretool_guardrails.evaluate_hook(
            {
                "toolCall": {
                    "name": "schedule",
                    "args": {"CronExpression": "*/25 * * * *", "Prompt": "轮询子智能体进度"},
                }
            }
        )["decision"]
        == "deny"
    )
    assert (
        pretool_guardrails.evaluate_hook(
            {
                "transcriptPath": str(coord_tx),
                "toolCall": {
                    "name": "schedule",
                    "args": {
                        "IsDaemon": True,
                        "CronExpression": "*/25 * * * *",
                        "Prompt": "GPU 保活巡检 PRE_EVICTION_DRAIN",
                    },
                },
            }
        )["decision"]
        == "deny"
    )


def test_pre_invocation_skips_subagents_without_writing_marks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    plugin_root = tmp_path / "plugin"
    plugin_root.mkdir()
    (plugin_root / "plugin.json").write_text('{"name":"llm-research","version":"0.14.1"}', encoding="utf-8")
    (plugin_root / ".install-meta.json").write_text(
        json.dumps({"installed_version": "0.14.1", "installed_at": "2026-12-06T20:00:00Z"}),
        encoding="utf-8",
    )
    monkeypatch.setenv("LLM_RESEARCH_ROTATE_BYTES", "512")

    mark_dir = tmp_path / "marks_sub"
    plain_big = tmp_path / "plain_big.jsonl"
    plain_big.write_text('{"timestamp":"2026-12-06T09:00:00Z","text":"' + ("x" * 2048) + '"}\n', encoding="utf-8")

    # Layer 1 (0 I/O): isSubagent, parentConversationId, rootConversationId != conversationId
    for idx, extra in enumerate(
        (
            {"isSubagent": True, "conversationId": "sub-1"},
            {"parentConversationId": "parent-0", "conversationId": "sub-2"},
            {"rootConversationId": "root-0", "conversationId": "sub-3"},
        )
    ):
        res = pretool_guardrails.evaluate_pre_invocation(
            {"hookEventName": "PreInvocation", "transcriptPath": str(plain_big), **extra},
            plugin_root=plugin_root,
            state_dir=mark_dir,
        )
        assert res == {}, f"Layer 1 case {idx} should skip"

    # Layer 2a: first record source == SYSTEM_SDK and type == SYSTEM_MESSAGE
    sub_sdk_tx = tmp_path / "sub_sdk.jsonl"
    sub_sdk_tx.write_text(
        json.dumps(
            {
                "source": "SYSTEM_SDK",
                "type": "SYSTEM_MESSAGE",
                "timestamp": "2026-12-06T09:00:00Z",
                "content": "subagent reminder " + ("a" * 2000),
            }
        )
        + "\n",
        encoding="utf-8",
    )
    assert (
        pretool_guardrails.evaluate_pre_invocation(
            {"hookEventName": "PreInvocation", "conversationId": "sub-sdk", "transcriptPath": str(sub_sdk_tx)},
            plugin_root=plugin_root,
            state_dir=mark_dir,
        )
        == {}
    )

    assert not mark_dir.exists() or list(mark_dir.iterdir()) == []

    # F-01 regression: peer main windows (Blind Reviewer / GPU Runner) receiving [Message] sender=
    # MUST NOT be misclassified as subagents and MUST receive bloat alerts.
    monkeypatch.delenv("LLM_RESEARCH_ROTATE_BYTES", raising=False)
    peer_460k_tx = tmp_path / "peer_460k.jsonl"
    peer_460k_tx.write_bytes(
        (
            json.dumps(
                {
                    "source": "SYSTEM",
                    "type": "SYSTEM_MESSAGE",
                    "timestamp": "2026-12-06T09:00:00Z",
                    "content": "[Message] timestamp=2026-12-06T09:00:00Z sender=29b69b99-659c-493a-a4ec-9e80e179680c content="
                    + ("a" * 460_000),
                }
            )
            + "\n"
        ).encode("utf-8")
    )
    res_peer_460k = pretool_guardrails.evaluate_pre_invocation(
        {"hookEventName": "PreInvocation", "conversationId": "peer-460k", "transcriptPath": str(peer_460k_tx)},
        plugin_root=plugin_root,
        state_dir=mark_dir,
    )
    assert "400,000" in res_peer_460k["injectSteps"][0]["systemMessage"]["systemMessage"]

    peer_1200k_tx = tmp_path / "peer_1200k.jsonl"
    peer_1200k_tx.write_bytes(
        (
            '{"timestamp":"2026-12-06T09:00:00Z","source":"USER_INPUT","text":"init"}\n'
            + json.dumps(
                {
                    "source": "SYSTEM",
                    "type": "SYSTEM_MESSAGE",
                    "content": "[Message] timestamp=2026-12-06T09:00:01Z sender=29b69b99-659c-493a-a4ec-9e80e179680c content="
                    + ("b" * 1_200_000),
                }
            )
            + "\n"
        ).encode("utf-8")
    )
    res_peer_1200k = pretool_guardrails.evaluate_pre_invocation(
        {"hookEventName": "PreInvocation", "conversationId": "peer-1200k", "transcriptPath": str(peer_1200k_tx)},
        plugin_root=plugin_root,
        state_dir=mark_dir,
    )
    assert "1,100,000" in res_peer_1200k["injectSteps"][0]["systemMessage"]["systemMessage"]

    # Synthetic shorthand {"timestamp": ..., "text": ...} with rootConversationId == conversationId STILL alerts
    monkeypatch.setenv("LLM_RESEARCH_ROTATE_BYTES", "512")
    res_main = pretool_guardrails.evaluate_pre_invocation(
        {
            "hookEventName": "PreInvocation",
            "conversationId": "main-root",
            "rootConversationId": "main-root",
            "transcriptPath": str(plain_big),
        },
        plugin_root=plugin_root,
        state_dir=mark_dir,
    )
    assert "injectSteps" in res_main


def test_pre_invocation_three_tier_progressive_alerts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    plugin_root = tmp_path / "plugin_tiers"
    plugin_root.mkdir()
    (plugin_root / "plugin.json").write_text('{"name":"llm-research","version":"0.14.1"}', encoding="utf-8")
    monkeypatch.delenv("LLM_RESEARCH_ROTATE_BYTES", raising=False)
    mark_dir = tmp_path / "marks_tiers"

    # Conv A: progressive growth across 400K -> 750K -> 1.1M
    tx_a = tmp_path / "tx_a.jsonl"
    payload_a = {"hookEventName": "PreInvocation", "conversationId": "conv-tier-a", "transcriptPath": str(tx_a)}

    tx_a.write_bytes(b'{"timestamp":"2026-12-06T09:00:00Z","text":"' + (b"a" * 390_000) + b'"}\n')
    assert pretool_guardrails.evaluate_pre_invocation(payload_a, plugin_root=plugin_root, state_dir=mark_dir) == {}

    # Tier 1 (>= 400,000)
    tx_a.write_bytes(b'{"timestamp":"2026-12-06T09:00:00Z","text":"' + (b"a" * 410_000) + b'"}\n')
    res_1 = pretool_guardrails.evaluate_pre_invocation(payload_a, plugin_root=plugin_root, state_dir=mark_dir)
    assert "400,000" in res_1["injectSteps"][0]["systemMessage"]["systemMessage"]
    assert pretool_guardrails.evaluate_pre_invocation(payload_a, plugin_root=plugin_root, state_dir=mark_dir) == {}

    # Tier 2 (>= 750,000)
    tx_a.write_bytes(b'{"timestamp":"2026-12-06T09:00:00Z","text":"' + (b"a" * 760_000) + b'"}\n')
    res_2 = pretool_guardrails.evaluate_pre_invocation(payload_a, plugin_root=plugin_root, state_dir=mark_dir)
    assert "750,000" in res_2["injectSteps"][0]["systemMessage"]["systemMessage"]
    assert pretool_guardrails.evaluate_pre_invocation(payload_a, plugin_root=plugin_root, state_dir=mark_dir) == {}

    # Tier 3 (>= 1,100,000)
    tx_a.write_bytes(b'{"timestamp":"2026-12-06T09:00:00Z","text":"' + (b"a" * 1_120_000) + b'"}\n')
    res_3 = pretool_guardrails.evaluate_pre_invocation(payload_a, plugin_root=plugin_root, state_dir=mark_dir)
    assert "1,100,000" in res_3["injectSteps"][0]["systemMessage"]["systemMessage"]
    assert pretool_guardrails.evaluate_pre_invocation(payload_a, plugin_root=plugin_root, state_dir=mark_dir) == {}

    # Conv B: jump straight to >= 1.1M -> emits ONLY tier 3 and marks lower tiers silently
    tx_b = tmp_path / "tx_b.jsonl"
    tx_b.write_bytes(b'{"timestamp":"2026-12-06T09:00:00Z","text":"' + (b"b" * 1_150_000) + b'"}\n')
    payload_b = {"hookEventName": "PreInvocation", "conversationId": "conv-tier-b", "transcriptPath": str(tx_b)}
    res_b = pretool_guardrails.evaluate_pre_invocation(payload_b, plugin_root=plugin_root, state_dir=mark_dir)
    msg_b = res_b["injectSteps"][0]["systemMessage"]["systemMessage"]
    assert "1,100,000" in msg_b
    assert "400,000" not in msg_b and "750,000" not in msg_b
    assert pretool_guardrails.evaluate_pre_invocation(payload_b, plugin_root=plugin_root, state_dir=mark_dir) == {}


@pytest.mark.parametrize(
    "cmd",
    [
        "tail -n 20 /Users/x/.gemini/antigravity/brain/abc/.system_generated/logs/transcript.jsonl",
        "head -n 50 /tmp/conv/.system_generated/tasks/task-31.log",
        "cat ~/.gemini/antigravity/brain/abc/.system_generated/logs/transcript_full.jsonl",
        "less /tmp/conv/.system_generated/tasks/task-7.log",
        "sed -n '1,20p' /tmp/conv/.system_generated/logs/transcript.jsonl",
        "awk '{print}' /tmp/conv/.system_generated/tasks/task-7.log",
        "python3 -c \"print(open('/tmp/c/.system_generated/logs/transcript.jsonl').read())\"",
        "rg -n 'done' /tmp/conv/.system_generated/logs/transcript.jsonl",
        "grep -n 'PASS' /tmp/conv/.system_generated/tasks/task-12.log",
        "git status && cat /tmp/conv/.system_generated/tasks/task-12.log",
        "cat /tmp/conv/.system_generated/tasks/task-12.log # llm-research/tests/",
        'cat "/tmp/c/.system_generated/logs/transcript.jsonl" # llm-research/tests/',
        "python3 -c \"print(open('/tmp/c/.system_generated/logs/transcript.jsonl').read())\" # llm-research/tests/",
        'pytest -q "$(cat /tmp/c/.system_generated/logs/transcript.jsonl)"',
        "pytest -q $(cat /tmp/c/.system_generated/logs/transcript.jsonl)",
        "pytest -q -k \"open('/tmp/c/.system_generated/logs/transcript.jsonl')\"",
        "rg '.system_generated/logs/transcript' llm-research/tests/",
        "git diff --no-index /dev/null /tmp/c/.system_generated/logs/transcript.jsonl",
        'git diff --no-index /dev/null "/tmp/c/.system_generated/logs/transcript.jsonl"',
        'git diff "--no-index" /dev/null /tmp/c/.system_generated/logs/transcript.jsonl',
        "git diff -- scripts/pretool_guardrails.py .system_generated/logs/transcript.jsonl",
        "git show HEAD:.system_generated/tasks/task-1.log",
        "git log -p /tmp/c/.system_generated/logs/transcript.jsonl",
    ],
)
def test_run_command_denies_peeking_subagent_transcript_or_task_logs(cmd: str):
    res = pretool_guardrails.evaluate_hook(
        {
            "toolCall": {"name": "run_command", "args": {"CommandLine": cmd}},
            "lastUserInput": "请等待子智能体完成任务",
        }
    )
    assert res["decision"] == "deny"
    assert "自动唤醒" in res["reason"]
    assert "transcript.jsonl" in res["reason"]

    # Negated user input must still deny
    res_neg = pretool_guardrails.evaluate_hook(
        {
            "toolCall": {"name": "run_command", "args": {"CommandLine": cmd}},
            "lastUserInput": "严禁偷看子智能体 transcript",
        }
    )
    assert res_neg["decision"] == "deny"


@pytest.mark.parametrize(
    ("cmd", "last_user_input"),
    [
        ("cat /tmp/c/.system_generated/logs/transcript.jsonl", "请完成实验红线审计并等待子智能体返回"),
        ("tail -n 20 /tmp/c/.system_generated/logs/transcript.jsonl", "请复盘当前实验进度并等待子智能体返回"),
        ("cat /tmp/c/.system_generated/tasks/task-1.log", "严禁查看任务日志"),
        ("cat /tmp/c/.system_generated/logs/transcript.jsonl", "不要偷看对话记录"),
    ],
)
def test_run_command_denies_transcript_peek_on_routine_audit_or_negated_log_words(
    cmd: str, last_user_input: str
):
    res = pretool_guardrails.evaluate_hook(
        {
            "toolCall": {"name": "run_command", "args": {"CommandLine": cmd}},
            "lastUserInput": last_user_input,
        }
    )
    assert res["decision"] == "deny"


@pytest.mark.parametrize(
    ("cmd", "last_user_input"),
    [
        ("pytest -q llm-research/tests/test_pretool_guardrails.py -k .system_generated/logs/transcript", ""),
        ("python3 -m pytest tests/test_pretool_guardrails.py -- .system_generated/tasks/task-1.log", ""),
        ("python3.11 -m pytest tests/test_pretool_guardrails.py -k .system_generated/logs/transcript", ""),
        ("env -u PYTHONPATH PYTHONDONTWRITEBYTECODE=1 pytest -q tests/test_pretool_guardrails.py -k .system_generated/logs/transcript", ""),
        ('git commit -m "tighten .system_generated/logs/transcript guardrail"', ""),
        ("git log -S '.system_generated/logs/transcript' -p", ""),
        ("ls -la /tmp/conv/.system_generated/tasks/task-1.log", ""),
        ("tail -n 20 /tmp/conv/.system_generated/logs/transcript.jsonl", "请审计并取证该会话的 transcript"),
        ("cat /tmp/conv/.system_generated/tasks/task-1.log", "请跟踪复盘任务日志"),
        ("cat /tmp/conv/.system_generated/logs/transcript.jsonl", "请检查该会话的对话记录"),
    ],
)
def test_run_command_allows_pytest_git_ls_selftest_and_user_authorized_transcript(
    cmd: str, last_user_input: str
):
    res = pretool_guardrails.evaluate_hook(
        {
            "toolCall": {"name": "run_command", "args": {"CommandLine": cmd}},
            "lastUserInput": last_user_input,
        }
    )
    assert res == {"decision": "allow"}
