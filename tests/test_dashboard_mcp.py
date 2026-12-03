"""Tests for the v0.12.0 Research Cockpit Dashboard MCP backend (DP0-1..DP0-4, DP1-2..DP1-6)."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from dashboard.audit_runner import AuditValidationError, _append_audit_history, run_cpu_audit  # noqa: E402
from dashboard.collector import (  # noqa: E402
    ProjectRootError,
    collect_dashboard_data,
    ensure_within_root,
    format_dashboard_summary_lines,
    parse_anomaly_log_text,
    validate_project_root,
    workspace_hash,
)

SERVER_PATH = REPO_ROOT / "dashboard" / "server.py"
MCP_CONFIG_PATH = REPO_ROOT / "mcp_config.json"
HTML_ASSET_PATH = REPO_ROOT / "dashboard" / "assets" / "dashboard.html"


# ---------------------------------------------------------------------------
# Helpers for live stdio NDJSON subprocess interaction
# ---------------------------------------------------------------------------


def _rpc(proc: subprocess.Popen[str], req: dict[str, Any]) -> dict[str, Any]:
    assert proc.stdin is not None and proc.stdout is not None
    proc.stdin.write(json.dumps(req, ensure_ascii=False) + "\n")
    proc.stdin.flush()
    line = proc.stdout.readline()
    assert line, f"EOF waiting for response to {req}"
    return json.loads(line)


def _send_raw(proc: subprocess.Popen[str], raw_line: str) -> None:
    assert proc.stdin is not None
    proc.stdin.write(raw_line + "\n")
    proc.stdin.flush()


def _start_server(tmp_path: Path, *, html_path: Path | None = None) -> subprocess.Popen[str]:
    data_dir = tmp_path / "plugin_data"
    env = {
        **os.environ,
        "PYTHONDONTWRITEBYTECODE": "1",
        "PLUGIN_DATA": str(data_dir),
    }
    if html_path is not None:
        env["LLM_RESEARCH_DASHBOARD_HTML"] = str(html_path)
    return subprocess.Popen(
        [sys.executable, "-u", str(SERVER_PATH), "--data-dir", str(data_dir)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        env=env,
    )


# ---------------------------------------------------------------------------
# Group 1: Live subprocess server.py stdio NDJSON handshake & protocol
# ---------------------------------------------------------------------------


def test_mcp_config_and_live_stdio_ndjson_handshake(tmp_path: Path):
    cfg = json.loads(MCP_CONFIG_PATH.read_text(encoding="utf-8"))
    assert cfg == {
        "mcpServers": {
            "dashboard": {
                "command": "python3",
                "args": ["-u", "-B", "${PLUGIN_ROOT}/dashboard/server.py", "--data-dir", "${PLUGIN_DATA}"],
            }
        }
    }

    fallback_html = tmp_path / "stub_dashboard.html"
    fallback_html.write_text("<!doctype html><html><body><div>科研看板</div></body></html>", encoding="utf-8")

    proc = _start_server(tmp_path, html_path=fallback_html)
    try:
        # 1. initialize
        init_res = _rpc(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"protocolVersion": "2025-03-26", "capabilities": {}},
            },
        )
        assert init_res["id"] == 1
        assert init_res["result"]["protocolVersion"] == "2025-03-26"
        assert init_res["result"]["capabilities"] == {"tools": {}, "resources": {}}
        assert init_res["result"]["serverInfo"]["name"] == "llm-research-dashboard"

        # 2. notifications/initialized -> MUST be silent (no response on stdout)
        _send_raw(proc, json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}))

        # 3. ping -> {} (also proves notifications/initialized produced no prior line)
        ping_res = _rpc(proc, {"jsonrpc": "2.0", "id": 2, "method": "ping"})
        assert ping_res == {"jsonrpc": "2.0", "id": 2, "result": {}}

        # 4. Parse error -32700
        _send_raw(proc, "{broken json")
        assert proc.stdout is not None
        err_parse = json.loads(proc.stdout.readline())
        assert err_parse["error"]["code"] == -32700

        # 5. Invalid request -32600 & unknown method -32601 & invalid params -32602
        err_inv = _rpc(proc, {"jsonrpc": "1.0", "id": 3, "method": "ping"})
        assert err_inv["error"]["code"] == -32600

        err_unk = _rpc(proc, {"jsonrpc": "2.0", "id": 4, "method": "no/suchMethod"})
        assert err_unk["error"]["code"] == -32601

        err_params = _rpc(proc, {"jsonrpc": "2.0", "id": 5, "method": "resources/read", "params": {}})
        assert err_params["error"]["code"] == -32602

        err_uri = _rpc(
            proc,
            {"jsonrpc": "2.0", "id": 6, "method": "resources/read", "params": {"uri": "ui://llm-research/missing.html"}},
        )
        assert err_uri["error"]["code"] == -32601

        err_tool = _rpc(
            proc,
            {"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "no_such_tool", "arguments": {}}},
        )
        assert err_tool["error"]["code"] == -32601

        # 6. resources/list & resources/read
        rlist = _rpc(proc, {"jsonrpc": "2.0", "id": 8, "method": "resources/list"})
        res_item = rlist["result"]["resources"][0]
        assert res_item["uri"] == "ui://llm-research/dashboard.html"
        assert res_item["mimeType"] == "text/html;profile=mcp-app"
        assert res_item["_meta"] == {"ui": {"prefersBorder": False}}

        rread = _rpc(
            proc,
            {"jsonrpc": "2.0", "id": 9, "method": "resources/read", "params": {"uri": "ui://llm-research/dashboard.html"}},
        )
        content0 = rread["result"]["contents"][0]
        assert content0["mimeType"] == "text/html;profile=mcp-app"
        assert "科研看板" in content0["text"]
        assert content0["_meta"] == {"ui": {"prefersBorder": False}}

        # 7. tools/list
        tlist = _rpc(proc, {"jsonrpc": "2.0", "id": 10, "method": "tools/list"})
        tools = {t["name"]: t for t in tlist["result"]["tools"]}
        assert set(tools) == {"open_research_dashboard", "app_get_dashboard_details", "app_run_cpu_audit"}
        assert tools["open_research_dashboard"]["title"] == "科研看板"
        assert tools["open_research_dashboard"]["_meta"]["com.google.antigravity/ui"]["entrypoints"][0]["type"] == "aux_pane"
        assert tools["app_get_dashboard_details"]["_meta"] == {"ui": {"visibility": ["app"]}}
        assert tools["app_run_cpu_audit"]["_meta"] == {"ui": {"visibility": ["app"]}}

        # 8. Live tools/call for open_research_dashboard, app_run_cpu_audit (RC=1), and app_get_dashboard_details
        ws = tmp_path / "live_ws"
        ws.mkdir()
        (ws / "bad.jsonl").write_text('{"id":"1","question":"q","answer":"A"}\n{"id":"1","question":"q2","answer":"B"}\n', encoding="utf-8")

        open_res = _rpc(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 11,
                "method": "tools/call",
                "params": {"name": "open_research_dashboard", "arguments": {"project_root": str(ws), "tab": "audits"}},
            },
        )
        assert open_res["result"].get("isError") is not True
        assert open_res["result"]["structuredContent"]["bound"] is True
        assert len(open_res["result"]["content"][0]["text"].splitlines()) == 3
        assert len(json.dumps(open_res["result"]["structuredContent"], ensure_ascii=False).encode("utf-8")) < 64 * 1024

        run_res = _rpc(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 12,
                "method": "tools/call",
                "params": {
                    "name": "app_run_cpu_audit",
                    "arguments": {"project_root": str(ws), "auditor": "audit_dataset", "target_args": {"input": "bad.jsonl"}},
                },
            },
        )
        assert run_res["result"].get("isError") is not True
        assert run_res["result"]["structuredContent"]["ok"] is True
        assert run_res["result"]["structuredContent"]["returncode"] == 1

        det_res = _rpc(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 13,
                "method": "tools/call",
                "params": {"name": "app_get_dashboard_details", "arguments": {"project_root": str(ws), "tab": "audits"}},
            },
        )
        assert det_res["result"].get("isError") is not True
        assert "audit_dataset" in det_res["result"]["structuredContent"]["details"]["audit_reports"]

        # Close stdin cleanly and ensure exit 0
        assert proc.stdin is not None
        proc.stdin.close()
        remaining = proc.stdout.read()
        rc = proc.wait(timeout=5)
        assert rc == 0
        for extra_line in remaining.splitlines():
            if extra_line.strip():
                json.loads(extra_line)
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)


# ---------------------------------------------------------------------------
# Group 2: Unbound cold start, Root Blacklist, Containment, Symlink & Sensitive Files
# ---------------------------------------------------------------------------


def test_unbound_cold_start_and_root_blacklist_via_mcp(tmp_path: Path):
    fallback_html = tmp_path / "stub.html"
    fallback_html.write_text("<html></html>", encoding="utf-8")
    proc = _start_server(tmp_path, html_path=fallback_html)
    try:
        _rpc(proc, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        _send_raw(proc, json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}))

        # Empty {} cold start MUST return bound=False without scanning $HOME or plugin dir
        cold = _rpc(
            proc,
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "open_research_dashboard", "arguments": {}}},
        )
        sc = cold["result"]["structuredContent"]
        assert sc["bound"] is False
        assert sc["project_root"] is None
        assert "未绑定科研工作区" in sc["message"]
        assert all(s["status"] == "pending" for s in sc["cards"]["stage"]["stages_summary"])
        assert sc["cards"]["stage"]["milestones_total"] == 12
        assert sc["cards"]["stage"]["milestones_done"] == 0
        assert sc["cards"]["stage"]["open_redlines"] == 0
        assert [s["id"] for s in sc["cards"]["stage"]["steps"]] == [
            "1_novelty",
            "2_experiment",
            "3_writing",
            "4_review",
        ]
        assert sum(len(s["milestones"]) for s in sc["cards"]["stage"]["steps"]) == 12
        assert all(m["status"] == "pending" for s in sc["cards"]["stage"]["steps"] for m in s["milestones"])

        # Reject /, $HOME, /etc, ~/.ssh, /var, /private
        for bad_root in ("/", str(Path.home()), "/etc", str(Path.home() / ".ssh"), "/var", "/private"):
            res = _rpc(
                proc,
                {
                    "jsonrpc": "2.0",
                    "id": 100,
                    "method": "tools/call",
                    "params": {"name": "open_research_dashboard", "arguments": {"project_root": bad_root}},
                },
            )
            assert res["result"].get("isError") is True, f"Expected blacklist rejection for {bad_root}"
    finally:
        if proc.stdin and not proc.stdin.closed:
            proc.stdin.close()
        proc.wait(timeout=5)


def test_sibling_prefix_symlink_and_sensitive_file_isolation(tmp_path: Path):
    proj = tmp_path / "proj"
    proj_evil = tmp_path / "proj_evil"
    proj.mkdir()
    proj_evil.mkdir()
    (proj_evil / "evil_secret.txt").write_text("CANARY_EVIL_SIBLING", encoding="utf-8")

    # Sibling prefix attack MUST be blocked
    with pytest.raises(ProjectRootError):
        ensure_within_root(str(proj_evil / "evil_secret.txt"), proj.resolve())
    with pytest.raises(ProjectRootError):
        ensure_within_root("../proj_evil/evil_secret.txt", proj.resolve())

    # Symlink escape MUST be blocked and skipped during collection
    escape_link = proj / "escape.md"
    escape_link.symlink_to(proj_evil / "evil_secret.txt")
    with pytest.raises(ProjectRootError):
        ensure_within_root("escape.md", proj.resolve())

    # Sensitive files & ignored directories MUST be skipped and never read
    (proj / ".env").write_text("CANARY_SENSITIVE_ENV=1\n[AUTHOR_INPUT_NEEDED: leak]", encoding="utf-8")
    (proj / ".env.prod").write_text("CANARY_SENSITIVE_ENV_PROD=1", encoding="utf-8")
    (proj / "priv.key").write_text("CANARY_PRIVATE_KEY", encoding="utf-8")
    (proj / "ca.pem").write_text("CANARY_PEM", encoding="utf-8")
    (proj / "my_secret.md").write_text("[AUTHOR_INPUT_NEEDED: CANARY_SECRET_MD]", encoding="utf-8")
    (proj / "api_token.md").write_text("[AUTHOR_INPUT_NEEDED: CANARY_TOKEN_MD]", encoding="utf-8")
    (proj / "credentials.md").write_text("[AUTHOR_INPUT_NEEDED: CANARY_CRED_MD]", encoding="utf-8")
    (proj / "colab_ultra.json").write_text('{"secret": "CANARY_COLAB_JSON"}', encoding="utf-8")
    for dname in (".git", ".venv", "node_modules"):
        d = proj / dname
        d.mkdir()
        (d / "draft.md").write_text("[AUTHOR_INPUT_NEEDED: CANARY_IGNORED_DIR]", encoding="utf-8")

    # Legitimate draft with AUTHOR_INPUT_NEEDED & Evidence needed
    (proj / "manuscript.tex").write_text(
        "\\section{Intro}\n[AUTHOR_INPUT_NEEDED: fill grant ID]\n[Evidence needed: add baseline]\n",
        encoding="utf-8",
    )

    data_dir = tmp_path / "data"
    res = collect_dashboard_data(project_root=str(proj), data_dir=data_dir)
    serialized = json.dumps(res, ensure_ascii=False)
    for canary in (
        "CANARY_EVIL_SIBLING",
        "CANARY_SENSITIVE_ENV",
        "CANARY_PRIVATE_KEY",
        "CANARY_PEM",
        "CANARY_SECRET_MD",
        "CANARY_TOKEN_MD",
        "CANARY_CRED_MD",
        "CANARY_COLAB_JSON",
        "CANARY_IGNORED_DIR",
    ):
        assert canary not in serialized

    assert res["snapshot"]["cards"]["audits"]["author_needed_count"] == 2
    # Stage 3 (.tex) active; stages 1, 2, 4 pending (never guessed)
    stages = {s["id"]: s["status"] for s in res["details"]["stages"]}
    assert stages == {
        "stage_1_novelty": "pending",
        "stage_2_experiments": "pending",
        "stage_3_writing": "active",
        "stage_4_review": "pending",
    }

    # Registered in projects.json -> subsequent unbound call binds to registered project
    assert (data_dir / "projects.json").is_file()
    res2 = collect_dashboard_data(data_dir=data_dir)
    assert res2["snapshot"]["bound"] is True
    assert res2["snapshot"]["project_root"] == str(proj.resolve())


# ---------------------------------------------------------------------------
# Group 3: Holdout Zero-Leak Canary + Precompute Line-Count-Only
# ---------------------------------------------------------------------------


def test_holdout_zero_leak_canary_and_precompute(tmp_path: Path):
    proj = tmp_path / "research_ws"
    proj.mkdir()

    # Holdout files containing secret gold canary strings
    holdout_file = proj / "holdout.jsonl"
    holdout_file.write_text(
        json.dumps({"id": "h1", "question": "CANARY_SECRET_GOLD_42", "answer": "CANARY_ANSWER_99"}) + "\n",
        encoding="utf-8",
    )
    blind_file = proj / "blind_test_v2.jsonl"
    blind_file.write_text('{"id":"b1","answer":"CANARY_BLIND_SECRET"}\n', encoding="utf-8")

    # Sealed split with non-holdout filename recorded in ledger
    sealed_split = proj / "my_sealed_eval.jsonl"
    sealed_split.write_text('{"id":"s1","answer":"CANARY_SEALED_SPLIT_77"}\n', encoding="utf-8")

    ledger_dir = proj / ".research"
    ledger_dir.mkdir()
    ledger = ledger_dir / "holdout_access.jsonl"
    ledger.write_text(
        json.dumps(
            {
                "dataset_sha256": "a" * 64,
                "split": "my_sealed_eval",
                "run_kind": "confirm",
                "timestamp": "2026-12-03T10:00:00+00:00",
                "note": "final confirmatory ledger entry",
            }
        )
        + "\n",
        encoding="utf-8",
    )

    # Precompute artifact + manifest (must count lines without reading/returning JSON body text!)
    pc_dir = proj / "precompute" / "qwen3"
    pc_dir.mkdir(parents=True)
    raw_gen = pc_dir / "raw_generations.jsonl"
    raw_gen.write_text(
        '{"item_id":"1","prompt":"CANARY_PC_PROMPT","text":"CANARY_PC_GEN"}\n'
        '{"item_id":"2","prompt":"CANARY_PC_PROMPT_2","text":"CANARY_PC_GEN_2"}\n',
        encoding="utf-8",
    )
    (pc_dir / "manifest.json").write_text(
        json.dumps(
            {
                "entries": [
                    {
                        "arm": "qwen3-ours",
                        "shard": "dev_0",
                        "artifact_path": "precompute/qwen3/raw_generations.jsonl",
                        "input_fingerprint": "f" * 64,
                        "expected_fingerprint": "f" * 64,
                    },
                    {
                        "arm": "qwen3-stale",
                        "shard": "dev_1",
                        "artifact_path": "precompute/qwen3/raw_generations.jsonl",
                        "input_fingerprint": "1" * 64,
                        "expected_fingerprint": "2" * 64,
                    },
                ]
            }
        ),
        encoding="utf-8",
    )

    data_dir = tmp_path / "plugin_data"
    collected = collect_dashboard_data(project_root=str(proj), data_dir=data_dir)
    dumped = json.dumps(collected, ensure_ascii=False)

    for canary in (
        "CANARY_SECRET_GOLD_42",
        "CANARY_ANSWER_99",
        "CANARY_BLIND_SECRET",
        "CANARY_SEALED_SPLIT_77",
        "CANARY_PC_PROMPT",
        "CANARY_PC_GEN",
    ):
        assert canary not in dumped

    assert collected["snapshot"]["cards"]["audits"]["holdout_status"] == "CLEAN"
    pc_card = collected["snapshot"]["cards"]["precompute"]
    assert pc_card["reusable_count"] == 1
    assert pc_card["invalidated_count"] == 1
    assert pc_card["locked_count"] >= 3  # holdout.jsonl, blind_test_v2.jsonl, my_sealed_eval.jsonl

    reusable_entry = next(e for e in collected["details"]["precompute_entries"] if e["arm"] == "qwen3-ours")
    assert reusable_entry["line_count"] == 2
    assert reusable_entry["size_bytes"] == raw_gen.stat().st_size

    # audit_runner MUST block --input on holdout.jsonl and sealed split my_sealed_eval.jsonl
    with pytest.raises(AuditValidationError, match="Holdout"):
        run_cpu_audit(
            project_root=str(proj),
            auditor="audit_dataset",
            target_args={"input": "holdout.jsonl"},
            data_dir=data_dir,
        )
    with pytest.raises(AuditValidationError, match="Holdout"):
        run_cpu_audit(
            project_root=str(proj),
            auditor="audit_dataset",
            target_args={"input": "my_sealed_eval.jsonl"},
            data_dir=data_dir,
        )

    # Read-only --check-holdout IS allowed on ledger
    chk = run_cpu_audit(
        project_root=str(proj),
        auditor="audit_dataset",
        target_args={"check-holdout": True, "dataset-sha256": "a" * 64},
        data_dir=data_dir,
    )
    assert chk["ok"] is True
    assert chk["returncode"] == 0
    assert chk["report"]["holdout"]["status"] == "CLEAN"


# ---------------------------------------------------------------------------
# Group 4: audit_runner Whitelists, Hard Bans, RC=1 Handling & Atomic Cache
# ---------------------------------------------------------------------------


def test_audit_runner_hard_bans_and_rc1_atomic_cache(tmp_path: Path):
    proj = tmp_path / "ws"
    proj.mkdir()
    data_dir = tmp_path / "pdata"

    outside_tex = tmp_path / "outside_secret.tex"
    outside_tex.write_text("SECRET_TEX", encoding="utf-8")

    # Minimal valid files inside proj
    (proj / "dev.jsonl").write_text('{"id":"1","question":"q1","answer":"A"}\n', encoding="utf-8")
    (proj / "metrics.json").write_text('{"acc": 81.2}', encoding="utf-8")
    (proj / "main.tex").write_text("\\section{Results}\nAccuracy is 81.2.\n\\cite{smith2024}\n", encoding="utf-8")
    (proj / "refs.bib").write_text(
        "@article{smith2024,\n  title={Demo},\n  author={Smith},\n  year={2024},\n  doi={10.1000/demo}\n}\n",
        encoding="utf-8",
    )
    (proj / "bad_include.tex").write_text("\\input{../outside_secret.tex}\n", encoding="utf-8")
    (proj / "abs_include.tex").write_text("\\include{/etc/passwd}\n", encoding="utf-8")

    # 1. Hard bans
    with pytest.raises(AuditValidationError, match="write-macros"):
        run_cpu_audit(
            project_root=str(proj),
            auditor="audit_paper",
            subcommand="tex-sync",
            target_args={"metrics": "metrics.json", "tex-files": ["main.tex"], "write-macros": "numbers.tex"},
            data_dir=data_dir,
        )

    with pytest.raises(AuditValidationError, match="record-holdout"):
        run_cpu_audit(
            project_root=str(proj),
            auditor="audit_dataset",
            target_args={"record-holdout": True, "dataset-sha256": "b" * 64, "split": "test"},
            data_dir=data_dir,
        )

    with pytest.raises(AuditValidationError, match="offline-fixture"):
        run_cpu_audit(
            project_root=str(proj),
            auditor="audit_paper",
            subcommand="bib-check",
            target_args={"bib": "refs.bib", "tex-files": ["main.tex"], "verify-doi": True},
            data_dir=data_dir,
        )

    with pytest.raises(AuditValidationError, match="20000"):
        run_cpu_audit(
            project_root=str(proj),
            auditor="audit_stats",
            subcommand="null-check",
            target_args={"diffs": [0.1, 0.2], "draws": 99999},
            data_dir=data_dir,
        )

    with pytest.raises(AuditValidationError, match="20000"):
        run_cpu_audit(
            project_root=str(proj),
            auditor="audit_stats",
            subcommand="cluster-bootstrap",
            target_args={"input": "dev.jsonl", "treatment": "a", "control": "b", "n-boot": 99999},
            data_dir=data_dir,
        )

    # Anti-flag-injection & unknown keys
    with pytest.raises(AuditValidationError, match="参数注入"):
        run_cpu_audit(
            project_root=str(proj),
            auditor="audit_dataset",
            target_args={"input": "dev.jsonl", "id-field": "-x"},
            data_dir=data_dir,
        )
    with pytest.raises(AuditValidationError, match="不允许的参数"):
        run_cpu_audit(
            project_root=str(proj),
            auditor="audit_paper_card",
            target_args={"note": "card.md", "mode": "source-limited", "bogus": "1"},
            data_dir=data_dir,
        )

    # Out-of-root \input / \include pre-scan
    with pytest.raises(AuditValidationError, match="越界"):
        run_cpu_audit(
            project_root=str(proj),
            auditor="audit_paper",
            subcommand="tex-sync",
            target_args={"tex-files": ["bad_include.tex"]},
            data_dir=data_dir,
        )
    with pytest.raises(AuditValidationError, match="越界"):
        run_cpu_audit(
            project_root=str(proj),
            auditor="audit_rebuttal",
            target_args={"response": "abs_include.tex", "manuscript": "main.tex"},
            data_dir=data_dir,
        )

    # 2. RC=1 is a valid completed audit finding violations & caches atomically
    bad_ds = proj / "dev_bad.jsonl"
    bad_ds.write_text(
        '{"id":"1","question":"q1","answer":"A","difficulty":"easy"}\n'
        '{"id":"1","question":"q2","answer":"B","difficulty":"easy"}\n',
        encoding="utf-8",
    )
    res_rc1 = run_cpu_audit(
        project_root=str(proj),
        auditor="audit_dataset",
        target_args={"input": "dev_bad.jsonl"},
        data_dir=data_dir,
    )
    assert res_rc1["ok"] is True
    assert res_rc1["returncode"] == 1
    assert res_rc1["report"]["passed"] is False
    assert res_rc1["report"]["single"]["n_duplicate_id_rows"] == 1

    cache_file = data_dir / "projects" / workspace_hash(proj.resolve()) / "audits" / "audit_dataset.json"
    assert cache_file.is_file()
    cached_json = json.loads(cache_file.read_text(encoding="utf-8"))
    assert cached_json["returncode"] == 1
    assert cached_json["ok"] is True

    # 3. RC=0 statistical run + offline DOI bib-check
    res_stats = run_cpu_audit(
        project_root=str(proj),
        auditor="audit_stats",
        subcommand="mcnemar",
        target_args={"b01": 18, "b10": 3, "require-significant": True},
        data_dir=data_dir,
    )
    assert res_stats["ok"] is True
    assert res_stats["returncode"] == 0
    assert res_stats["report"]["significant"] is True

    fixture = proj / "doi_fixture.json"
    fixture.write_text(
        json.dumps({"10.1000/demo": {"title": ["Demo"], "author": [{"family": "Smith"}], "issued": {"date-parts": [[2024]]}}}),
        encoding="utf-8",
    )
    res_bib = run_cpu_audit(
        project_root=str(proj),
        auditor="audit_paper",
        subcommand="bib-check",
        target_args={"bib": "refs.bib", "tex-files": ["main.tex"], "verify-doi": True, "offline-fixture": "doi_fixture.json"},
        data_dir=data_dir,
    )
    assert res_bib["ok"] is True
    assert res_bib["returncode"] == 0
    assert res_bib["report"]["passed"] is True

    # Dashboard snapshot reflects cached audit reports & redline grid
    snap = collect_dashboard_data(project_root=str(proj), data_dir=data_dir)["snapshot"]
    assert snap["cards"]["audits"]["total_reports"] == 3
    grid = {cell["key"]: cell for cell in snap["matrix"]["redline_grid"]}
    assert grid["data_isolation"]["status"] == "fail"
    assert grid["stats_power"]["status"] == "pass"
    assert grid["bib_doi"]["status"] == "pass"


# ---------------------------------------------------------------------------
# Group 5: Dual anomaly_log.md format parsing
# ---------------------------------------------------------------------------


def test_dual_anomaly_log_parser(tmp_path: Path):
    proj = tmp_path / "anomaly_ws"
    proj.mkdir()
    anomaly_md = proj / "anomaly_log.md"
    anomaly_md.write_text(
        """# Anomaly Log

