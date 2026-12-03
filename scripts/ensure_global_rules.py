#!/usr/bin/env python3
"""SessionStart hook: ensure epistemic-discipline.md exists as an Antigravity global rule."""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path


def main() -> int:
    plugin_root = Path(os.environ.get("PLUGIN_ROOT") or Path(__file__).resolve().parent.parent)
    src = plugin_root / "global-rules" / "epistemic-discipline.md"
    gemini_home = Path(os.environ.get("GEMINI_HOME") or (Path.home() / ".gemini"))
    dst = gemini_home / "config" / "rules" / "epistemic-discipline.md"

    if not src.is_file() or dst.exists() or dst.is_symlink():
        print("{}")
        return 0

    tmp: Path | None = None
    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
        tmp = dst.with_name(f".{dst.name}.tmp.{os.getpid()}")
        shutil.copyfile(src, tmp)
        os.replace(tmp, dst)
        tmp = None
        payload = {
            "injectSteps": [
                {
                    "systemMessage": {
                        "systemMessage": (
                            f"[llm-research] Installed global rule `epistemic-discipline.md` to {dst}."
                        )
                    }
                }
            ]
        }
        print(json.dumps(payload, ensure_ascii=False))
    except Exception:
        if tmp is not None:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
        print("{}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
