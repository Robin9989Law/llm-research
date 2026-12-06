"""Comprehensive tests for v0.14.0 P0 trio CLIs: session_rotate, code_sha_gate, and cu_ledger."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
SESSION_ROTATE = SCRIPTS_DIR / "session_rotate.py"
CODE_SHA_GATE = SCRIPTS_DIR / "code_sha_gate.py"
CU_LEDGER = SCRIPTS_DIR / "cu_ledger.py"

if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import code_sha_gate  # noqa: E402
import cu_ledger  # noqa: E402
import session_rotate  # noqa: E402


def _git(cwd: Path, *args: str) -> str:
    env = os.environ.copy()
    env.update(
        {
            "GIT_AUTHOR_NAME": "Test Bot",
            "GIT_AUTHOR_EMAIL": "test@example.com",
            "GIT_COMMITTER_NAME": "Test Bot",
            "GIT_COMMITTER_EMAIL": "test@example.com",
            "GIT_TERMINAL_PROMPT": "0",
        }
    )
    proc = subprocess.run(
        ["git", "-C", str(cwd), *args],
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    return proc.stdout.strip()


# ---------------------------------------------------------------------------
# 1. session_rotate.py tests (local mock ConversationService HTTP server)
# ---------------------------------------------------------------------------


class _MockConvServer:
    def __init__(self, conversations: list[dict[str, Any]], token: str = "secret-csrf"):
        self.conversations = {c["id"]: c for c in conversations}
        self.token = token
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.fail_post_archive_verify_ids: set[str] = set()
        server_ref = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:  # noqa: N802
                if self.headers.get("x-antigravity-csrf-token") != server_ref.token:
                    self.send_response(403)
                    self.end_headers()
                    self.wfile.write(b'{"error":"bad csrf"}')
                    return

                length = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
                method = self.path.rsplit("/", 1)[-1]
                server_ref.calls.append((method, body))

                if method == "DeleteConversation":
                    self.send_response(500)
                    self.end_headers()
                    self.wfile.write(b'{"error":"DeleteConversation forbidden"}')
                    return

                if method == "ListConversations":
                    inc_arch = bool(body.get("includeArchived", False))
                    items = [
                        c
                        for c in server_ref.conversations.values()
                        if inc_arch or not c.get("annotations", {}).get("archived", False)
                    ]
                    page_tok = body.get("pageToken", "")
                    if not page_tok and len(items) > 2:
                        resp = {"conversations": items[:2], "nextPageToken": "p2"}
                    elif page_tok == "p2":
                        resp = {"conversations": items[2:], "nextPageToken": ""}
                    else:
                        resp = {"conversations": items, "nextPageToken": ""}
                    self._send_json(200, resp)
                    return

                if method == "GetConversation":
                    cid = body.get("conversationId", "")
                    if cid not in server_ref.conversations:
                        self._send_json(404, {"error": f"not found: {cid}"})
                        return
                    self._send_json(200, {"conversation": server_ref.conversations[cid]})
                    return

                if method == "UpdateConversation":
                    cid = body.get("conversationId", "")
                    if cid not in server_ref.conversations:
                        self._send_json(404, {"error": f"not found: {cid}"})
                        return
                    conv = server_ref.conversations[cid]
                    ann = conv.setdefault("annotations", {})
                    if cid not in server_ref.fail_post_archive_verify_ids:
                        ann.update(body.get("annotations", {}))
                    self._send_json(200, {"conversation": conv})
                    return

                self._send_json(404, {"error": f"unknown method {method}"})

            def _send_json(self, code: int, obj: dict[str, Any]) -> None:
                raw = json.dumps(obj).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def log_message(self, format: str, *args: Any) -> None:
                return

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.address = f"127.0.0.1:{self.httpd.server_address[1]}"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def __enter__(self) -> "_MockConvServer":
        self.thread.start()
        return self

    def __exit__(self, *args: Any) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()


def test_session_rotate_inspect_verify_archive_and_anchor(tmp_path: Path):
    tx_dir = tmp_path / "transcripts"
    big_tx = tx_dir / "uuid-e664" / ".system_generated" / "logs" / "transcript.jsonl"
    big_tx.parent.mkdir(parents=True)
    big_tx.write_text("x" * 1200, encoding="utf-8")

    small_tx = tx_dir / "uuid-rev1" / ".system_generated" / "logs" / "transcript.jsonl"
    small_tx.parent.mkdir(parents=True)
    small_tx.write_text("ok\n", encoding="utf-8")

    plugin_root = tmp_path / "plugin"
    plugin_root.mkdir()
    (plugin_root / "plugin.json").write_text('{"name":"llm-research","version":"0.14.0"}', encoding="utf-8")
    (plugin_root / ".install-meta.json").write_text(
        '{"installed_version":"0.14.0","installed_at":"2026-12-06T10:00:00Z"}',
        encoding="utf-8",
    )

    convs = [
        {
            "id": "uuid-e664",
            "annotations": {"title": "主控 | Coord", "archived": False},
            "metadata": {"createTime": "2026-12-06T08:00:00Z"},
            "state": {"runState": "RUN_STATE_IDLE"},
        },
        {
            "id": "uuid-rev1",
            "annotations": {"title": "盲审 | Reviewer", "archived": False},
            "metadata": {"createTime": "2026-12-06T11:00:00Z"},
            "state": {"runState": "RUN_STATE_RUNNING"},
        },
        {
            "id": "uuid-gpu1",
            "annotations": {"title": "实验 | GPU", "archived": False},
            "metadata": {"createTime": "2026-12-06T11:05:00Z"},
            "state": {"runState": "RUN_STATE_IDLE"},
        },
    ]

    with _MockConvServer(convs) as srv:
        env = os.environ.copy()
        env["ANTIGRAVITY_LS_ADDRESS"] = srv.address
        env["ANTIGRAVITY_CSRF_TOKEN"] = srv.token

        # 1. inspect (tests pagination + bloat + post-start upgrade detection)
        p_insp = subprocess.run(
            [
                sys.executable,
                str(SESSION_ROTATE),
                "inspect",
                "--transcript-warn-bytes",
                "1000",
                "--plugin-root",
                str(plugin_root),
                "--gemini-home",
                str(tmp_path / "empty_gem"),
                "--transcript-dir",
                str(tx_dir),
                "--json",
            ],
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        insp = json.loads(p_insp.stdout)
        assert insp["active_count"] == 3
        assert insp["installed_version"] == "0.14.0"
        by_id = {s["id"]: s for s in insp["sessions"]}
        assert by_id["uuid-e664"]["transcript_bytes"] == 1200
        assert by_id["uuid-e664"]["plugin_upgraded_since_start"] is True
        assert by_id["uuid-e664"]["needs_rotation"] is True
        assert by_id["uuid-rev1"]["needs_rotation"] is False
        assert len(insp["needs_rotation"]) == 1

        # 2. verify-ids: valid IDs succeed, typo UUID (uuid-e64a) fails non-zero
        p_ok = subprocess.run(
            [sys.executable, str(SESSION_ROTATE), "verify-ids", "--ids", "uuid-e664", "uuid-gpu1", "--json"],
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        assert json.loads(p_ok.stdout)["ok"] is True

        p_bad = subprocess.run(
            [sys.executable, str(SESSION_ROTATE), "verify-ids", "--ids", "uuid-e64a", "--json"],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert p_bad.returncode == 1
        bad_res = json.loads(p_bad.stdout)
        assert bad_res["ok"] is False
        assert bad_res["mismatches"][0]["id"] == "uuid-e64a"
        assert bad_res["mismatches"][0]["near_matches"][0]["id"] == "uuid-e664"

        # 3. archive: refuses RUN_STATE_RUNNING without --force
        p_refuse = subprocess.run(
            [sys.executable, str(SESSION_ROTATE), "archive", "--ids", "uuid-rev1", "--json"],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert p_refuse.returncode == 1
        ref_res = json.loads(p_refuse.stdout)
        assert ref_res["refused"][0]["id"] == "uuid-rev1"
        assert convs[1]["annotations"]["archived"] is False

        # archive idle session preserves annotations.title and sets archived=true
        p_arch = subprocess.run(
            [sys.executable, str(SESSION_ROTATE), "archive", "--ids", "uuid-e664", "--json"],
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        arch_res = json.loads(p_arch.stdout)
        assert arch_res["ok"] is True
        assert arch_res["archived"][0]["title"] == "主控 | Coord"
        assert convs[0]["annotations"]["archived"] is True
        assert convs[0]["annotations"]["title"] == "主控 | Coord"

        # --force overrides RUN_STATE_RUNNING
        p_force = subprocess.run(
            [sys.executable, str(SESSION_ROTATE), "archive", "--ids", "uuid-rev1", "--force", "--json"],
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        assert json.loads(p_force.stdout)["ok"] is True
        assert convs[1]["annotations"]["archived"] is True

        # Post-archive verification failure is detected
        srv.fail_post_archive_verify_ids.add("uuid-gpu1")
        p_verify_fail = subprocess.run(
            [sys.executable, str(SESSION_ROTATE), "archive", "--ids", "uuid-gpu1", "--json"],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert p_verify_fail.returncode == 1
        assert json.loads(p_verify_fail.stdout)["errors"]

        # DeleteConversation was NEVER called
        assert all(m != "DeleteConversation" for m, _ in srv.calls)

    # 4. anchor subcommand bounded <= max_bytes
    repo = tmp_path / "anchor_repo"
    repo.mkdir()
    _git(repo, "init", "--initial-branch=main")
    (repo / "reviews").mkdir()
    (repo / "reviews" / "2026-12-06_plan.md").write_text("Verdict: GO_PLAN\n", encoding="utf-8")
    (repo / ".research").mkdir()
    (repo / ".research" / "cu_ledger.jsonl").write_text("{}\n{}\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "init anchor")
    for idx in range(25):
        (repo / f"very_long_dirty_filename_for_truncation_check_{idx}.txt").write_text("x", encoding="utf-8")

    p_anc = subprocess.run(
        [sys.executable, str(SESSION_ROTATE), "anchor", "--repo", str(repo), "--max-bytes", "320", "--json"],
        capture_output=True,
        text=True,
        check=True,
    )
    assert len(p_anc.stdout.strip().encode("utf-8")) <= 320
    anc = json.loads(p_anc.stdout)
    assert anc["ok"] is True
    assert anc["latest_review"] == "2026-12-06_plan.md"


# ---------------------------------------------------------------------------
# 2. code_sha_gate.py tests
# ---------------------------------------------------------------------------


def test_code_sha_gate_verify_and_ast_scan(tmp_path: Path):
    repo = tmp_path / "exp_repo"
    repo.mkdir()
    _git(repo, "init", "--initial-branch=main")
    (repo / "train.py").write_text("def run():\n    return 1\n", encoding="utf-8")
    (repo / "reviews").mkdir()
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "base")
    sha1 = _git(repo, "rev-parse", "HEAD")

    # 1. Missing review -> fail
    r_no_rev = code_sha_gate.verify_code_sha_gate(repo)
    assert r_no_rev["ok"] is False and r_no_rev["code"] == "NO_REVIEW_FILE"

    # 2. Matching GO_SMOKE review -> pass
    rev_file = repo / "reviews" / "2026-12-06_code_review.md"
    rev_file.write_text(
        f"# Code Review\nVerdict: GO_SMOKE\nPinned Commit SHA: `{sha1[:12]}`\n",
        encoding="utf-8",
    )
    # Also create a *_response.md that mentions STOP & FIX (must be ignored!)
    (repo / "reviews" / "2026-12-06_code_review_response.md").write_text(
        "Verdict: STOP & FIX\n", encoding="utf-8"
    )
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "add review")
    sha2 = _git(repo, "rev-parse", "HEAD")

    # Old sha1 != new sha2 -> CODE_SHA_MISMATCH
    r_mismatch = code_sha_gate.verify_code_sha_gate(repo)
    assert r_mismatch["ok"] is False and r_mismatch["code"] == "CODE_SHA_MISMATCH"

    # Update review to sha2 -> pass
    rev_file.write_text(f"Verdict: GO_FULL\nCommit SHA: {sha2}\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "sign sha2")
    sha3 = _git(repo, "rev-parse", "HEAD")
    rev_file.write_text(f"Verdict: GO_FULL\nCommit SHA: {sha3[:8]}\n", encoding="utf-8")
    # Dirty tree blocked by default, allowed with --allow-dirty
    r_dirty = code_sha_gate.verify_code_sha_gate(repo)
    assert r_dirty["ok"] is False and r_dirty["code"] == "DIRTY_WORKSPACE"
    r_allow_dirty = code_sha_gate.verify_code_sha_gate(repo, allow_dirty=True)
    assert r_allow_dirty["ok"] is True

    # Commit cleanly with matching parent/signed SHA via explicit review_file
    clean_rev = tmp_path / "external_review.md"
    clean_rev.write_text(f"结论: GO_SMOKE\n签发 SHA: {sha3}\n", encoding="utf-8")
    _git(repo, "checkout", "--", "reviews/2026-12-06_code_review.md")
    p_cli_ok = subprocess.run(
        [
            sys.executable,
            str(CODE_SHA_GATE),
            "verify",
            "--repo",
            str(repo),
            "--review-file",
            str(clean_rev),
            "--json",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(p_cli_ok.stdout)["ok"] is True

    # STOP & FIX / HOLD review blocks even with matching SHA
    stop_rev = tmp_path / "stop_review.md"
    stop_rev.write_text(f"Verdict: STOP & FIX\nCommit SHA: {sha3}\n", encoding="utf-8")
    r_stop = code_sha_gate.verify_code_sha_gate(repo, review_file=stop_rev)
    assert r_stop["ok"] is False and r_stop["code"] == "REVIEW_BLOCKED"

    # 3. ast-scan catches silent ckpt pass, unchecked ckpt defaults/args, and truncation skip
    bad_py = tmp_path / "bad_eval.py"
    bad_py.write_text(
        """