---
date: 2026-12-01
related_exp: EXP-20261201-001
anomaly_type: 显存或算力异常
severity: 高
status: 已处理
---

## 描述
A100-80GB 在 batch_size=64 下发生 OOM。

## 影响
本轮 smoke 产物不可复用。

## 处理
将 batch_size 减半为 32 并隔离旧输出。

## 备注
已复测通过。

[ANOMALY LOG]
- timestamp: `2026-12-02 15:30`
- step_or_arm: `smoke / qwen3-8b-ours`
- symptom: `truncation rate spiked to 22%`
- vram_or_exit_code: `94.2/96 GiB, exit=137`
- suspected_cause: `max_tokens=512 too short for CoT`
- action_taken: `quarantined outputs and raised max_tokens`
- invalidated_outputs: `runs/smoke_v1/`
""",
        encoding="utf-8",
    )

    parsed = parse_anomaly_log_text(anomaly_md.read_text(encoding="utf-8"), "anomaly_log.md")
    assert len(parsed) == 2
    assert parsed[0]["format"] == "yaml"
    assert parsed[0]["step_or_arm"] == "EXP-20261201-001"
    assert parsed[0]["severity"] == "高"
    assert "OOM" in parsed[0]["symptom"]

    assert parsed[1]["format"] == "anomaly_log_block"
    assert parsed[1]["timestamp"] == "2026-12-02 15:30"
    assert parsed[1]["step_or_arm"] == "smoke / qwen3-8b-ours"
    assert parsed[1]["vram_or_exit_code"] == "94.2/96 GiB, exit=137"
    assert parsed[1]["invalidated_outputs"] == "runs/smoke_v1/"

    collected = collect_dashboard_data(project_root=str(proj), data_dir=tmp_path / "pdata")
    assert collected["snapshot"]["anomalies_count"] == 2
    assert len(collected["details"]["anomalies"]) == 2


# ---------------------------------------------------------------------------
# Group 6: 4-Stage + 12-Milestone Deliverable Gates
# ---------------------------------------------------------------------------

EXPECTED_STAGE_MILESTONES = {
    "1_novelty": ["novelty_plan", "paper_cards", "anomaly_ready"],
    "2_experiment": ["dataset_clean", "holdout_sealed", "precompute_fp", "stats_power"],
    "3_writing": ["tex_manuscript", "bib_consistency", "claim_hygiene"],
    "4_review": ["mock_review", "rebuttal_pkg"],
}


def test_four_stage_twelve_milestone_gates(tmp_path: Path):
    data_dir = tmp_path / "pdata"

    # 1. Empty workspace -> all 12 milestones MUST stay honest "pending"
    empty_ws = tmp_path / "empty_ws"
    empty_ws.mkdir()
    empty_res = collect_dashboard_data(project_root=str(empty_ws), tab="stages", data_dir=data_dir)
    empty_stage_card = empty_res["snapshot"]["cards"]["stage"]
    assert empty_stage_card["milestones_total"] == 12
    assert empty_stage_card["milestones_done"] == 0
    assert empty_stage_card["open_redlines"] == 0
    assert empty_stage_card["trend"] == [0, 0, 0, 0]
    assert len(empty_stage_card["steps"]) == 4

    got_ids = {s["id"]: [m["id"] for m in s["milestones"]] for s in empty_stage_card["steps"]}
    assert got_ids == EXPECTED_STAGE_MILESTONES
    assert all(m["status"] == "pending" for s in empty_stage_card["steps"] for m in s["milestones"])
    assert [len(s["milestones"]) for s in empty_res["details"]["stages"]] == [3, 4, 3, 2]
    assert all(m["status"] == "pending" for s in empty_res["details"]["stages"] for m in s["milestones"])

    # 2. Populated workspace -> milestones transition honestly based on real files & cached audits
    pop_ws = tmp_path / "pop_ws"
    pop_ws.mkdir()
    (pop_ws / "research_plan.md").write_text("# Plan\n", encoding="utf-8")
    (pop_ws / "anomaly_log.md").write_text("# Anomaly Log\n", encoding="utf-8")
    (pop_ws / "paper_card_smith2024.md").write_text("# Card\n", encoding="utf-8")
    (pop_ws / "dev.jsonl").write_text(
        '{"id":"1","question":"q1","answer":"A"}\n{"id":"2","question":"q2","answer":"B"}\n',
        encoding="utf-8",
    )
    (pop_ws / "holdout.jsonl").write_text('{"id":"h1","answer":"CANARY_HOLDOUT_DO_NOT_READ"}\n', encoding="utf-8")

    ledger_dir = pop_ws / ".research"
    ledger_dir.mkdir()
    (ledger_dir / "holdout_access.jsonl").write_text(
        json.dumps(
            {
                "dataset_sha256": "c" * 64,
                "split": "holdout",
                "run_kind": "confirm",
                "timestamp": "2026-12-03T12:00:00+00:00",
                "note": "sealed confirm ledger",
            }
        )
        + "\n",
        encoding="utf-8",
    )

    pc_dir = pop_ws / "precompute" / "arm1"
    pc_dir.mkdir(parents=True)
    (pc_dir / "raw_generations.jsonl").write_text('{"id":"1","text":"ok"}\n', encoding="utf-8")
    (pc_dir / "manifest.json").write_text(
        json.dumps(
            {
                "entries": [
                    {
                        "arm": "arm1",
                        "shard": "dev_0",
                        "artifact_path": "precompute/arm1/raw_generations.jsonl",
                        "input_fingerprint": "d" * 64,
                        "expected_fingerprint": "d" * 64,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    (pop_ws / "main.tex").write_text("\\section{Intro}\n[AUTHOR_INPUT_NEEDED: cite repo]\n", encoding="utf-8")
    (pop_ws / "mock_review_1.md").write_text("# Review 1\n", encoding="utf-8")
    (pop_ws / "rebuttal.tex").write_text("\\section{Response}\n", encoding="utf-8")

    # Run real CPU audits for dataset & stats so they cache cleanly
    ds_run = run_cpu_audit(
        project_root=str(pop_ws),
        auditor="audit_dataset",
        target_args={"input": "dev.jsonl"},
        data_dir=data_dir,
    )
    assert ds_run["returncode"] == 0
    stats_run = run_cpu_audit(
        project_root=str(pop_ws),
        auditor="audit_stats",
        subcommand="mcnemar",
        target_args={"b01": 18, "b10": 3, "require-significant": True},
        data_dir=data_dir,
    )
    assert stats_run["returncode"] == 0

    # Cache pass reports for audit_paper_card, audit_paper, audit_rebuttal
    audits_cache = data_dir / "projects" / workspace_hash(pop_ws.resolve()) / "audits"
    for name in ("audit_paper_card", "audit_paper", "audit_rebuttal"):
        (audits_cache / f"{name}.json").write_text(
            json.dumps({"ok": True, "returncode": 0, "report": {"passed": True, "violations": [], "warnings": []}}),
            encoding="utf-8",
        )

    pop_res = collect_dashboard_data(project_root=str(pop_ws), tab="stages", data_dir=data_dir)
    dumped = json.dumps(pop_res, ensure_ascii=False, allow_nan=False)
    assert "CANARY_HOLDOUT_DO_NOT_READ" not in dumped
    assert len(json.dumps(pop_res["snapshot"], ensure_ascii=False, allow_nan=False).encode("utf-8")) < 64 * 1024

    ms_by_id = {
        m["id"]: m
        for s in pop_res["snapshot"]["cards"]["stage"]["steps"]
        for m in s["milestones"]
    }
    assert ms_by_id["novelty_plan"]["status"] == "done"
    assert ms_by_id["paper_cards"]["status"] == "done"
    assert ms_by_id["anomaly_ready"]["status"] == "done"
    assert ms_by_id["dataset_clean"]["status"] == "done"
    assert ms_by_id["holdout_sealed"]["status"] == "done"
    assert ms_by_id["precompute_fp"]["status"] == "done"
    assert ms_by_id["stats_power"]["status"] == "done"
    assert ms_by_id["tex_manuscript"]["status"] == "done"
    assert ms_by_id["bib_consistency"]["status"] == "done"
    assert ms_by_id["claim_hygiene"]["status"] == "warn"
    assert ms_by_id["mock_review"]["status"] == "done"
    assert ms_by_id["rebuttal_pkg"]["status"] == "done"
    assert pop_res["snapshot"]["cards"]["stage"]["milestones_done"] == 11

    # Remove AUTHOR_INPUT_NEEDED -> claim_hygiene transitions to "done" (12/12)
    (pop_ws / "main.tex").write_text("\\section{Intro}\nClean claim.\n", encoding="utf-8")
    pop_res2 = collect_dashboard_data(project_root=str(pop_ws), tab="stages", data_dir=data_dir)
    assert pop_res2["snapshot"]["cards"]["stage"]["milestones_done"] == 12

    # Details["stages"] mirrors milestones cleanly
    det_ms = {m["id"]: m["status"] for s in pop_res2["details"]["stages"] for m in s["milestones"]}
    assert len(det_ms) == 12 and all(v == "done" for v in det_ms.values())

    # Contamination + stale precompute -> fail states and open_redlines > 0
    (ledger_dir / "holdout_access.jsonl").write_text(
        json.dumps({"dataset_sha256": "c" * 64, "split": "holdout", "run_kind": "explore"})
        + "\n"
        + json.dumps({"dataset_sha256": "c" * 64, "split": "holdout", "run_kind": "confirm"})
        + "\n",
        encoding="utf-8",
    )
    (pc_dir / "manifest.json").write_text(
        json.dumps(
            {
                "entries": [
                    {
                        "arm": "arm1",
                        "shard": "dev_0",
                        "artifact_path": "precompute/arm1/raw_generations.jsonl",
                        "input_fingerprint": "1" * 64,
                        "expected_fingerprint": "2" * 64,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    fail_res = collect_dashboard_data(project_root=str(pop_ws), tab="stages", data_dir=data_dir)
    fail_ms = {m["id"]: m["status"] for s in fail_res["details"]["stages"] for m in s["milestones"]}
    assert fail_ms["holdout_sealed"] == "fail"
    assert fail_ms["precompute_fp"] == "fail"
    assert fail_res["snapshot"]["cards"]["stage"]["open_redlines"] >= 1


# ---------------------------------------------------------------------------
# Group 7: Frontend bundle static safety check (conditional if built)
# ---------------------------------------------------------------------------

ALLOWED_BUNDLE_URL_RE = re.compile(
    r"^("
    r"http://www\.w3\.org/2000/svg"
    r"|https?://json-schema\.org/[^\s\"'<>`\\)]+"
    r"|https://github\.com/cfworker(?:/[^\s\"'<>`\\)]*)?"
    r"|https://\*\.example\.com"
    r"|http://\[\$\{[a-zA-Z_$][a-zA-Z0-9_$]*\}\]"
    r")$"
)


def test_frontend_bundle_static_safety_when_present():
    assert list(REPO_ROOT.rglob("node_modules")) == [], "node_modules must never be left inside repo"
    if not HTML_ASSET_PATH.is_file():
        pytest.skip("dashboard/assets/dashboard.html not yet generated by Step 1 Frontend")
    raw = HTML_ASSET_PATH.read_bytes()
    assert len(raw) < 750 * 1024, f"dashboard.html exceeds 750 KB: {len(raw)} bytes"
    text = raw.decode("utf-8")
    low = text.lower()

    assert "<form" not in low
    assert "innerhtml" not in low
    assert not re.search(r"<script\b[^>]*\bsrc\s*=", text, re.IGNORECASE)
    assert not re.search(r"<link\b[^>]*\bhref\s*=", text, re.IGNORECASE)
    assert not re.search(r"\bfetch\s*\(", text)
    assert "xmlhttprequest" not in low
    assert not re.search(
        r"\bnew\s+WebSocket\b|\bWebSocket\s*\(|\b(?:window|globalThis|self)\.WebSocket\b",
        text,
    )
    # Only the bundled Zod CSP schema doc string "(fetch/XHR/WebSocket)" may mention WebSocket
    without_csp_doc = text.replace("Origins for network requests (fetch/XHR/WebSocket)", "")
    assert "websocket" not in without_csp_doc.lower()

    urls = re.findall(r"https?://[^\s\"'<>`\\)]+", text)
    unexpected = [u for u in urls if not ALLOWED_BUNDLE_URL_RE.match(u)]
    assert not unexpected, f"Unexpected external URLs in bundle: {unexpected}"


# ---------------------------------------------------------------------------
# Group 8: V12 Security & Functionality Regression Tests (V12-01..V12-07)
# ---------------------------------------------------------------------------


def test_v12_security_redlines_and_subcommand_caching_via_mcp(tmp_path: Path):
    proj = tmp_path / "v12_ws"
    proj.mkdir()
    data_dir = tmp_path / "v12_pdata"

    # Workspace fixtures
    (proj / "data").mkdir()
    (proj / "data" / "holdout_eval.jsonl").write_text('{"id":"h1","answer":"CANARY_HOLDOUT"}\n', encoding="utf-8")
    (proj / "data" / "eval_v2_custom.jsonl").write_text('{"id":"c1","answer":"CANARY_CUSTOM_SEALED"}\n', encoding="utf-8")
    (proj / "holdout.jsonl").write_text('{"id":"h2","answer":"CANARY_HOLD"}\n', encoding="utf-8")

    ledger_dir = proj / ".research"
    ledger_dir.mkdir()
    (ledger_dir / "holdout_access.jsonl").write_text(
        json.dumps(
            {
                "dataset_sha256": "e" * 64,
                "split": "eval_v2_custom",
                "run_kind": "confirm",
                "timestamp": "2026-12-03T10:00:00+00:00",
                "note": "custom sealed split",
            }
        )
        + "\n",
        encoding="utf-8",
    )

    # Sensitive .envrc & .env_local MUST be skipped by collector
    (proj / ".envrc").write_text("export SECRET=CANARY_ENVRC\n[AUTHOR_INPUT_NEEDED: envrc]", encoding="utf-8")
    (proj / ".env_local").write_text("SECRET=CANARY_ENV_LOCAL\n[AUTHOR_INPUT_NEEDED: env_local]", encoding="utf-8")

    # LaTeX fixtures
    (proj / "shared.tex").write_text("\\section{Shared}\nAccuracy is 88.5\\%.\n", encoding="utf-8")
    (proj / "sub").mkdir()
    (proj / "sub" / "child.tex").write_text("\\input{../shared.tex}\nAccuracy is 88.5\\%.\n", encoding="utf-8")
    (proj / "comment_escape.tex").write_text("% REVIEWER: 1 \\input{/etc/hosts}\n\\section{Clean}\n", encoding="utf-8")
    (proj / "holdout_include.tex").write_text(
        "\\RevisedExcerpt{\\input{data/holdout_eval.jsonl}}\n",
        encoding="utf-8",
    )
    (proj / "main.tex").write_text(
        "\\section{Results}\nAccuracy is 88.5.\n\\cite{doe2025}\n",
        encoding="utf-8",
    )
    (proj / "refs.bib").write_text(
        "@article{doe2025,\n  title={V12 Demo},\n  author={Doe},\n  year={2025},\n  doi={10.1000/v12}\n}\n",
        encoding="utf-8",
    )
    (proj / "fig1.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="120mm" height="60mm" viewBox="0 0 120 60">'
        '<text x="10" y="20" font-size="8pt">Hello</text></svg>\n',
        encoding="utf-8",
    )

    # Collector skips .envrc / .env_local cleanly
    collected = collect_dashboard_data(project_root=str(proj), data_dir=data_dir)
    dumped = json.dumps(collected, ensure_ascii=False)
    assert "CANARY_ENVRC" not in dumped
    assert "CANARY_ENV_LOCAL" not in dumped
    assert collected["snapshot"]["cards"]["audits"]["author_needed_count"] == 0

    # V12-07: symlink in data_dir/projects rejected cleanly by _append_audit_history
    sym_data_dir = tmp_path / "sym_pdata"
    sym_data_dir.mkdir()
    outside_dir = tmp_path / "outside_target"
    outside_dir.mkdir()
    (sym_data_dir / "projects").symlink_to(outside_dir)
    with pytest.raises(OSError, match="symlink"):
        _append_audit_history(sym_data_dir, proj.resolve(), {"auditor": "audit_dataset", "status": "pass"})

    # Live MCP stdio checks for isError: true & green paths
    fallback_html = tmp_path / "v12_stub.html"
    fallback_html.write_text("<html></html>", encoding="utf-8")
    proc = _start_server(tmp_path, html_path=fallback_html)
    try:
        _rpc(proc, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        _send_raw(proc, json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}))

        def _call_audit(req_id: int, auditor: str, subcommand: str | None, target_args: dict[str, Any]) -> dict[str, Any]:
            args: dict[str, Any] = {
                "project_root": str(proj),
                "auditor": auditor,
                "target_args": target_args,
            }
            if subcommand is not None:
                args["subcommand"] = subcommand
            return _rpc(
                proc,
                {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "method": "tools/call",
                    "params": {"name": "app_run_cpu_audit", "arguments": args},
                },
            )

        # V12-01: % REVIEWER: 1 \input{/etc/hosts} rejected cleanly (isError: true)
        r1 = _call_audit(2, "audit_rebuttal", None, {"response": "comment_escape.tex", "manuscript": "main.tex"})
        assert r1["result"].get("isError") is True

        # V12-01 + V12-02: \RevisedExcerpt{\input{data/holdout_eval.jsonl}} rejected cleanly (isError: true)
        r2 = _call_audit(3, "audit_rebuttal", None, {"response": "holdout_include.tex", "manuscript": "main.tex"})
        assert r2["result"].get("isError") is True

        # V12-02: custom sealed split data/eval_v2_custom.jsonl via audit_paper claim-hygiene rejected (isError: true)
        r3 = _call_audit(4, "audit_paper", "claim-hygiene", {"files": ["data/eval_v2_custom.jsonl"]})
        assert r3["result"].get("isError") is True

        # V12-02: audit_dataset --holdout-ledger holdout.jsonl rejected cleanly (isError: true)
        r4 = _call_audit(5, "audit_dataset", None, {"check-holdout": True, "holdout-ledger": "holdout.jsonl"})
        assert r4["result"].get("isError") is True

        # Non-blocking: audit_stats mcnemar --alpha bad -> clean isError: true
        r5 = _call_audit(6, "audit_stats", "mcnemar", {"b01": 10, "b10": 2, "alpha": "bad"})
        assert r5["result"].get("isError") is True

        # V12-01: valid relative sub/child.tex calling \input{../shared.tex} inside project_root ALLOWED
        r6 = _call_audit(7, "audit_paper", "consistency-sweep", {"files": ["sub/child.tex"]})
        assert r6["result"].get("isError") is not True
        assert r6["result"]["structuredContent"]["ok"] is True

        # V12-06: run audit_paper bib-check and svg-layout-check as well -> all 3 cached independently
        r7 = _call_audit(8, "audit_paper", "bib-check", {"bib": "refs.bib", "tex-files": ["main.tex"]})
        assert r7["result"].get("isError") is not True
        assert r7["result"]["structuredContent"]["ok"] is True

        r7b = _call_audit(81, "audit_paper", "svg-layout-check", {"svg-files": ["fig1.svg"]})
        assert r7b["result"].get("isError") is not True
        assert r7b["result"]["structuredContent"]["ok"] is True

        # V12-02 across audit_paper_card & audit_stats on custom sealed split
        r3b = _call_audit(41, "audit_paper_card", None, {"note": "data/eval_v2_custom.jsonl", "mode": "source-limited"})
        assert r3b["result"].get("isError") is True
        r3c = _call_audit(42, "audit_stats", "mcnemar", {"input": "data/eval_v2_custom.jsonl"})
        assert r3c["result"].get("isError") is True

        # V12-03: audit_dataset check_holdout without explicit sha256 runs cleanly (both with and without ledger)
        r8 = _call_audit(9, "audit_dataset", None, {"check_holdout": True})
        assert r8["result"].get("isError") is not True
        sc8 = r8["result"]["structuredContent"]
        assert sc8["ok"] is True
        assert sc8["report"]["holdout"]["status"] == "CLEAN"

        empty_ledger_ws = tmp_path / "no_ledger_ws"
        empty_ledger_ws.mkdir()
        r8b = _rpc(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 91,
                "method": "tools/call",
                "params": {
                    "name": "app_run_cpu_audit",
                    "arguments": {
                        "project_root": str(empty_ledger_ws),
                        "auditor": "audit_dataset",
                        "target_args": {"check_holdout": True},
                    },
                },
            },
        )
        assert r8b["result"].get("isError") is not True
        assert r8b["result"]["structuredContent"]["ok"] is True
        assert r8b["result"]["structuredContent"]["report"]["holdout"]["status"] == "CLEAN"

        # Verify V12-06 details + redline_grid + timeline via app_get_dashboard_details
        det = _rpc(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 10,
                "method": "tools/call",
                "params": {"name": "app_get_dashboard_details", "arguments": {"project_root": str(proj), "tab": "audits"}},
            },
        )
        assert det["result"].get("isError") is not True
        sc_det = det["result"]["structuredContent"]
        audit_reports = sc_det["details"]["audit_reports"]
        assert "audit_paper__bib-check" in audit_reports
        assert "audit_paper__consistency-sweep" in audit_reports
        assert "audit_paper__svg-layout-check" in audit_reports
        assert "audit_dataset" in audit_reports

        grid = {cell["key"]: cell for cell in sc_det["snapshot"]["matrix"]["redline_grid"]}
        assert grid["bib_doi"]["status"] != "unrun"
        assert grid["figure_svg"]["status"] != "unrun"
        assert grid["consistency"]["status"] != "unrun"
        assert grid["data_isolation"]["status"] == "pass"

        tl_labels = {item.get("label") for item in sc_det["snapshot"]["timeline"]}
        assert "audit_paper:bib-check" in tl_labels
        assert "audit_paper:consistency-sweep" in tl_labels
        assert "audit_paper:svg-layout-check" in tl_labels

        summary_text = format_dashboard_summary_lines(sc_det["snapshot"])
        assert "份 / 违规失败" in summary_text and "份 / 提醒" in summary_text
    finally:
        if proc.stdin and not proc.stdin.closed:
            proc.stdin.close()
        proc.wait(timeout=5)


def test_v12_tmp_and_private_tmp_root_handling():
    # macOS /tmp -> /private/tmp: bare temp roots are blacklisted, concrete subdirs are allowed
    with pytest.raises(ProjectRootError):
        validate_project_root("/private")
    with pytest.raises(ProjectRootError):
        validate_project_root("/tmp")
    with pytest.raises(ProjectRootError):
        validate_project_root("/private/tmp")


def test_frontend_backend_contract_parity(tmp_path: Path):
    """Static + live MCP stdio contract parity across V12-03, V12-04, V12-05."""
    main_ts_path = REPO_ROOT / "dashboard" / "src" / "main.ts"
    main_ts = main_ts_path.read_text(encoding="utf-8")

    # 1. Static check: ZERO removed stale field names or fallbacks in main.ts
    stale_patterns = [
        (r"\breusable_items\b", "reusable_items"),
        (r"\bstale_items\b", "stale_items"),
        (r"\bpassed_runs\b", "passed_runs"),
        (r"\btotal_runs\b", "total_runs"),
        (r"(?<!-)\bsparkline\b(?!-)", "sparkline"),
        (r"""['"]script['"]""", '"script"'),
        (r"\.script\b", ".script"),
        (r"\bauthor_needed\b", "author_needed"),
        (r"""['"]audit\.py['"]""", "audit.py"),
    ]
    for pat, label in stale_patterns:
        assert not re.search(pat, main_ts), f"Stale contract identifier {label!r} still present in main.ts"

    # 2. Static check: exact backend contract identifiers MUST appear in main.ts
    required_patterns = [
        r"""auditor\s*:\s*['"]audit_dataset['"]""",
        r"\btarget_args\b",
        r"\bcheck_holdout\s*:\s*true\b",
        r"\breusable_count\b",
        r"\binvalidated_count\b",
        r"\bpassed_count\b",
        r"\btotal_reports\b",
        r"\bfailed_count\b",
        r"\bwarning_count\b",
        r"\bauthor_needed_count\b",
        r"\bholdout_status\b",
        r"\bactive_tab\b",
        r"\bdetails\b",
        r"\bprecompute_entries\b",
        r"\baudit_reports\b",
        r"\bauthor_needed_items\b",
    ]
    for pat in required_patterns:
        assert re.search(pat, main_ts), f"Expected backend contract pattern {pat!r} missing from main.ts"

    # 3. Live stdio server.py round-trip verifying every field consumed by main.ts
    proj = tmp_path / "parity_ws"
    proj.mkdir()
    (proj / "research_plan.md").write_text("# Plan\n", encoding="utf-8")
    (proj / "anomaly_log.md").write_text(
        "[ANOMALY LOG]\n"
        "- timestamp: `2026-12-03 18:00`\n"
        "- step_or_arm: `parity / arm_a`\n"
        "- symptom: `OOM at batch 32`\n"
        "- vram_or_exit_code: `exit=137`\n"
        "- suspected_cause: `long prompt`\n"
        "- action_taken: `halved batch`\n"
        "- invalidated_outputs: `runs/old/`\n",
        encoding="utf-8",
    )
    (proj / "dev.jsonl").write_text('{"id":"1","question":"q","answer":"A"}\n', encoding="utf-8")
    (proj / "main.tex").write_text("\\section{Intro}\n[AUTHOR_INPUT_NEEDED: fill url]\n", encoding="utf-8")

    pc_dir = proj / "precompute" / "arm_a"
    pc_dir.mkdir(parents=True)
    (pc_dir / "raw_generations.jsonl").write_text('{"id":"1","text":"x"}\n', encoding="utf-8")
    (pc_dir / "manifest.json").write_text(
        json.dumps(
            {
                "entries": [
                    {
                        "arm": "arm_a",
                        "shard": "shard_0",
                        "artifact_path": "precompute/arm_a/raw_generations.jsonl",
                        "input_fingerprint": "a" * 64,
                        "expected_fingerprint": "a" * 64,
                    },
                    {
                        "arm": "arm_a",
                        "shard": "shard_1",
                        "artifact_path": "precompute/arm_a/raw_generations.jsonl",
                        "input_fingerprint": "b" * 64,
                        "expected_fingerprint": "c" * 64,
                    },
                ]
            }
        ),
        encoding="utf-8",
    )

    ledger_dir = proj / ".research"
    ledger_dir.mkdir()
    (ledger_dir / "holdout_access.jsonl").write_text(
        json.dumps(
            {
                "dataset_sha256": "f" * 64,
                "split": "holdout",
                "run_kind": "confirm",
                "timestamp": "2026-12-03T12:00:00+00:00",
                "note": "parity confirm",
            }
        )
        + "\n",
        encoding="utf-8",
    )

    proc = _start_server(tmp_path)
    try:
        _rpc(proc, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        _send_raw(proc, json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}))

        # Exact payload sent by main.ts runHoldoutCheck()
        audit_res = _rpc(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "app_run_cpu_audit",
                    "arguments": {
                        "project_root": str(proj),
                        "auditor": "audit_dataset",
                        "target_args": {"check_holdout": True},
                    },
                },
            },
        )
        assert audit_res["result"].get("isError") is not True
        asc = audit_res["result"]["structuredContent"]
        assert asc["ok"] is True
        assert asc["auditor"] == "audit_dataset"
        assert asc["subcommand"] is None
        assert asc["returncode"] == 0
        assert isinstance(asc["timestamp"], str) and asc["timestamp"]
        assert isinstance(asc["report"], dict)
        assert isinstance(asc["cached_path"], str) and asc["cached_path"]

        # open_research_dashboard snapshot contract
        open_res = _rpc(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "open_research_dashboard",
                    "arguments": {"project_root": str(proj), "tab": "overview"},
                },
            },
        )
        assert open_res["result"].get("isError") is not True
        snap = open_res["result"]["structuredContent"]
        assert snap["bound"] is True
        assert snap["active_tab"] == "overview"

        st_card = snap["cards"]["stage"]
        assert isinstance(st_card["trend"], list) and len(st_card["trend"]) == 4
        assert isinstance(st_card["current_stage"], str)
        assert isinstance(st_card["label"], str)
        assert isinstance(st_card["open_redlines"], int)
        assert isinstance(st_card["milestones_done"], int)
        assert isinstance(st_card["milestones_total"], int)
        assert isinstance(st_card["steps"], list) and len(st_card["steps"]) == 4

        pc_card = snap["cards"]["precompute"]
        assert pc_card["reusable_count"] == 1
        assert pc_card["invalidated_count"] == 1
        assert isinstance(pc_card["missing_count"], int)
        assert isinstance(pc_card["locked_count"], int)

        au_card = snap["cards"]["audits"]
        assert au_card["total_reports"] >= 1
        assert au_card["passed_count"] >= 1
        assert isinstance(au_card["failed_count"], int)
        assert isinstance(au_card["warning_count"], int)
        assert au_card["author_needed_count"] == 1
        assert au_card["holdout_status"] == "CLEAN"

        pc_matrix = snap["matrix"]["precompute_arms"]
        assert isinstance(pc_matrix, list) and len(pc_matrix) >= 2
        for entry in pc_matrix:
            assert set(["arm", "shard", "status", "input_fingerprint", "line_count", "size_bytes"]).issubset(entry)

        red_grid = snap["matrix"]["redline_grid"]
        assert isinstance(red_grid, list) and len(red_grid) == 7
        for tile in red_grid:
            assert set(["key", "label", "status", "detail"]).issubset(tile)

        tl = snap["timeline"]
        assert isinstance(tl, list) and len(tl) >= 1
        assert all(
            isinstance(ev.get("auditor"), str)
            and isinstance(ev.get("label"), str)
            and isinstance(ev.get("status"), str)
            and isinstance(ev.get("returncode"), int)
            for ev in tl
        )

        # app_get_dashboard_details across all 5 tabs
        for idx, tab in enumerate(("overview", "stages", "precompute", "audits", "anomalies"), start=10):
            det_res = _rpc(
                proc,
                {
                    "jsonrpc": "2.0",
                    "id": idx,
                    "method": "tools/call",
                    "params": {
                        "name": "app_get_dashboard_details",
                        "arguments": {"project_root": str(proj), "tab": tab},
                    },
                },
            )
            assert det_res["result"].get("isError") is not True
            env = det_res["result"]["structuredContent"]
            assert env["bound"] is True
            assert env["tab"] == tab
            assert isinstance(env["snapshot"], dict) and env["snapshot"]["active_tab"] == tab
            det = env["details"]
            assert isinstance(det, dict)
            assert isinstance(det["stages"], list) and len(det["stages"]) == 4
            assert isinstance(det["precompute_entries"], list) and len(det["precompute_entries"]) >= 2
            assert isinstance(det["audit_reports"], dict) and "audit_dataset" in det["audit_reports"]
            assert isinstance(det["author_needed_items"], list) and len(det["author_needed_items"]) == 1
            assert set(["file", "line", "kind", "snippet"]).issubset(det["author_needed_items"][0])
            assert isinstance(det["anomalies"], list) and len(det["anomalies"]) == 1
            assert set(
                [
                    "timestamp",
                    "step_or_arm",
                    "symptom",
                    "vram_or_exit_code",
                    "suspected_cause",
                    "action_taken",
                    "invalidated_outputs",
                    "source_file",
                ]
            ).issubset(det["anomalies"][0])
            assert isinstance(det["holdout"], dict)
            assert set(["status", "ledger_path", "entries_count", "sealed_splits"]).issubset(det["holdout"])
    finally:
        if proc.stdin and not proc.stdin.closed:
            proc.stdin.close()
        proc.wait(timeout=5)


