"""Adversarial offline tests for llm-research auto-update check & safe one-click updater."""

from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import time
import zipfile
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import update_plugin  # noqa: E402

ENSURE_HOOK = SCRIPTS_DIR / "ensure_global_rules.py"
INSTALL_SH = SCRIPTS_DIR / "install.sh"
UPDATE_PY = SCRIPTS_DIR / "update_plugin.py"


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


def _copy_plugin_tree(dst: Path) -> None:
    dst.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "rsync",
            "-a",
            "--exclude=.git",
            "--exclude=__pycache__",
            "--exclude=.pytest_cache",
            "--exclude=.install-meta.json",
            f"{REPO_ROOT}/",
            f"{dst}/",
        ],
        check=True,
    )


def _init_bare_and_work_repo(tmp_path: Path) -> tuple[Path, Path, str]:
    bare = tmp_path / "origin.git"
    bare.mkdir()
    _git(bare, "init", "--bare", "--initial-branch=main")

    work = tmp_path / "work_repo"
    _copy_plugin_tree(work)
    _git(work, "init", "--initial-branch=main")
    _git(work, "remote", "add", "origin", bare.as_uri())
    _git(work, "add", "-A")
    _git(work, "commit", "-m", "initial v1")
    _git(work, "push", "-u", "origin", "main")
    sha1 = _git(work, "rev-parse", "HEAD")
    return bare, work, sha1