import argparse

def load_weights(ckpt_path: str = "/tmp/default.pt"):
    try:
        load_ckpt(ckpt_path)
    except Exception:
        pass

def eval_loop(items):
    for item in items:
        if item.get("truncated"):
            continue
    return []

def parse():
    p = argparse.ArgumentParser()
    p.add_argument("--mapper-ckpt", default="/tmp/mapper.pt")
    return p.parse_args()
""",
        encoding="utf-8",
    )
    scan_bad = code_sha_gate.scan_ast_false_negatives(bad_py)
    assert scan_bad["ok"] is False
    rules = {f["rule"] for f in scan_bad["findings"]}
    assert "SILENT_EXCEPT_PASS" in rules
    assert "UNCHECKED_CKPT_DEFAULT" in rules
    assert "UNCHECKED_CKPT_ARG" in rules
    assert "TRUNCATION_SKIP_NO_RATE_GATE" in rules

    good_py = tmp_path / "good_eval.py"
    good_py.write_text(
        """
from pathlib import Path

def load_weights(ckpt_path: str = "/tmp/default.pt"):
    if not Path(ckpt_path).exists():
        raise FileNotFoundError(ckpt_path)
    try:
        return load_ckpt(ckpt_path)
    except OSError as exc:
        raise RuntimeError(f"load failed: {exc}") from exc