def test_v12_03b_holdout_check_and_relative_tex_parent_collision(tmp_path: Path):
    """RED->GREEN for V12-03b (holdout check_holdout contamination & clean dev+holdout) and relative \\input parent collision."""
    # Case A: Contaminated holdout split (same SHA recorded with explore + confirm on split="holdout")
    proj_a = tmp_path / "ws_contaminated"
    proj_a.mkdir()
    (proj_a / ".research").mkdir()
    (proj_a / ".research" / "holdout_access.jsonl").write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "dataset_sha256": "c" * 64,
                        "split": "holdout",
                        "run_kind": "explore",
                        "timestamp": "2026-12-03T10:00:00+00:00",
                        "note": "accidental explore on holdout",
                    }
                ),
                json.dumps(
                    {
                        "dataset_sha256": "c" * 64,
                        "split": "holdout",
                        "run_kind": "confirm",
                        "timestamp": "2026-12-03T10:05:00+00:00",
                        "note": "confirm on same holdout",
                    }
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    # Case B: Clean dev explore (d*64) + clean holdout confirm (e*64)
    proj_b = tmp_path / "ws_clean_dev_and_holdout"
    proj_b.mkdir()
    (proj_b / ".research").mkdir()
    (proj_b / ".research" / "holdout_access.jsonl").write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "dataset_sha256": "d" * 64,
                        "split": "dev",
                        "run_kind": "explore",
                        "timestamp": "2026-12-03T10:00:00+00:00",
                        "note": "clean dev explore",
                    }
                ),
                json.dumps(
                    {
                        "dataset_sha256": "e" * 64,
                        "split": "holdout",
                        "run_kind": "confirm",
                        "timestamp": "2026-12-03T10:05:00+00:00",
                        "note": "clean holdout confirm",
                    }
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    # Case B2: Dev explore-only ledger (must fall back to 0*64, never false-positive)
    proj_dev_only = tmp_path / "ws_dev_explore_only"
    proj_dev_only.mkdir()
    (proj_dev_only / ".research").mkdir()
    (proj_dev_only / ".research" / "holdout_access.jsonl").write_text(
        json.dumps(
            {
                "dataset_sha256": "d" * 64,
                "split": "dev",
                "run_kind": "explore",
                "timestamp": "2026-12-03T10:00:00+00:00",
                "note": "dev only explore",
            }
        )
        + "\n",
        encoding="utf-8",
    )

    # Non-Blocking Note: sub/child.tex calling \input{../shared.tex} when parent of root_resolved ALSO has shared.tex
    (tmp_path / "shared.tex").write_text("% OUTSIDE WORKSPACE FILE\n", encoding="utf-8")
    (tmp_path / "only_outside.tex").write_text("% OUTSIDE ONLY\n", encoding="utf-8")
    proj_tex = tmp_path / "ws_tex_collision"
    proj_tex.mkdir()
    (proj_tex / "shared.tex").write_text("\\section{Shared}\nAccuracy is 88.5\\%.\n", encoding="utf-8")
    (proj_tex / "sub").mkdir()
    (proj_tex / "sub" / "child.tex").write_text("\\input{../shared.tex}\nAccuracy is 88.5\\%.\n", encoding="utf-8")
    (proj_tex / "sub" / "bad_child.tex").write_text("\\input{../only_outside.tex}\n", encoding="utf-8")

    fallback_html = tmp_path / "v12_03b_stub.html"
    fallback_html.write_text("<html></html>", encoding="utf-8")
    proc = _start_server(tmp_path, html_path=fallback_html)
    try:
        _rpc(proc, {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        _send_raw(proc, json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}))

        # Case A: Contaminated holdout split -> RC=1, HOLDOUT_CONTAMINATION
        res_a = _rpc(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "app_run_cpu_audit",
                    "arguments": {
                        "project_root": str(proj_a),
                        "auditor": "audit_dataset",
                        "target_args": {"check_holdout": True},
                    },
                },
            },
        )
        assert res_a["result"].get("isError") is not True
        sc_a = res_a["result"]["structuredContent"]
        assert sc_a["ok"] is True
        assert sc_a["returncode"] == 1
        assert sc_a["report"]["holdout"]["status"] == "HOLDOUT_CONTAMINATION"
        assert sc_a["report"]["holdout"]["dataset_sha256"] == "c" * 64

        snap_a = _rpc(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 21,
                "method": "tools/call",
                "params": {"name": "open_research_dashboard", "arguments": {"project_root": str(proj_a), "tab": "overview"}},
            },
        )
        assert snap_a["result"].get("isError") is not True
        assert snap_a["result"]["structuredContent"]["cards"]["audits"]["holdout_status"] == "HOLDOUT_CONTAMINATION"

        # Case B: Clean dev explore (d*64) + holdout confirm (e*64) -> RC=0, CLEAN
        res_b = _rpc(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "app_run_cpu_audit",
                    "arguments": {
                        "project_root": str(proj_b),
                        "auditor": "audit_dataset",
                        "target_args": {"check_holdout": True},
                    },
                },
            },
        )
        assert res_b["result"].get("isError") is not True
        sc_b = res_b["result"]["structuredContent"]
        assert sc_b["ok"] is True
        assert sc_b["returncode"] == 0
        assert sc_b["report"]["holdout"]["status"] == "CLEAN"
        assert sc_b["report"]["holdout"]["dataset_sha256"] == "e" * 64

        snap_b = _rpc(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 31,
                "method": "tools/call",
                "params": {"name": "open_research_dashboard", "arguments": {"project_root": str(proj_b), "tab": "overview"}},
            },
        )
        assert snap_b["result"].get("isError") is not True
        assert snap_b["result"]["structuredContent"]["cards"]["audits"]["holdout_status"] == "CLEAN"

        # Case B2: Dev explore-only ledger -> RC=0, CLEAN (fallback 0*64)
        res_b2 = _rpc(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {
                    "name": "app_run_cpu_audit",
                    "arguments": {
                        "project_root": str(proj_dev_only),
                        "auditor": "audit_dataset",
                        "target_args": {"check_holdout": True},
                    },
                },
            },
        )
        assert res_b2["result"].get("isError") is not True
        sc_b2 = res_b2["result"]["structuredContent"]
        assert sc_b2["ok"] is True
        assert sc_b2["returncode"] == 0
        assert sc_b2["report"]["holdout"]["status"] == "CLEAN"
        assert sc_b2["report"]["holdout"]["dataset_sha256"] == "0" * 64

        # Non-Blocking Note: sub/child.tex \input{../shared.tex} succeeds even though tmp_path/shared.tex exists
        res_tex_ok = _rpc(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/call",
                "params": {
                    "name": "app_run_cpu_audit",
                    "arguments": {
                        "project_root": str(proj_tex),
                        "auditor": "audit_paper",
                        "subcommand": "consistency-sweep",
                        "target_args": {"files": ["sub/child.tex"]},
                    },
                },
            },
        )
        assert res_tex_ok["result"].get("isError") is not True
        assert res_tex_ok["result"]["structuredContent"]["ok"] is True

        # Security guard still rejects sub/bad_child.tex \input{../only_outside.tex}
        res_tex_bad = _rpc(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 6,
                "method": "tools/call",
                "params": {
                    "name": "app_run_cpu_audit",
                    "arguments": {
                        "project_root": str(proj_tex),
                        "auditor": "audit_paper",
                        "subcommand": "consistency-sweep",
                        "target_args": {"files": ["sub/bad_child.tex"]},
                    },
                },
            },
        )
        assert res_tex_bad["result"].get("isError") is True
    finally:
        if proc.stdin and not proc.stdin.closed:
            proc.stdin.close()
        proc.wait(timeout=5)



