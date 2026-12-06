#!/usr/bin/env python3
"""Safe session inspection, UUID verification, archiving, and handoff anchoring CLI.

Pure Python standard library client for Antigravity ``ConversationService``:
- ``inspect``: list active sessions with ``runState``, ``transcript_bytes``,
  ``installed_version`` comparison, and ``needs_rotation`` flags.
- ``verify-ids``: verify target conversation UUIDs exist in ``ListConversations``
  to prevent typo bugs (e.g. ``e664`` vs ``e64a``).
- ``archive``: verify ``RUN_STATE_IDLE`` (unless ``--force``), preserve
  ``annotations.title``, set ``annotations.archived = true`` via
  ``UpdateConversation``, and re-verify. Never calls ``DeleteConversation``.
- ``anchor``: emit a compact repository handoff anchor bounded by ``--max-bytes``.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol

DEFAULT_WARN_BYTES = 350_000
DEFAULT_ANCHOR_MAX_BYTES = 800
DEFAULT_TIMEOUT_SEC = 10


class ConversationServiceError(RuntimeError):
    """Raised when ConversationService configuration or RPC fails."""


class RpcClient(Protocol):
    """Protocol for ConversationService RPC transport (enables clean mocking)."""

    def list_conversations(
        self,
        *,
        project_id: str | None = None,
        include_archived: bool = False,
        page_size: int = 100,
    ) -> list[dict[str, Any]]: ...

    def get_conversation(self, conversation_id: str) -> dict[str, Any]: ...

    def update_conversation(
        self, conversation_id: str, annotations: dict[str, Any]
    ) -> dict[str, Any]: ...


def _normalize_ls_base_url(raw_address: str) -> str:
    addr = raw_address.strip().rstrip("/")
    if not addr:
        raise ConversationServiceError(
            "Missing ANTIGRAVITY_LS_ADDRESS (expected host:port or http://host:port)."
        )
    if "://" not in addr:
        addr = f"http://{addr}"
    parsed = urllib.parse.urlparse(addr)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ConversationServiceError(f"Invalid ANTIGRAVITY_LS_ADDRESS: {raw_address!r}")
    return addr


class ConversationServiceClient:
    """HTTP+JSON client for ``product.v1.ConversationService``."""

    def __init__(
        self,
        ls_address: str | None = None,
        csrf_token: str | None = None,
        timeout: int = DEFAULT_TIMEOUT_SEC,
    ) -> None:
        raw_addr = (
            ls_address if ls_address is not None else os.environ.get("ANTIGRAVITY_LS_ADDRESS", "")
        )
        raw_tok = (
            csrf_token if csrf_token is not None else os.environ.get("ANTIGRAVITY_CSRF_TOKEN", "")
        )
        self.base_url = _normalize_ls_base_url(raw_addr)
        self.csrf_token = raw_tok.strip()
        if not self.csrf_token:
            raise ConversationServiceError("Missing ANTIGRAVITY_CSRF_TOKEN.")
        self.timeout = timeout

    def _call(self, method: str, payload: dict[str, Any]) -> dict[str, Any]:
        if method not in ("ListConversations", "GetConversation", "UpdateConversation"):
            raise ConversationServiceError(f"Disallowed ConversationService method: {method!r}")
        url = f"{self.base_url}/product.v1.ConversationService/{method}"
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=body,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Connect-Protocol-Version": "1",
                "x-antigravity-csrf-token": self.csrf_token,
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace") if exc.fp else str(exc)
            raise ConversationServiceError(
                f"{method} HTTP {exc.code}: {detail[:300]}"
            ) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ConversationServiceError(f"{method} transport error: {exc}") from exc

        try:
            data = json.loads(raw) if raw.strip() else {}
        except (json.JSONDecodeError, ValueError) as exc:
            raise ConversationServiceError(f"{method} returned invalid JSON: {exc}") from exc
        if not isinstance(data, dict):
            raise ConversationServiceError(f"{method} returned non-object JSON.")
        return data

    def list_conversations(
        self,
        *,
        project_id: str | None = None,
        include_archived: bool = False,
        page_size: int = 100,
    ) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        page_token = ""
        for _ in range(50):
            req: dict[str, Any] = {
                "pageSize": page_size,
                "includeArchived": include_archived,
            }
            if project_id:
                req["projectId"] = project_id
            if page_token:
                req["pageToken"] = page_token
            resp = self._call("ListConversations", req)
            batch = resp.get("conversations")
            if isinstance(batch, list):
                results.extend(item for item in batch if isinstance(item, dict))
            next_token = resp.get("nextPageToken")
            if not isinstance(next_token, str) or not next_token:
                break
            page_token = next_token
        return results

    def get_conversation(self, conversation_id: str) -> dict[str, Any]:
        resp = self._call("GetConversation", {"conversationId": conversation_id})
        if isinstance(resp.get("conversation"), dict):
            return resp["conversation"]
        return resp

    def update_conversation(
        self, conversation_id: str, annotations: dict[str, Any]
    ) -> dict[str, Any]:
        resp = self._call(
            "UpdateConversation",
            {"conversationId": conversation_id, "annotations": annotations},
        )
        if isinstance(resp.get("conversation"), dict):
            return resp["conversation"]
        return resp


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


def _read_json_dict(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError, ValueError):
        return {}


def _read_plugin_install_state(
    plugin_root: Path | str | None = None,
    gemini_home: Path | str | None = None,
) -> tuple[str, float | None]:
    root = (
        Path(plugin_root)
        if plugin_root is not None
        else Path(os.path.abspath(__file__)).parent.parent
    )
    eff_home = (
        Path(gemini_home)
        if gemini_home is not None
        else Path(os.environ.get("GEMINI_HOME") or (Path.home() / ".gemini"))
    )
    manifest = _read_json_dict(root / "plugin.json")
    local_meta = _read_json_dict(root / ".install-meta.json")
    cache_meta = _read_json_dict(eff_home / "cache" / "llm-research" / "install-meta.json")

    meta: dict[str, Any] = {}
    if cache_meta and (
        not cache_meta.get("plugin_dst")
        or os.path.abspath(str(cache_meta["plugin_dst"])) == os.path.abspath(str(root))
    ):
        meta.update(cache_meta)
    meta.update(local_meta)

    version = str(manifest.get("version") or meta.get("installed_version") or "unknown")
    installed_ts = _parse_iso_ts(meta.get("installed_at"))
    return version, installed_ts


def _resolve_transcript_bytes(
    conv: dict[str, Any],
    *,
    gemini_home: Path | str | None = None,
    transcript_dir: Path | str | None = None,
) -> int | None:
    cid = str(conv.get("id") or "")
    candidates: list[Path] = []

    for container in (conv, conv.get("state") if isinstance(conv.get("state"), dict) else {}):
        for key in ("transcriptPath", "transcript_path"):
            raw = container.get(key)
            if isinstance(raw, str) and raw.strip():
                candidates.append(Path(raw.strip()))

    if transcript_dir is not None and cid:
        tdir = Path(transcript_dir)
        candidates.extend(
            [
                tdir / cid / ".system_generated" / "logs" / "transcript.jsonl",
                tdir / cid / "transcript.jsonl",
                tdir / f"{cid}.jsonl",
            ]
        )

    eff_home = (
        Path(gemini_home)
        if gemini_home is not None
        else Path(os.environ.get("GEMINI_HOME") or (Path.home() / ".gemini"))
    )
    if cid:
        for flavor in ("antigravity", "antigravity-cli", "antigravity-ide"):
            candidates.append(
                eff_home / flavor / "brain" / cid / ".system_generated" / "logs" / "transcript.jsonl"
            )

    for path in candidates:
        try:
            if path.is_file():
                return path.stat().st_size
        except OSError:
            continue
    return None


def _extract_title(conv: dict[str, Any]) -> str:
    ann = conv.get("annotations")
    if isinstance(ann, dict) and isinstance(ann.get("title"), str) and ann["title"].strip():
        return ann["title"].strip()
    state = conv.get("state")
    if isinstance(state, dict) and isinstance(state.get("summary"), str):
        return state["summary"].strip()
    return ""


def inspect_sessions(
    client: RpcClient,
    *,
    project_id: str | None = None,
    transcript_warn_bytes: int = DEFAULT_WARN_BYTES,
    gemini_home: Path | str | None = None,
    plugin_root: Path | str | None = None,
    transcript_dir: Path | str | None = None,
) -> dict[str, Any]:
    """Inspect active conversations and flag bloat / post-start plugin upgrades."""
    installed_version, installed_ts = _read_plugin_install_state(
        plugin_root=plugin_root, gemini_home=gemini_home
    )
    listed = client.list_conversations(project_id=project_id, include_archived=False)
    sessions: list[dict[str, Any]] = []
    needs_rotation: list[dict[str, Any]] = []

    for item in listed:
        cid = str(item.get("id") or "")
        detail = client.get_conversation(cid) if cid else item
        if not isinstance(detail, dict):
            detail = item

        state = detail.get("state") if isinstance(detail.get("state"), dict) else {}
        meta = detail.get("metadata") if isinstance(detail.get("metadata"), dict) else {}
        run_state = str(state.get("runState") or "RUN_STATE_UNKNOWN")
        title = _extract_title(detail) or _extract_title(item)
        tx_bytes = _resolve_transcript_bytes(
            detail, gemini_home=gemini_home, transcript_dir=transcript_dir
        )
        create_ts = _parse_iso_ts(meta.get("createTime"))
        upgraded_since_start = bool(
            installed_ts is not None and create_ts is not None and installed_ts > create_ts
        )
        bloated = bool(tx_bytes is not None and tx_bytes >= transcript_warn_bytes)
        reasons: list[str] = []
        if bloated:
            reasons.append(f"transcript_bytes({tx_bytes})>={transcript_warn_bytes}")
        if upgraded_since_start:
            reasons.append(f"plugin_upgraded_to_v{installed_version}")

        entry = {
            "id": cid,
            "title": title,
            "runState": run_state,
            "transcript_bytes": tx_bytes,
            "installed_version": installed_version,
            "plugin_upgraded_since_start": upgraded_since_start,
            "needs_rotation": bool(reasons),
            "rotation_reasons": reasons,
        }
        sessions.append(entry)
        if reasons:
            needs_rotation.append(entry)

    return {
        "ok": True,
        "installed_version": installed_version,
        "transcript_warn_bytes": transcript_warn_bytes,
        "active_count": len(sessions),
        "sessions": sessions,
        "needs_rotation": needs_rotation,
    }


def verify_ids(
    client: RpcClient,
    *,
    ids: list[str],
    project_id: str | None = None,
    include_archived: bool = False,
) -> dict[str, Any]:
    """Verify every target UUID exists in ListConversations."""
    listed = client.list_conversations(
        project_id=project_id, include_archived=include_archived
    )
    by_id: dict[str, dict[str, Any]] = {
        str(c.get("id")): c for c in listed if isinstance(c, dict) and c.get("id")
    }
    matched: list[dict[str, str]] = []
    mismatches: list[dict[str, Any]] = []

    for raw_id in ids:
        cid = raw_id.strip()
        if cid in by_id:
            matched.append({"id": cid, "title": _extract_title(by_id[cid])})
        else:
            prefix = cid[:4].lower()
            near = [
                {"id": avail, "title": _extract_title(by_id[avail])}
                for avail in by_id
                if prefix and avail.lower().startswith(prefix)
            ]
            mismatches.append({"id": cid, "near_matches": near})

    return {
        "ok": len(mismatches) == 0 and len(ids) > 0,
        "checked_count": len(ids),
        "matched": matched,
        "mismatches": mismatches,
    }


def archive_sessions(
    client: RpcClient,
    *,
    ids: list[str],
    force: bool = False,
) -> dict[str, Any]:
    """Safely archive idle conversations via UpdateConversation (never DeleteConversation)."""
    archived: list[dict[str, Any]] = []
    refused: list[dict[str, Any]] = []
    errors: list[dict[str, Any]] = []

    for raw_id in ids:
        cid = raw_id.strip()
        if not cid:
            errors.append({"id": raw_id, "error": "Empty conversation id"})
            continue
        try:
            conv = client.get_conversation(cid)
        except Exception as exc:
            errors.append({"id": cid, "error": str(exc)})
            continue

        state = conv.get("state") if isinstance(conv.get("state"), dict) else {}
        run_state = str(state.get("runState") or "RUN_STATE_UNKNOWN")
        if run_state != "RUN_STATE_IDLE" and not force:
            refused.append(
                {
                    "id": cid,
                    "runState": run_state,
                    "reason": f"Session is {run_state} (not RUN_STATE_IDLE); pass --force to override.",
                }
            )
            continue

        existing_ann = conv.get("annotations") if isinstance(conv.get("annotations"), dict) else {}
        new_ann: dict[str, Any] = {"archived": True}
        existing_title = existing_ann.get("title")
        if isinstance(existing_title, str) and existing_title.strip():
            new_ann["title"] = existing_title

        try:
            client.update_conversation(cid, new_ann)
            verified = client.get_conversation(cid)
        except Exception as exc:
            errors.append({"id": cid, "error": str(exc)})
            continue

        ver_ann = verified.get("annotations") if isinstance(verified.get("annotations"), dict) else {}
        if ver_ann.get("archived") is not True:
            errors.append(
                {
                    "id": cid,
                    "error": "Post-archive GetConversation verification failed: annotations.archived is not True.",
                }
            )
            continue

        archived.append(
            {
                "id": cid,
                "title": ver_ann.get("title", new_ann.get("title", "")),
                "runState": run_state,
                "archived": True,
            }
        )

    ok = len(refused) == 0 and len(errors) == 0 and len(archived) == len(ids) and len(ids) > 0
    return {
        "ok": ok,
        "archived": archived,
        "refused": refused,
        "errors": errors,
    }


def _run_git(repo: Path, args: list[str]) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        timeout=5,
        check=False,
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip() or f"exit {proc.returncode}"
        raise RuntimeError(f"git {' '.join(args)} failed: {detail}")
    return proc.stdout.strip()


def _summarize_research_dir(repo: Path) -> list[dict[str, Any]]:
    research_dir = repo / ".research"
    if not research_dir.is_dir():
        return []
    entries: list[dict[str, Any]] = []
    for path in sorted(research_dir.iterdir()):
        if not path.is_file():
            continue
        item: dict[str, Any] = {"file": path.name, "bytes": path.stat().st_size}
        if path.suffix in (".jsonl", ".md", ".txt"):
            try:
                with path.open("r", encoding="utf-8", errors="replace") as fh:
                    item["lines"] = sum(1 for _ in fh)
            except OSError:
                pass
        entries.append(item)
    return entries


def build_anchor(repo_path: Path | str, *, max_bytes: int = DEFAULT_ANCHOR_MAX_BYTES) -> dict[str, Any]:
    """Build a compact handoff anchor payload strictly bounded to <= max_bytes."""
    repo = Path(repo_path)
    head_sha = _run_git(repo, ["rev-parse", "HEAD"])
    branch = _run_git(repo, ["rev-parse", "--abbrev-ref", "HEAD"])
    status_raw = _run_git(repo, ["status", "--short"])
    status_lines = [line for line in status_raw.splitlines() if line.strip()]

    latest_review = ""
    reviews_dir = repo / "reviews"
    if reviews_dir.is_dir():
        review_files = [
            p
            for p in reviews_dir.glob("*.md")
            if p.is_file() and not p.name.lower().endswith("_response.md")
        ]
        if review_files:
            review_files.sort(key=lambda p: (p.stat().st_mtime, p.name), reverse=True)
            latest_review = review_files[0].name

    research_files = _summarize_research_dir(repo)

    payload: dict[str, Any] = {
        "ok": True,
        "branch": branch,
        "head_sha": head_sha,
        "dirty_count": len(status_lines),
        "status_short": status_lines[:10],
        "latest_review": latest_review,
        "research": research_files[:8],
    }

    def _encoded_len(obj: dict[str, Any]) -> int:
        return len(json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))

    def _truncate_utf8(text: str, limit_bytes: int, suffix: str = "") -> str:
        if limit_bytes <= 0 or not text:
            return ""
        if len(text.encode("utf-8")) <= limit_bytes:
            return text
        suf_bytes = suffix.encode("utf-8")
        if len(suf_bytes) >= limit_bytes:
            raw = text.encode("utf-8")[:limit_bytes]
            while raw:
                try:
                    return raw.decode("utf-8")
                except UnicodeDecodeError:
                    raw = raw[:-1]
            return ""
        raw = text.encode("utf-8")[: limit_bytes - len(suf_bytes)]
        while raw:
            try:
                return raw.decode("utf-8") + suffix
            except UnicodeDecodeError:
                raw = raw[:-1]
        return suffix

    def _fit_field(key: str, cap_bytes: int | None, suffix: str) -> None:
        val = str(payload.get(key) or "")
        if not val:
            return
        cur_bytes = len(val.encode("utf-8"))
        excess = _encoded_len(payload) - max_bytes
        if excess <= 0:
            return
        target_bytes = cur_bytes - excess
        if cap_bytes is not None:
            target_bytes = min(cap_bytes, max(0, target_bytes))
        else:
            target_bytes = max(0, target_bytes)
        payload[key] = _truncate_utf8(val, target_bytes, suffix=suffix)
        while _encoded_len(payload) > max_bytes and payload[key]:
            payload[key] = payload[key][:-1]

    # Progressively trim to guarantee serialized JSON stays <= max_bytes (UTF-8 byte-safe)
    while _encoded_len(payload) > max_bytes and payload["status_short"]:
        payload["status_short"].pop()
        payload["status_truncated"] = True
    while _encoded_len(payload) > max_bytes and payload["research"]:
        payload["research"].pop()
        payload["research_truncated"] = True
    if _encoded_len(payload) > max_bytes and len(payload["head_sha"]) > 12:
        payload["head_sha"] = payload["head_sha"][:12]
    if _encoded_len(payload) > max_bytes:
        _fit_field("latest_review", 40, "...")
    if _encoded_len(payload) > max_bytes:
        _fit_field("branch", 24, "...")
    if _encoded_len(payload) > max_bytes:
        _fit_field("latest_review", None, "...")
    if _encoded_len(payload) > max_bytes:
        _fit_field("branch", None, "...")
    for opt_flag in ("research_truncated", "status_truncated"):
        if _encoded_len(payload) > max_bytes and opt_flag in payload:
            del payload[opt_flag]
    if _encoded_len(payload) > max_bytes and len(payload["head_sha"]) > 7:
        payload["head_sha"] = payload["head_sha"][:7]
    if _encoded_len(payload) > max_bytes:
        _fit_field("head_sha", None, "")

    return payload


def _build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--ls-address", default=None, help="Override ANTIGRAVITY_LS_ADDRESS")
    common.add_argument("--csrf-token", default=None, help="Override ANTIGRAVITY_CSRF_TOKEN")
    common.add_argument("--json", action="store_true", help="Emit JSON output")

    parser = argparse.ArgumentParser(
        description="Safe session rotation, UUID verification, archiving, and handoff anchor CLI"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_inspect = sub.add_parser("inspect", parents=[common], help="Inspect active sessions")
    p_inspect.add_argument("--project-id", default=os.environ.get("ANTIGRAVITY_PROJECT_ID", ""))
    p_inspect.add_argument("--transcript-warn-bytes", type=int, default=DEFAULT_WARN_BYTES)
    p_inspect.add_argument("--gemini-home", default=None)
    p_inspect.add_argument("--plugin-root", default=None)
    p_inspect.add_argument("--transcript-dir", default=None)

    p_verify = sub.add_parser("verify-ids", parents=[common], help="Verify conversation UUIDs")
    p_verify.add_argument("--ids", nargs="+", required=True, help="Target conversation UUIDs")
    p_verify.add_argument("--project-id", default=os.environ.get("ANTIGRAVITY_PROJECT_ID", ""))
    p_verify.add_argument("--include-archived", action="store_true")

    p_archive = sub.add_parser("archive", parents=[common], help="Safely archive idle sessions")
    p_archive.add_argument("--ids", nargs="+", required=True, help="Conversation UUIDs to archive")
    p_archive.add_argument("--force", action="store_true", help="Archive even if not RUN_STATE_IDLE")

    p_anchor = sub.add_parser("anchor", parents=[common], help="Build compact git/review anchor")
    p_anchor.add_argument("--repo", required=True, help="Target repository path")
    p_anchor.add_argument("--max-bytes", type=int, default=DEFAULT_ANCHOR_MAX_BYTES)

    return parser


def _print_output(data: dict[str, Any], as_json: bool) -> None:
    if as_json:
        print(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
        return
    print(json.dumps(data, ensure_ascii=False, indent=2))


def main(
    argv: list[str] | None = None,
    *,
    client: RpcClient | None = None,
) -> int:
    args = _build_parser().parse_args(argv)
    try:
        if args.command == "anchor":
            res = build_anchor(args.repo, max_bytes=max(128, int(args.max_bytes)))
            if args.json:
                print(json.dumps(res, ensure_ascii=False, separators=(",", ":")))
            else:
                text = (
                    f"[ANCHOR] {res['branch']}@{res['head_sha'][:12]} "
                    f"dirty={res['dirty_count']} review={res['latest_review'] or 'none'} "
                    f"research={','.join(r['file'] for r in res['research']) or 'none'}"
                )
                encoded = text.encode("utf-8")[: max(128, int(args.max_bytes))]
                print(encoded.decode("utf-8", errors="ignore"))
            return 0

        rpc = client or ConversationServiceClient(
            ls_address=args.ls_address, csrf_token=args.csrf_token
        )
        if args.command == "inspect":
            res = inspect_sessions(
                rpc,
                project_id=args.project_id or None,
                transcript_warn_bytes=args.transcript_warn_bytes,
                gemini_home=args.gemini_home,
                plugin_root=args.plugin_root,
                transcript_dir=args.transcript_dir,
            )
            _print_output(res, args.json)
            return 0

        if args.command == "verify-ids":
            res = verify_ids(
                rpc,
                ids=args.ids,
                project_id=args.project_id or None,
                include_archived=args.include_archived,
            )
            _print_output(res, args.json)
            return 0 if res["ok"] else 1

        if args.command == "archive":
            res = archive_sessions(rpc, ids=args.ids, force=args.force)
            _print_output(res, args.json)
            return 0 if res["ok"] else 1
    except (ConversationServiceError, RuntimeError, OSError) as exc:
        err = {"ok": False, "error": str(exc)}
        print(json.dumps(err, ensure_ascii=False))
        return 1
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
