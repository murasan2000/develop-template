#!/usr/bin/env python3
"""PostToolUse フック: 編集されたファイル 1 つだけを整形・lint する。

整形の崩れや自動修正できる lint 違反は、ここで黙って直す。Claude が検証コマンドを
回して、失敗を読み、直して、もう一度回す、という往復（＝トークン）を減らすため。
自動で直せない違反だけを stderr に出して exit 2 で返し、Claude にその場で直させる。

対象をそのファイルに絞るのは速さのため（毎回の編集で走るので、全体を見る mypy や
tsc はここでは回さない。それは検証コマンドと CI の役目）。
ツールが無い環境（依存の未インストールなど）では何もしない。フックの都合で
作業が止まるほうが困るため。
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

TIMEOUT_SEC = 30
PY_SUFFIXES = {".py"}
JS_SUFFIXES = {".ts", ".tsx", ".js", ".jsx", ".mjs"}
PRETTIER_SUFFIXES = JS_SUFFIXES | {".css", ".json", ".md", ".yaml", ".yml", ".html"}


def project_dir() -> Path:
    return Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parents[2])


def classify(path: Path, root: Path) -> str | None:
    """どのツールで扱うかを返す。対象外なら None。"""
    try:
        rel = path.resolve().relative_to(root.resolve())
    except ValueError:
        return None  # プロジェクト外のファイルには手を出さない
    parts = rel.parts
    if any(p in {"node_modules", ".venv", "dist", "build"} for p in parts):
        return None
    if parts[:1] == ("api",) and path.suffix in PY_SUFFIXES:
        return "python"
    if parts[:1] == ("web",) and path.suffix in JS_SUFFIXES:
        return "web"
    if path.suffix in PRETTIER_SUFFIXES:
        return "prettier"
    return None


def run(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd, cwd=cwd, capture_output=True, text=True, timeout=TIMEOUT_SEC, check=False
    )


def prettier(path: Path, root: Path) -> None:
    exe = shutil.which("prettier")
    if exe:
        run([exe, "--write", "--log-level", "warn", str(path)], root)


def handle_python(path: Path, root: Path) -> str | None:
    ruff = root / "api" / ".venv" / "bin" / "ruff"
    if not ruff.exists():
        return None
    run([str(ruff), "format", str(path)], root)
    result = run([str(ruff), "check", "--fix", "--output-format", "concise", str(path)], root)
    return result.stdout.strip() if result.returncode != 0 else None


def handle_web(path: Path, root: Path) -> str | None:
    prettier(path, root)
    eslint = root / "web" / "node_modules" / ".bin" / "eslint"
    if not eslint.exists():
        return None
    result = run([str(eslint), "--fix", "--format", "unix", str(path)], root / "web")
    return result.stdout.strip() if result.returncode != 0 else None


def main() -> None:
    try:
        payload = json.load(sys.stdin)
    except json.JSONDecodeError:
        return
    file_path = (payload.get("tool_input") or {}).get("file_path")
    if not file_path:
        return
    path = Path(file_path)
    root = project_dir()
    kind = classify(path, root)
    if kind is None or not path.exists():
        return

    try:
        if kind == "python":
            problems = handle_python(path, root)
        elif kind == "web":
            problems = handle_web(path, root)
        else:
            prettier(path, root)
            problems = None
    except (OSError, subprocess.TimeoutExpired):
        return

    if problems:
        print(
            f"{path} に自動修正できない lint 違反があります。直してください:\n{problems}",
            file=sys.stderr,
        )
        sys.exit(2)


if __name__ == "__main__":
    main()