def eval_loop(items, max_truncation_rate: float = 0.1):
    trunc = 0
    for item in items:
        if item.get("truncated"):
            trunc += 1
            continue
    if trunc / max(1, len(items)) > max_truncation_rate:
        raise RuntimeError("truncation rate exceeded")
""",
        encoding="utf-8",
    )
    scan_good = code_sha_gate.scan_ast_false_negatives(good_py)
    assert scan_good["ok"] is True
    assert scan_good["findings"] == []


# ---------------------------------------------------------------------------
# 3. cu_ledger.py tests
# ---------------------------------------------------------------------------


def test_cu_ledger_append_and_summary_alerts(tmp_path: Path):
    ledger = tmp_path / ".research" / "cu_ledger.jsonl"

    # Invalid status rejected
    p_bad = subprocess.run(
        [
            sys.executable,
            str(CU_LEDGER),
            "append",
            "--ledger",
            str(ledger),
            "--account",
            "acctA",
            "--gpu",
            "A100",
            "--status",
            "bogus_status",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert p_bad.returncode != 0

    # Valid entries: 503s, running, >10m idle/hold streak, and >=21.5h uptime
    cu_ledger.append_entry(
        ledger,
        account="acctA",
        gpu="G4",
        status="grab_failed_503",
        task="grab",
        timestamp="2026-12-06T01:00:00Z",
    )
    cu_ledger.append_entry(
        ledger,
        account="acctA",
        gpu="A100",
        status="running",
        task="smoke",
        cu_delta=3.5,
        cu_remaining=96.5,
        vm_uptime_h=21.7,
        commit_sha="abc1234",
        timestamp="2026-12-06T02:00:00Z",
    )
    cu_ledger.append_entry(
        ledger,
        account="acctB",
        gpu="A100-40G",
        status="hold",
        task="wait",
        cu_delta=1.2,
        cu_remaining=40.0,
        vm_uptime_h=1.0,
        timestamp="2026-12-06T02:00:00Z",
    )
    cu_ledger.append_entry(
        ledger,
        account="acctB",
        gpu="A100-40G",
        status="idle",
        task="wait",
        cu_delta=0.8,
        cu_remaining=39.2,
        vm_uptime_h=1.2,
        timestamp="2026-12-06T02:12:00Z",
    )

    p_sum = subprocess.run(
        [
            sys.executable,
            str(CU_LEDGER),
            "summary",
            "--ledger",
            str(ledger),
            "--render-md",
            "--json",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    res = json.loads(p_sum.stdout)
    assert res["ok"] is True
    assert res["total_entries"] == 4
    assert res["total_cu_spent"] == pytest.approx(5.5)
    assert res["total_503_count"] == 1
    assert res["by_account"]["acctA"]["count_503"] == 1
    assert res["by_account"]["acctB"]["latest_cu_remaining"] == pytest.approx(39.2)
    assert "IDLE_HOLD_STOPLOSS_ALERT" in res["alerts"]
    assert "PRE_EVICTION_DRAIN" in res["alerts"]
    assert res["idle_hold_stoploss_alerts"][0]["duration_min"] == pytest.approx(12.0)
    assert res["pre_eviction_drain_alerts"][0]["vm_uptime_h"] == pytest.approx(21.7)
    assert "IDLE_HOLD_STOPLOSS_ALERT" in res["markdown"]
    assert "PRE_EVICTION_DRAIN" in res["markdown"]


def test_p0_trio_f01_f02_f03_f04_f06_adversarial_regressions(tmp_path: Path):
    # --- F-06: build_anchor strictly <= max_bytes (128 B) under Chinese branch + review name ---
    cn_repo = tmp_path / "cn_anchor_repo"
    cn_repo.mkdir()
    _git(cn_repo, "init", "--initial-branch=feat/中文实验分支很长很长很长测试")
    (cn_repo / "reviews").mkdir()
    (cn_repo / "reviews" / "2026-12-06_中文独立盲审安全审计报告非常长.md").write_text(
        "[GATE AUDIT VERDICT] GO_PLAN\n", encoding="utf-8"
    )
    (cn_repo / ".research").mkdir()
    (cn_repo / ".research" / "cu_ledger.jsonl").write_text("{}\n", encoding="utf-8")
    _git(cn_repo, "add", "-A")
    _git(cn_repo, "commit", "-m", "init cn anchor")
    for idx in range(5):
        (cn_repo / f"中文脏文件_{idx}_非常长名称.txt").write_text("x", encoding="utf-8")

    p_anc_128 = subprocess.run(
        [sys.executable, str(SESSION_ROTATE), "anchor", "--repo", str(cn_repo), "--max-bytes", "128", "--json"],
        capture_output=True,
        text=True,
        check=True,
    )
    raw_bytes_128 = p_anc_128.stdout.strip().encode("utf-8")
    assert len(raw_bytes_128) <= 128
    anc_128 = json.loads(p_anc_128.stdout)
    assert anc_128["ok"] is True

    # --- F-01 & F-02: code_sha_gate verdict & target/base SHA disambiguation ---
    sha_repo = tmp_path / "sha_adv_repo"
    sha_repo.mkdir()
    _git(sha_repo, "init", "--initial-branch=main")
    (sha_repo / "app.py").write_text("x = 1\n", encoding="utf-8")
    _git(sha_repo, "add", "-A")
    _git(sha_repo, "commit", "-m", "base")
    base_sha = _git(sha_repo, "rev-parse", "HEAD")
    (sha_repo / "app.py").write_text("x = 2\n", encoding="utf-8")
    _git(sha_repo, "add", "-A")
    _git(sha_repo, "commit", "-m", "head")
    head_sha = _git(sha_repo, "rev-parse", "HEAD")

    # F-01: top banner without colon beats GO_SMOKE in discussion bullet
    rev_f01 = tmp_path / "rev_f01.md"
    rev_f01.write_text(
        f"[GATE AUDIT VERDICT] STOP & FIX\n"
        f"Target Commit SHA: {head_sha}\n"
        f"- 结论: 修复 P0 后才能签发 GO_SMOKE\n",
        encoding="utf-8",
    )
    res_f01 = code_sha_gate.verify_code_sha_gate(sha_repo, review_file=rev_f01)
    assert res_f01["ok"] is False
    assert res_f01["code"] == "REVIEW_BLOCKED"
    assert res_f01["verdict"] == "STOP & FIX"

    # F-01: blocking verdict on later line (HOLD / BLOCKED / REVISE_PLAN) overrides earlier discussion GO_SMOKE
    for blk_label in ("HOLD", "BLOCKED", "REVISE_PLAN"):
        v, is_blk = code_sha_gate.extract_verdict(
            f"- 结论: 修复 P0 后才能签发 GO_SMOKE\nFinal Verdict: {blk_label}\n"
        )
        assert is_blk is True and v == blk_label

    # F-02a: Base Commit SHA before Target Commit SHA must still pick Target Commit SHA and pass
    rev_f02_ok = tmp_path / "rev_f02_ok.md"
    rev_f02_ok.write_text(
        f"[GATE AUDIT VERDICT] GO_SMOKE\n"
        f"Base Commit SHA: {base_sha}\n"
        f"Prior Reviewed SHA: {base_sha[:10]}\n"
        f"Target Commit SHA / Doc: `{head_sha}` (`v0.14.0`; base `{base_sha}`)\n",
        encoding="utf-8",
    )
    res_f02_ok = code_sha_gate.verify_code_sha_gate(sha_repo, review_file=rev_f02_ok)
    assert res_f02_ok["ok"] is True
    assert res_f02_ok["review_sha"] == head_sha

    # F-02b: Bold **86650515** on Target Commit SHA must be parsed as mismatch (never fallback to body 40-char SHA)
    rev_f02_bold = tmp_path / "rev_f02_bold.md"
    rev_f02_bold.write_text(
        f"[GATE AUDIT VERDICT] GO_FULL\n"
        f"Target Commit SHA: **86650515**\n"
        f"正文提醒：新 HEAD {head_sha} 尚未审。\n",
        encoding="utf-8",
    )
    res_f02_bold = code_sha_gate.verify_code_sha_gate(sha_repo, review_file=rev_f02_bold)
    assert res_f02_bold["ok"] is False
    assert res_f02_bold["code"] == "CODE_SHA_MISMATCH"
    assert res_f02_bold["review_sha"] == "86650515"

    # F-02c: Unparseable Target Commit SHA line must NOT fall back to body 40-char SHA
    rev_f02_tbd = tmp_path / "rev_f02_tbd.md"
    rev_f02_tbd.write_text(
        f"[GATE AUDIT VERDICT] GO_FULL\n"
        f"Target Commit SHA: TBD\n"
        f"正文提醒：新 HEAD {head_sha} 尚未审。\n",
        encoding="utf-8",
    )
    res_f02_tbd = code_sha_gate.verify_code_sha_gate(sha_repo, review_file=rev_f02_tbd)
    assert res_f02_tbd["ok"] is False
    assert res_f02_tbd["code"] == "MISSING_REVIEW_SHA"

    # --- F-03: top-level module AST scan catches traps, while json.loads(payload) is NOT falsely flagged ---
    top_bad_py = tmp_path / "top_bad.py"
    top_bad_py.write_text(
        """
