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
        # IsDaemon=True always allowed
        ({"IsDaemon": True, "CronExpression": "*/2 * * * *", "Prompt": "daemon poll"}, ""),
        # User explicitly asked for /schedule or alarm
        (
            {"DurationSeconds": 60, "Prompt": "check subagent progress"},
            "/schedule 60秒后查一下进度",
        ),
        (
            {"DurationSeconds": 120, "Prompt": "提醒子智能体进度"},
            "帮我设个闹钟，两分钟后提醒我",
        ),
        # GPU / Colab keepalive patterns
        ({"CronExpression": "*/25 * * * *", "Prompt": "检查远端会话"}, ""),
        ({"DurationSeconds": 300, "Prompt": "Colab keepalive check"}, ""),
        ({"DurationSeconds": 300, "Prompt": "GPU 保活巡检 PRE_EVICTION_DRAIN"}, ""),
        ({"CronExpression": "*/5 * * * *", "Prompt": "防掉线 防回收 uptime nvidia-smi"}, ""),
        ({"DurationSeconds": 180, "Prompt": "抢卡 eviction 监控"}, ""),
        # Unrelated timer / non-polling schedule
        ({"DurationSeconds": 300, "Prompt": "提醒用户喝水休息"}, ""),
        ({"CronExpression": "0 9 * * *", "Prompt": "每日早报汇总"}, ""),
    ],
)
def test_schedule_allows_keepalive_daemon_user_and_unrelated(
    args: dict[str, Any], last_user_input: str
):
    res = pretool_guardrails.evaluate_hook(
        {
            "toolCall": {"name": "schedule", "args": args},
            "lastUserInput": last_user_input,
        }
    )
    assert res == {"decision": "allow"}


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
