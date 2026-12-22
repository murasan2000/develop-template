#!/usr/bin/env python3
"""format-on-edit.py の回帰テスト。

    python3 .claude/hooks/test_format_on_edit.py

ファイルの振り分け（どのツールで扱うか / 手を出さないか）だけを確かめる。
実際の整形はツールの有無に依存するため、ここでは検査しない。
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]

spec = importlib.util.spec_from_file_location("format_on_edit", HERE / "format-on-edit.py")
if spec is None or spec.loader is None:
    raise SystemExit("format-on-edit.py を読み込めません")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)

CASES: list[tuple[str, str | None]] = [
    ("api/app/config.py", "python"),
    ("api/tests/test_api.py", "python"),
    ("web/src/App.tsx", "web"),
    ("web/src/hooks/useChat.ts", "web"),
    ("web/src/App.css", "prettier"),
    ("docs/adr/README.md", "prettier"),
    (".github/workflows/ci.yml", "prettier"),
    # 依存・生成物・プロジェクト外には手を出さない
    ("web/node_modules/react/index.js", None),
    ("api/.venv/lib/x.py", None),
    ("web/dist/assets/index.js", None),
    ("/etc/passwd", None),
    # 対象外の拡張子
    ("api/uv.lock", None),
    ("scripts/dev-api.sh", None),
]


def main() -> None:
    failures = 0
    for rel, expected in CASES:
        path = Path(rel) if rel.startswith("/") else ROOT / rel
        got = mod.classify(path, ROOT)
        if got != expected:
            failures += 1
            print(f"FAIL {rel}: expected {expected}, got {got}")
    print(f"{len(CASES)} cases, {failures} failures")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