import argparse
import torch

parser = argparse.ArgumentParser()
parser.add_argument("--ckpt", default="bad/ckpt.pt")

if __name__ == "__main__":
    try:
        torch.load("bad/ckpt.pt")
    except Exception:
        pass
    for item in [1, 2]:
        if item_truncated:
            continue
""",
        encoding="utf-8",
    )
    scan_top_bad = code_sha_gate.scan_ast_false_negatives(top_bad_py)
    assert scan_top_bad["ok"] is False
    top_rules = {f["rule"] for f in scan_top_bad["findings"]}
    assert top_rules == {
        "UNCHECKED_CKPT_ARG",
        "SILENT_EXCEPT_PASS",
        "TRUNCATION_SKIP_NO_RATE_GATE",
    }

    json_loads_py = tmp_path / "json_loads_safe.py"
    json_loads_py.write_text(
        """
import json

def parse_payload(payload: str):
    try:
        return json.loads(payload)
    except ValueError:
        return None
""",
        encoding="utf-8",
    )
    scan_json_safe = code_sha_gate.scan_ast_false_negatives(json_loads_py)
    assert scan_json_safe["ok"] is True
    assert scan_json_safe["findings"] == []

    # --- F-04: cu_ledger negative rejection, terminal VM reset, and out-of-order idle sorting ---
    adv_ledger = tmp_path / ".research" / "cu_adv.jsonl"
    for bad_kw in (
        {"cu_delta": -5.0},
        {"cu_remaining": -10.0},
        {"vm_uptime_h": -2.0},
    ):
        with pytest.raises(ValueError):
            cu_ledger.append_entry(
                adv_ledger,
                account="acct1",
                gpu="A100",
                status="running",
                **bad_kw,
            )

    p_neg_cli = subprocess.run(
        [
            sys.executable,
            str(CU_LEDGER),
            "append",
            "--ledger",
            str(adv_ledger),
            "--account",
            "acct1",
            "--gpu",
            "A100",
            "--status",
            "running",
            "--cu-delta",
            "-1.0",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert p_neg_cli.returncode != 0

    # Day 1 reclaimed (22.0h) -> Day 2 new VM running (vm_uptime_h=None) must NOT trigger PRE_EVICTION_DRAIN
    cu_ledger.append_entry(
        adv_ledger,
        account="a1",
        gpu="A100",
        status="running",
        vm_uptime_h=22.0,
        timestamp="2026-12-05T20:00:00Z",
    )
    cu_ledger.append_entry(
        adv_ledger,
        account="a1",
        gpu="A100",
        status="reclaimed",
        vm_uptime_h=22.0,
        timestamp="2026-12-05T20:10:00Z",
    )
    cu_ledger.append_entry(
        adv_ledger,
        account="a1",
        gpu="A100",
        status="running",
        vm_uptime_h=None,
        timestamp="2026-12-06T08:00:00Z",
    )

    # Out-of-order idle backfill (02:00, 02:15, then backfilled 02:05) must still trigger 15m stoploss alert
    cu_ledger.append_entry(
        adv_ledger,
        account="a2",
        gpu="G4",
        status="idle",
        timestamp="2026-12-06T02:00:00Z",
    )
    cu_ledger.append_entry(
        adv_ledger,
        account="a2",
        gpu="G4",
        status="idle",
        timestamp="2026-12-06T02:15:00Z",
    )
    cu_ledger.append_entry(
        adv_ledger,
        account="a2",
        gpu="G4",
        status="idle",
        timestamp="2026-12-06T02:05:00Z",
    )

    adv_sum = cu_ledger.summarize_ledger(adv_ledger)
    assert "PRE_EVICTION_DRAIN" not in adv_sum["alerts"]
    assert adv_sum["pre_eviction_drain_alerts"] == []
    assert "IDLE_HOLD_STOPLOSS_ALERT" in adv_sum["alerts"]
    assert adv_sum["idle_hold_stoploss_alerts"][0]["account"] == "a2"
    assert adv_sum["idle_hold_stoploss_alerts"][0]["duration_min"] == pytest.approx(15.0)
