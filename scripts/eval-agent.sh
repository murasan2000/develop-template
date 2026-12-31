#!/usr/bin/env bash
#
# エージェントの評価を手で実行する（ADR-0016）。本物の Gemini を呼ぶので、料金と時間がかかる。
#
#   ./scripts/eval-agent.sh                      # 全タスクを 3 回ずつ
#   ./scripts/eval-agent.sh --case weekday       # 1 つだけ
#   ./scripts/eval-agent.sh --repeat 1 --verbose # 返答も見る
#
# 環境変数ファイルを uv に読ませる理由は dev-api.sh と同じ（鍵の値を Claude に見せない）。
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root/api"

env_args=()
if [ -f "$root/.env" ]; then
  env_args=(--env-file "$root/.env")
else
  echo "[eval-agent] $root/.env が無いため既定値で実行します（GOOGLE_API_KEY 未設定）" >&2
fi

exec uv run "${env_args[@]}" python -m evals "$@"
