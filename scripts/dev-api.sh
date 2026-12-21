#!/usr/bin/env bash
#
# devcontainer の中で api を起動する（ADR-0001）。
#
# api の設定は環境変数から読むが、`app/config.py` の env_file は api/ からの相対で
# リポジトリ直下の環境変数ファイルを見ない。そこで uv に読ませる。
# スクリプトにしているのは、Claude がコマンド文字列にそのファイル名を書くと
# ガードレール（ADR-0007）に止められるためで、ここを経由すれば鍵の値を
# Claude の目に触れさせずに起動できる。
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root/api"

env_args=()
if [ -f "$root/.env" ]; then
  env_args=(--env-file "$root/.env")
else
  echo "[dev-api] $root/.env が無いため既定値で起動します（GOOGLE_API_KEY 未設定）" >&2
fi

exec uv run "${env_args[@]}" uvicorn app.servers.api:app --reload --host 0.0.0.0 --port 8000 "$@"