def _run_ensure_hook(plugin_root: Path, gemini_home: Path, extra_env: dict[str, str] | None = None) -> dict[str, Any]:
    env = os.environ.copy()
    env["PLUGIN_ROOT"] = str(plugin_root)
    env["GEMINI_HOME"] = str(gemini_home)
    env["LLM_RESEARCH_UPDATE_CHECK"] = "0"
    if extra_env:
        env.update(extra_env)
    proc = subprocess.run(
        [sys.executable, str(ENSURE_HOOK)],
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    return json.loads(proc.stdout)


def test_normalize_repo_url_and_github_slug():
    assert (
        update_plugin.normalize_repo_url("git@github.com:Robin9989Law/llm-research.git")
        == "https://github.com/Robin9989Law/llm-research.git"
    )
    assert (
        update_plugin.normalize_repo_url("ssh://git@github.com/Robin9989Law/llm-research.git")
        == "https://github.com/Robin9989Law/llm-research.git"
    )
    assert (
        update_plugin.normalize_repo_url("https://github.com/Robin9989Law/llm-research/")
        == "https://github.com/Robin9989Law/llm-research"
    )
    assert update_plugin.normalize_repo_url("file:///tmp/bare.git") == "file:///tmp/bare.git"

    assert update_plugin.extract_github_owner_repo("git@github.com:Robin9989Law/llm-research.git") == (
        "Robin9989Law",
        "llm-research",
    )
    assert update_plugin.extract_github_owner_repo("file:///tmp/bare.git") is None


def test_install_sh_records_meta_and_normalizes_ssh_remote(tmp_path: Path):
    work = tmp_path / "ssh_repo"
    _copy_plugin_tree(work)
    _git(work, "init", "--initial-branch=main")
    _git(work, "remote", "add", "origin", "git@github.com:Robin9989Law/llm-research.git")
    _git(work, "add", "-A")
    _git(work, "commit", "-m", "init ssh remote")
    head_sha = _git(work, "rev-parse", "HEAD")

    gem = tmp_path / "gemini_home"
    env = os.environ.copy()
    env["GEMINI_HOME"] = str(gem)
    env["PATH"] = f"{Path(sys.executable).parent}:/usr/bin:/bin"

    subprocess.run(["bash", str(work / "scripts" / "install.sh")], env=env, check=True)

    plugin_dst = gem / "config" / "plugins" / "llm-research"
    meta_dst = plugin_dst / ".install-meta.json"
    cache_meta = gem / "cache" / "llm-research" / "install-meta.json"
    assert meta_dst.is_file()
    assert cache_meta.is_file()

    meta = json.loads(meta_dst.read_text(encoding="utf-8"))
    manifest = json.loads((work / "plugin.json").read_text(encoding="utf-8"))
    assert meta["installed_commit"] == head_sha
    assert meta["installed_version"] == manifest["version"]
    assert meta["repo_url"] == "https://github.com/Robin9989Law/llm-research.git"
    assert meta["branch"] == "main"
    assert meta["install_mode"] == "rsync"

    if shutil.which("agy"):
        subprocess.run(["agy", "plugin", "validate", str(plugin_dst), "--strict"], check=True)


def test_session_start_injects_update_notice_and_respects_dismiss_and_match(tmp_path: Path):
    _, work, sha1 = _init_bare_and_work_repo(tmp_path)
    gem = tmp_path / "gem"
    env = os.environ.copy()
    env["GEMINI_HOME"] = str(gem)
    env["PATH"] = f"{Path(sys.executable).parent}:/usr/bin:/bin"
    subprocess.run(["bash", str(work / "scripts" / "install.sh")], env=env, check=True)

    plugin_dst = gem / "config" / "plugins" / "llm-research"
    state_file = gem / "cache" / "llm-research" / "update-state.json"

    # Remove global rule once to test combined global-rule + update systemMessage
    rule_dst = gem / "config" / "rules" / "epistemic-discipline.md"
    rule_dst.unlink()

    sha2 = "a" * 40
    update_plugin.write_json_atomic(
        state_file,
        {
            "schema_version": 1,
            "repo_url": "file:///dummy",
            "branch": "main",
            "remote_commit": sha2,
            "remote_checked_at": time.time(),
            "last_attempt_at": time.time(),
            "last_error": None,
            "dismissed_commit": None,
        },
    )

    payload = _run_ensure_hook(plugin_dst, gem)
    msg = payload["injectSteps"][0]["systemMessage"]["systemMessage"]
    assert "epistemic-discipline.md" in msg
    assert sha1[:7] in msg
    assert sha2[:7] in msg
    assert "--apply" in msg
    assert "--dismiss" in msg
    assert "确认" in msg and "静默覆盖" in msg

    # Dismiss current remote commit -> SessionStart becomes quiet {}
    subprocess.run(
        [
            sys.executable,
            str(plugin_dst / "scripts" / "update_plugin.py"),
            "--dismiss",
            "--plugin-root",
            str(plugin_dst),
            "--gemini-home",
            str(gem),
        ],
        check=True,
    )
    assert _run_ensure_hook(plugin_dst, gem) == {}

    # A newer commit sha3 supersedes the dismissed sha2 -> prompts again
    sha3 = "b" * 40
    state_data = update_plugin.read_json_file(state_file)
    state_data["remote_commit"] = sha3
    update_plugin.write_json_atomic(state_file, state_data)
    payload_new = _run_ensure_hook(plugin_dst, gem)
    assert sha3[:7] in payload_new["injectSteps"][0]["systemMessage"]["systemMessage"]

    # Matching installed_commit -> no prompt
    state_data["remote_commit"] = sha1
    state_data["dismissed_commit"] = None
    update_plugin.write_json_atomic(state_file, state_data)
    assert _run_ensure_hook(plugin_dst, gem) == {}


def test_git_ahead_of_remote_does_not_false_alert(tmp_path: Path):
    _, work, sha1 = _init_bare_and_work_repo(tmp_path)
    (work / "local_only.txt").write_text("ahead", encoding="utf-8")
    _git(work, "add", "local_only.txt")
    _git(work, "commit", "-m", "local ahead commit")

    gem = tmp_path / "gem"
    state_file = gem / "cache" / "llm-research" / "update-state.json"
    update_plugin.write_json_atomic(
        state_file,
        {
            "schema_version": 1,
            "remote_commit": sha1,
            "remote_checked_at": time.time(),
            "last_attempt_at": time.time(),
            "last_error": None,
            "dismissed_commit": None,
        },
    )
    assert update_plugin.get_pending_update_notice(work, gemini_home=gem, state_file=state_file) is None


def test_background_spawn_debounce_interval_disable_and_lock(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    gem = tmp_path / "gem"
    state_file = gem / "cache" / "llm-research" / "update-state.json"
    cache_dir = gem / "cache" / "llm-research"
    spawned: list[list[str]] = []

    def fake_popen(cmd, **kwargs):
        assert kwargs.get("start_new_session") is True
        assert kwargs.get("stdin") is subprocess.DEVNULL
        assert kwargs.get("stdout") is subprocess.DEVNULL
        assert kwargs.get("stderr") is subprocess.DEVNULL
        spawned.append(list(cmd))
        return object()

    monkeypatch.setattr(update_plugin.subprocess, "Popen", fake_popen)

    # Disabled via env -> no spawn
    monkeypatch.setenv("LLM_RESEARCH_UPDATE_CHECK", "0")
    assert update_plugin.maybe_spawn_background_check(REPO_ROOT, gem, state_file, now=1000.0) is False
    assert spawned == []

    # Enabled + empty state -> spawns once
    monkeypatch.delenv("LLM_RESEARCH_UPDATE_CHECK", raising=False)
    assert update_plugin.maybe_spawn_background_check(REPO_ROOT, gem, state_file, now=1000.0) is True
    assert len(spawned) == 1
    assert "--background" in spawned[0]

    # Within 300s debounce -> does not spawn
    assert update_plugin.maybe_spawn_background_check(REPO_ROOT, gem, state_file, now=1200.0) is False
    assert len(spawned) == 1

    # Past 300s debounce (and no remote_checked_at yet, simulating failed attempt) -> retries
    assert update_plugin.maybe_spawn_background_check(REPO_ROOT, gem, state_file, now=1400.0) is True
    assert len(spawned) == 2

    # Fresh remote_checked_at within 3600s interval -> does not spawn even past 300s debounce
    state = update_plugin.read_json_file(state_file)
    state["remote_checked_at"] = 1400.0
    update_plugin.write_json_atomic(state_file, state)
    assert update_plugin.maybe_spawn_background_check(REPO_ROOT, gem, state_file, now=2000.0) is False

    # Active lock held by another worker -> skips spawn
    with update_plugin._acquire_nonblocking_lock(cache_dir / "update-check.lock") as locked:
        assert locked is True
        assert update_plugin.maybe_spawn_background_check(REPO_ROOT, gem, state_file, now=9000.0) is False


def test_remote_check_against_local_bare_repo_and_error_fallback(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    bare, work, sha1 = _init_bare_and_work_repo(tmp_path)
    gem = tmp_path / "gem"
    env = os.environ.copy()
    env["GEMINI_HOME"] = str(gem)
    env["PATH"] = f"{Path(sys.executable).parent}:/usr/bin:/bin"
    subprocess.run(["bash", str(work / "scripts" / "install.sh")], env=env, check=True)
    plugin_dst = gem / "config" / "plugins" / "llm-research"

    # Push commit c2 to bare origin
    (work / "CHANGELOG_TEST.md").write_text("v2\n", encoding="utf-8")
    _git(work, "add", "CHANGELOG_TEST.md")
    _git(work, "commit", "-m", "v2 commit")
    _git(work, "push", "origin", "main")
    sha2 = _git(work, "rev-parse", "HEAD")
    assert sha2 != sha1

    res = update_plugin.check_for_updates(plugin_dst, gemini_home=gem)
    assert res["ok"] is True
    assert res["installed_commit"] == sha1
    assert res["remote_commit"] == sha2
    assert res["update_available"] is True

    # Failure preserves prior remote_commit and records last_error without crashing --background
    bad_meta = json.loads((plugin_dst / ".install-meta.json").read_text(encoding="utf-8"))
    bad_meta["repo_url"] = (tmp_path / "nonexistent.git").as_uri()
    update_plugin.write_json_atomic(plugin_dst / ".install-meta.json", bad_meta)

    fail_res = update_plugin.check_for_updates(plugin_dst, gemini_home=gem)
    assert fail_res["ok"] is False
    assert fail_res["remote_commit"] == sha2
    state = update_plugin.read_json_file(update_plugin.resolve_state_file(gemini_home=gem))
    assert state["remote_commit"] == sha2
    assert state["last_error"]

    # GitHub API fallback when git ls-remote fails
    monkeypatch.setattr(
        update_plugin,
        "fetch_remote_commit_via_git",
        lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("git blocked")),
    )
    sha_api = "c" * 40

    class _FakeResp:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self) -> bytes:
            return json.dumps({"sha": sha_api}).encode("utf-8")

    monkeypatch.setattr(update_plugin.urllib.request, "urlopen", lambda *a, **kw: _FakeResp())
    assert update_plugin.fetch_remote_main_commit("https://github.com/Robin9989Law/llm-research.git") == sha_api


def test_apply_update_end_to_end_with_rule_backup_and_archive_fallback(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    bare, work, sha1 = _init_bare_and_work_repo(tmp_path)
    gem = tmp_path / "gem"
    env = os.environ.copy()
    env["GEMINI_HOME"] = str(gem)
    env["PATH"] = f"{Path(sys.executable).parent}:/usr/bin:/bin"
    subprocess.run(["bash", str(work / "scripts" / "install.sh")], env=env, check=True)

    plugin_dst = gem / "config" / "plugins" / "llm-research"
    rule_dst = gem / "config" / "rules" / "epistemic-discipline.md"
    old_rule = rule_dst.read_text(encoding="utf-8")

    # Commit v2 to bare repo with updated version, updated global rule, and new marker file
    manifest = json.loads((work / "plugin.json").read_text(encoding="utf-8"))
    manifest["version"] = "9.9.9"
    (work / "plugin.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    (work / "global-rules" / "epistemic-discipline.md").write_text(
        old_rule + "\n# Updated rule v2\n", encoding="utf-8"
    )
    (work / "NEW_FEATURE_MARKER.txt").write_text("updated\n", encoding="utf-8")
    _git(work, "add", "-A")
    _git(work, "commit", "-m", "release 9.9.9")
    _git(work, "push", "origin", "main")
    sha2 = _git(work, "rev-parse", "HEAD")

    # Pre-seed pending update state
    state_file = update_plugin.resolve_state_file(gemini_home=gem)
    update_plugin.write_json_atomic(
        state_file,
        {
            "schema_version": 1,
            "repo_url": bare.as_uri(),
            "branch": "main",
            "remote_commit": sha2,
            "remote_checked_at": time.time(),
            "last_attempt_at": time.time(),
            "last_error": None,
            "dismissed_commit": None,
        },
    )

    proc = subprocess.run(
        [
            sys.executable,
            str(plugin_dst / "scripts" / "update_plugin.py"),
            "--apply",
            "--gemini-home",
            str(gem),
            "--json",
        ],
        capture_output=True,
        text=True,
        env=env,
    )
    assert proc.returncode == 0, f"rc={proc.returncode} stdout={proc.stdout} stderr={proc.stderr}"
    apply_res = json.loads(proc.stdout)
    assert apply_res["ok"] is True
    assert apply_res["installed_commit"] == sha2
    assert apply_res["installed_version"] == "9.9.9"
    assert (plugin_dst / "NEW_FEATURE_MARKER.txt").read_text(encoding="utf-8") == "updated\n"

    # Global rule updated AND previous version backed up outside config/rules/
    assert "# Updated rule v2" in rule_dst.read_text(encoding="utf-8")
    backups = list((gem / "config" / "rules-backups").glob("epistemic-discipline.md.bak.*"))
    assert len(backups) == 1
    assert backups[0].read_text(encoding="utf-8") == old_rule

    # SessionStart no longer prompts after update
    assert _run_ensure_hook(plugin_dst, gem) == {}

    # Also test GitHub zip archive fallback in fetch_staging_repo
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w") as zf:
        zf.writestr("llm-research-main/plugin.json", json.dumps({"name": "llm-research", "version": "1.0.0"}))
    zip_bytes = zip_buf.getvalue()

    orig_run = update_plugin.subprocess.run

    def fail_git_clone(cmd, *args, **kwargs):
        if isinstance(cmd, list) and len(cmd) >= 2 and cmd[0] == "git" and cmd[1] == "clone":
            return subprocess.CompletedProcess(cmd, 128, "", "clone failed")
        return orig_run(cmd, *args, **kwargs)

    class _ZipResp:
        def __init__(self):
            self._buf = io.BytesIO(zip_bytes)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, size: int = -1) -> bytes:
            return self._buf.read(size)

    monkeypatch.setattr(update_plugin.subprocess, "run", fail_git_clone)
    monkeypatch.setattr(
        update_plugin.urllib.request,
        "urlopen",
        lambda req, **kw: _ZipResp() if str(req.full_url).endswith(".zip") else (_ for _ in ()).throw(RuntimeError("skip")),
    )
    staging, _ = update_plugin.fetch_staging_repo(
        "https://github.com/Robin9989Law/llm-research.git",
        "main",
        tmp_path / "zip_stage",
    )
    assert (staging / "plugin.json").is_file()


def test_apply_refuses_symlink_and_dirty_git_checkout(tmp_path: Path):
    _, work, _ = _init_bare_and_work_repo(tmp_path)
    gem_sym = tmp_path / "gem_sym"
    plugin_sym = gem_sym / "config" / "plugins" / "llm-research"
    plugin_sym.parent.mkdir(parents=True, exist_ok=True)
    plugin_sym.symlink_to(work)

    res_sym = update_plugin.apply_update(plugin_sym, gemini_home=gem_sym)
    assert res_sym["ok"] is False
    assert res_sym["refused"] is True
    assert res_sym["exit_code"] == 2
    assert "git" in res_sym["error"].lower() and "pull" in res_sym["error"].lower()

    # Dirty .git directory directly at target_dst
    gem_git = tmp_path / "gem_git"
    plugin_git = gem_git / "config" / "plugins" / "llm-research"
    shutil.copytree(work, plugin_git)
    (plugin_git / "DIRTY.txt").write_text("uncommitted", encoding="utf-8")

    res_git = update_plugin.apply_update(plugin_git, gemini_home=gem_git)
    assert res_git["ok"] is False
    assert res_git["refused"] is True
    assert res_git["exit_code"] == 2
    assert "dirty" in res_git["error"].lower() and "pull" in res_git["error"].lower()
    assert (plugin_git / "DIRTY.txt").read_text(encoding="utf-8") == "uncommitted"


def test_apply_rollback_preserves_install_when_staging_validation_fails(tmp_path: Path):
    bare, work, sha1 = _init_bare_and_work_repo(tmp_path)
    gem = tmp_path / "gem"
    env = os.environ.copy()
    env["GEMINI_HOME"] = str(gem)
    env["PATH"] = f"{Path(sys.executable).parent}:/usr/bin:/bin"
    subprocess.run(["bash", str(work / "scripts" / "install.sh")], env=env, check=True)

    plugin_dst = gem / "config" / "plugins" / "llm-research"
    rule_dst = gem / "config" / "rules" / "epistemic-discipline.md"
    before_rule = rule_dst.read_text(encoding="utf-8")

    # Push broken commit (corrupt hooks.json) to bare origin
    (work / "hooks.json").write_text("{broken json", encoding="utf-8")
    (work / "SHOULD_NOT_APPEAR.txt").write_text("bad", encoding="utf-8")
    _git(work, "add", "-A")
    _git(work, "commit", "-m", "broken staging")
    _git(work, "push", "origin", "main")

    res = update_plugin.apply_update(plugin_dst, gemini_home=gem)
    assert res["ok"] is False
    assert res["exit_code"] == 1
    assert "hooks.json" in res["error"]

    # Original installed plugin & global rule remain completely intact
    assert not (plugin_dst / "SHOULD_NOT_APPEAR.txt").exists()
    assert json.loads((plugin_dst / ".install-meta.json").read_text(encoding="utf-8"))["installed_commit"] == sha1
    assert rule_dst.read_text(encoding="utf-8") == before_rule


def test_apply_rollback_when_agy_strict_validate_fails(tmp_path: Path):
    bare, work, sha1 = _init_bare_and_work_repo(tmp_path)
    gem = tmp_path / "gem"
    clean_env = os.environ.copy()
    clean_env["GEMINI_HOME"] = str(gem)
    clean_env["PATH"] = f"{Path(sys.executable).parent}:/usr/bin:/bin"
    subprocess.run(["bash", str(work / "scripts" / "install.sh")], env=clean_env, check=True)
    plugin_dst = gem / "config" / "plugins" / "llm-research"

    (work / "V2_ONLY.txt").write_text("v2", encoding="utf-8")
    _git(work, "add", "-A")
    _git(work, "commit", "-m", "v2")
    _git(work, "push", "origin", "main")

    # Fake agy CLI in PATH that rejects strict validation
    fake_bin = tmp_path / "fake_bin"
    fake_bin.mkdir()
    fake_agy = fake_bin / "agy"
    fake_agy.write_text("#!/bin/sh\necho 'strict validate rejected' >&2\nexit 1\n", encoding="utf-8")
    fake_agy.chmod(0o755)

    fail_env = os.environ.copy()
    fail_env["GEMINI_HOME"] = str(gem)
    fail_env["PATH"] = f"{fake_bin}:{Path(sys.executable).parent}:/usr/bin:/bin"

    proc = subprocess.run(
        [
            sys.executable,
            str(plugin_dst / "scripts" / "update_plugin.py"),
            "--apply",
            "--gemini-home",
            str(gem),
            "--json",
        ],
        capture_output=True,
        text=True,
        env=fail_env,
    )
    assert proc.returncode == 1
    payload = json.loads(proc.stdout)
    assert payload["ok"] is False
    assert "strict validate" in payload["error"]
    assert not (plugin_dst / "V2_ONLY.txt").exists()
    assert json.loads((plugin_dst / ".install-meta.json").read_text(encoding="utf-8"))["installed_commit"] == sha1


def test_status_background_and_unrelated_plugin_root_env(tmp_path: Path):
    bare, work, sha1 = _init_bare_and_work_repo(tmp_path)
    gem = tmp_path / "gem"
    unrelated = tmp_path / "other-plugin"
    unrelated.mkdir()
    (unrelated / "plugin.json").write_text('{"name": "other-plugin"}', encoding="utf-8")

    env = os.environ.copy()
    env["GEMINI_HOME"] = str(gem)
    env["PLUGIN_ROOT"] = str(unrelated)
    env["PATH"] = f"{Path(sys.executable).parent}:/usr/bin:/bin"
    subprocess.run(["bash", str(work / "scripts" / "install.sh")], env=env, check=True)
    plugin_dst = gem / "config" / "plugins" / "llm-research"

    (work / "BUMP.txt").write_text("v2", encoding="utf-8")
    _git(work, "add", "-A")
    _git(work, "commit", "-m", "v2")
    _git(work, "push", "origin", "main")
    sha2 = _git(work, "rev-parse", "HEAD")

    subprocess.run(
        [
            sys.executable,
            str(plugin_dst / "scripts" / "update_plugin.py"),
            "--background",
            "--gemini-home",
            str(gem),
        ],
        env=env,
        check=True,
    )
    status_proc = subprocess.run(
        [
            sys.executable,
            str(plugin_dst / "scripts" / "update_plugin.py"),
            "--status",
            "--gemini-home",
            str(gem),
            "--json",
        ],
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    status = json.loads(status_proc.stdout)
    assert status["installed_commit"] == sha1
    assert status["remote_commit"] == sha2
    assert status["update_available"] is True

    hook_payload = _run_ensure_hook(plugin_dst, gem, extra_env={"PLUGIN_ROOT": str(unrelated)})
    assert sha2[:7] in hook_payload["injectSteps"][0]["systemMessage"]["systemMessage"]


def test_apply_update_archive_zip_fallback_records_commit_in_both_metas(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    _, work, sha1 = _init_bare_and_work_repo(tmp_path)
    gem = tmp_path / "gem"
    env = os.environ.copy()
    env["GEMINI_HOME"] = str(gem)
    env["PATH"] = f"{Path(sys.executable).parent}:/usr/bin:/bin"
    subprocess.run(["bash", str(work / "scripts" / "install.sh")], env=env, check=True)
    plugin_dst = gem / "config" / "plugins" / "llm-research"

    # Point install metadata at a GitHub HTTPS URL so zip fallback activates
    gh_url = "https://github.com/Robin9989Law/llm-research.git"
    meta = json.loads((plugin_dst / ".install-meta.json").read_text(encoding="utf-8"))
    meta["repo_url"] = gh_url
    update_plugin.write_json_atomic(plugin_dst / ".install-meta.json", meta)
    update_plugin.write_json_atomic(gem / "cache" / "llm-research" / "install-meta.json", meta)

    # Build a full plugin zip archive (no .git inside) representing a newer commit
    sha_zip = "d" * 40
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w") as zf:
        for path in work.rglob("*"):
            if ".git" in path.parts or not path.is_file():
                continue
            rel = path.relative_to(work).as_posix()
            zf.writestr(f"llm-research-main/{rel}", path.read_bytes())
        zf.writestr("llm-research-main/ZIP_FALLBACK_OK.txt", "from-zip\n")
    zip_bytes = zip_buf.getvalue()

    state_file = update_plugin.resolve_state_file(gemini_home=gem)
    update_plugin.write_json_atomic(
        state_file,
        {
            "schema_version": 1,
            "repo_url": gh_url,
            "branch": "main",
            "remote_commit": sha_zip,
            "remote_checked_at": time.time(),
            "last_attempt_at": time.time(),
            "last_error": None,
            "dismissed_commit": None,
        },
    )

    orig_run = update_plugin.subprocess.run

    def fail_git_clone(cmd, *args, **kwargs):
        if isinstance(cmd, list) and len(cmd) >= 2 and cmd[0] == "git" and cmd[1] == "clone":
            return subprocess.CompletedProcess(cmd, 128, "", "clone blocked")
        return orig_run(cmd, *args, **kwargs)

    class _BytesResp:
        def __init__(self, data: bytes):
            self._buf = io.BytesIO(data)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, size: int = -1) -> bytes:
            return self._buf.read(size)

    # Case A: archive zip succeeds while GitHub API fails -> falls back to cached state remote_commit
    def fake_urlopen(req, **kwargs):
        if str(req.full_url).endswith(".zip"):
            return _BytesResp(zip_bytes)
        raise RuntimeError("api rate limited")

    monkeypatch.setattr(update_plugin.subprocess, "run", fail_git_clone)
    monkeypatch.setattr(update_plugin.urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(update_plugin.shutil, "which", lambda name: None if name == "agy" else shutil.which(name))

    res = update_plugin.apply_update(plugin_dst, gemini_home=gem, state_file=state_file)
    assert res["ok"] is True, res
    assert res["installed_commit"] == sha_zip
    assert (plugin_dst / "ZIP_FALLBACK_OK.txt").read_text(encoding="utf-8") == "from-zip\n"

    plugin_meta = json.loads((plugin_dst / ".install-meta.json").read_text(encoding="utf-8"))
    cache_meta = json.loads((gem / "cache" / "llm-research" / "install-meta.json").read_text(encoding="utf-8"))
    assert plugin_meta["installed_commit"] == sha_zip
    assert cache_meta["installed_commit"] == sha_zip
    assert plugin_meta["installed_commit"] != sha1
    assert ((plugin_dst / "scripts" / "install.sh").stat().st_mode & 0o111) != 0


def test_git_option_injection_rce_and_branch_validation_blocked(tmp_path: Path):
    sentinel = tmp_path / "PWNED_BY_GIT_OPTION"
    evil_repo = f"--upload-pack=touch {sentinel}"
    evil_branch = "--upload-pack=touch /tmp/nope"

    for bad_url in (evil_repo, "-oProxyCommand=id", "ext::sh -c id", ""):
        with pytest.raises(ValueError):
            update_plugin.validate_repo_url(bad_url)

    for bad_branch in (evil_branch, "-c", "main..dev", "feat@{0}", "a b", "bad/"):
        with pytest.raises(ValueError):
            update_plugin.validate_branch(bad_branch)

    with pytest.raises(ValueError):
        update_plugin.fetch_remote_commit_via_git(evil_repo, "main")
    with pytest.raises(ValueError):
        update_plugin.fetch_staging_repo(evil_repo, "main", tmp_path / "stage_bad")
    assert not sentinel.exists()

    # Poisoned .install-meta.json must also be blocked on --check and --apply
    gem = tmp_path / "gem_poison"
    plugin_dst = gem / "config" / "plugins" / "llm-research"
    _copy_plugin_tree(plugin_dst)
    update_plugin.write_json_atomic(
        plugin_dst / ".install-meta.json",
        {"repo_url": evil_repo, "branch": evil_branch, "installed_commit": "a" * 40},
    )
    check_res = update_plugin.check_for_updates(plugin_dst, gemini_home=gem)
    assert check_res["ok"] is False
    apply_res = update_plugin.apply_update(plugin_dst, gemini_home=gem)
    assert apply_res["ok"] is False
    assert not sentinel.exists()


def test_safe_extract_zip_blocks_symlink_windows_traversal_and_size_bombs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    # 1. Symlink entry (S_IFLNK)
    sym_zip = tmp_path / "symlink.zip"
    with zipfile.ZipFile(sym_zip, "w") as zf:
        zi = zipfile.ZipInfo("llm-research-main/evil_link")
        zi.external_attr = (stat.S_IFLNK | 0o777) << 16
        zf.writestr(zi, "/etc/passwd")
    with pytest.raises(RuntimeError, match="symlink"):
        update_plugin._safe_extract_zip(sym_zip, tmp_path / "out_sym")

    # 2. Windows drive & backslash traversal
    for bad_name in ("C:/evil.txt", r"..\..\win_escape.txt", "/abs/evil.txt", "a/../b"):
        bad_zip = tmp_path / "bad_path.zip"
        with zipfile.ZipFile(bad_zip, "w") as zf:
            zf.writestr(bad_name, "boom")
        with pytest.raises(RuntimeError, match="Unsafe path"):
            update_plugin._safe_extract_zip(bad_zip, tmp_path / "out_bad")

    # 3. Entry count limit
    many_zip = tmp_path / "many.zip"
    with zipfile.ZipFile(many_zip, "w") as zf:
        for idx in range(4):
            zf.writestr(f"llm-research-main/f{idx}.txt", "x")
    monkeypatch.setattr(update_plugin, "MAX_ARCHIVE_FILES", 3)
    with pytest.raises(RuntimeError, match="entry count"):
        update_plugin._safe_extract_zip(many_zip, tmp_path / "out_many")
    monkeypatch.setattr(update_plugin, "MAX_ARCHIVE_FILES", 5000)

    # 4. Uncompressed byte bomb limit
    big_zip = tmp_path / "big.zip"
    with zipfile.ZipFile(big_zip, "w") as zf:
        zf.writestr("llm-research-main/big.txt", "A" * 200)
    monkeypatch.setattr(update_plugin, "MAX_ARCHIVE_UNCOMPRESSED_BYTES", 100)
    with pytest.raises(RuntimeError, match="uncompressed size"):
        update_plugin._safe_extract_zip(big_zip, tmp_path / "out_big")

    # 5. Download stream cap
    monkeypatch.setattr(update_plugin, "MAX_ARCHIVE_BYTES", 50)

    class _OversizedResp:
        headers = {"Content-Length": "200"}

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self, _n: int = -1) -> bytes:
            return b"x" * 200

    monkeypatch.setattr(update_plugin.urllib.request, "urlopen", lambda *a, **kw: _OversizedResp())
    with pytest.raises(RuntimeError, match="Content-Length|maximum size"):
        update_plugin._download_archive_bounded("https://github.com/a/b/archive/refs/heads/main.zip", tmp_path / "dl.zip")


def test_p2_fixes_non_dict_manifest_branch_plumbing_apply_lock_and_locked_check_output(tmp_path: Path):
    # P2-1: Non-dict PLUGIN_ROOT/plugin.json must not crash ensure_global_rules.py
    bad_plugin = tmp_path / "bad_plugin"
    bad_plugin.mkdir()
    (bad_plugin / "plugin.json").write_text("[]", encoding="utf-8")
    gem = tmp_path / "gem_p2"
    payload = _run_ensure_hook(REPO_ROOT, gem, extra_env={"PLUGIN_ROOT": str(bad_plugin)})
    assert "injectSteps" in payload

    # P2-2: LLM_RESEARCH_BRANCH flows through install.sh into .install-meta.json
    work = tmp_path / "branch_repo"
    _copy_plugin_tree(work)
    _git(work, "init", "--initial-branch=release-v2")
    _git(work, "add", "-A")
    _git(work, "commit", "-m", "branch commit")
    env = os.environ.copy()
    env["GEMINI_HOME"] = str(gem)
    env["LLM_RESEARCH_BRANCH"] = "release-v2"
    env["PATH"] = f"{Path(sys.executable).parent}:/usr/bin:/bin"
    subprocess.run(["bash", str(work / "scripts" / "install.sh")], env=env, check=True)
    plugin_dst = gem / "config" / "plugins" / "llm-research"
    meta = json.loads((plugin_dst / ".install-meta.json").read_text(encoding="utf-8"))
    assert meta["branch"] == "release-v2"

    # P2-4a: Concurrent --apply blocked by apply.lock
    cache_dir = update_plugin.resolve_cache_dir(gem)
    with update_plugin._acquire_nonblocking_lock(cache_dir / "apply.lock") as locked:
        assert locked is True
        res = update_plugin.apply_update(plugin_dst, gemini_home=gem)
        assert res["ok"] is False
        assert res["refused"] is True
        assert "already in progress" in res["error"]

    # P2-4b: Locked --check prints skip message instead of local=None, remote=None
    with update_plugin._acquire_nonblocking_lock(cache_dir / "update-check.lock") as locked:
        assert locked is True
        out_buf = io.StringIO()
        with contextlib.redirect_stdout(out_buf):
            rc = update_plugin.main(
                ["--check", "--plugin-root", str(plugin_dst), "--gemini-home", str(gem)]
            )
    assert rc == 0
    assert "Skipped update check" in out_buf.getvalue()
    assert "None" not in out_buf.getvalue()


def test_validate_staging_dir_requires_redline_guardrails_hooks(tmp_path: Path):
    staging = tmp_path / "staging"
    _copy_plugin_tree(staging)
    update_plugin.validate_staging_dir(staging)

    hooks_path = staging / "hooks.json"
    hooks_data = json.loads(hooks_path.read_text(encoding="utf-8"))

    # Missing llm-research-redline-guardrails -> raises
    missing = {k: v for k, v in hooks_data.items() if k != "llm-research-redline-guardrails"}
    hooks_path.write_text(json.dumps(missing), encoding="utf-8")
    with pytest.raises(RuntimeError, match="guardrails"):
        update_plugin.validate_staging_dir(staging)

    # Empty PreToolUse list -> raises
    empty_pre = json.loads(json.dumps(hooks_data))
    empty_pre["llm-research-redline-guardrails"]["PreToolUse"] = []
    hooks_path.write_text(json.dumps(empty_pre), encoding="utf-8")
    with pytest.raises(RuntimeError, match="guardrails"):
        update_plugin.validate_staging_dir(staging)

    # Empty PreInvocation list -> raises
    empty_inv = json.loads(json.dumps(hooks_data))
    empty_inv["llm-research-redline-guardrails"]["PreInvocation"] = []
    hooks_path.write_text(json.dumps(empty_inv), encoding="utf-8")
    with pytest.raises(RuntimeError, match="PreInvocation"):
        update_plugin.validate_staging_dir(staging)

    for script_rel in ("scripts/session_rotate.py", "scripts/code_sha_gate.py", "scripts/cu_ledger.py"):
        assert script_rel in update_plugin.REQUIRED_MANIFEST_FILES
