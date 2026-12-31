# ADR-0007: Claude のガードレールを permissions と PreToolUse フックの 2 段で組む

- Status: Amended by [ADR-0010](0010-dev-operating-model.md)（auto mode の前提）
- Date: 2026-12-21（決定自体は初期実装時。記録のみこの日）

## Context

Claude に毎回確認を求めると、作業が進まずトークンも無駄になる。
一方で、取り返しのつかない操作（秘密情報の読み出し、force push、ホストの破壊）は確実に止めたい。
`settings.json` は厳密 JSON でコメントを書けないため、意図の置き場がここになる。

## Decision

### permissions（`.claude/settings.json`）

- **allow**: ファイル編集（`Edit` / `Write`）と、テスト・lint・ビルド・git / gh の大半。
  最終的に PR で人間がレビューするため、この粒度の操作は都度確認しない。
- **ask**: 次の 4 種類は毎回確認する。
  - 依存の増減（`uv add` 等）: インストールスクリプト経由でコードが実行され得るため。
  - `docker`: ホスト側のリソースを動かすため。
  - CI 定義とガードレール自身の編集（`Edit(/.github/workflows/**)` / `Edit(/.claude/**)`）:
    Claude が自分の制限を気づかれずに緩められないようにするため。
    パス指定の `ask` は `allow` の `Edit` / `Write` より先に評価される。
  - 取り消しの効かない git / GitHub 操作（`git reset --hard` / `gh pr merge`）:
    未コミットの作業を消す・main に入れる判断は人間が行う。
- **deny**: ロックファイルの直接編集、`gh secret`、force push。
- パスを対象にするルールは **`Edit(...)` / `Read(...)` だけが効く**。`Write(...)` にパスを書いても
  無視される（パス指定なしの bare `Write` は有効）。
- `ask` は毎回確認が出る。プロンプトで「今後は確認しない」を選んでも `settings.local.json` の
  allow に保存されるだけで、project 側の `ask` は上書きできない。煩わしい項目は
  `settings.json` から外して調整する。
- `enableAllProjectMcpServers` は**書かない**（既定のまま = 対話セッションではサーバごとに確認する）。
  `.mcp.json` に後から足されたサーバが確認なしでつながるのを防ぐため。確認の出ない実行場所も
  あるので、詳細は [docs/mcp.md](../mcp.md)。

### PreToolUse フック（`.claude/hooks/guard-tools.py`）

permissions のパターンで書きにくいものだけを担当する。

1. **フラグの書き方が複数あるもの**: force push（`--force` / `-f` / `--force-with-lease`）、
   再帰 rm（`-r` / `-R` / `--recursive`）。
2. **パスの種類で可否が変わるもの**: `rm -rf node_modules` のようなプロジェクト内の後片付けは通し、
   絶対パス・ホーム・親ディレクトリへの遡りに対する再帰削除だけを止める。
3. **例外を含むパターン**: `.env` 系は原則ブロックするが、`.env.example` のようなひな形は通す
   （permissions のパス指定には否定 `!` が無いため）。

Bash だけでなく `Edit` / `Write` / `Read` も検査する。秘密情報の保護が使ったツールで変わっては
いけないため。シェルのリダイレクトや `sed -i` が Edit ルールを素通りする穴も塞いでいる。

### PostToolUse フック（`.claude/hooks/format-on-edit.py`）

制限ではなく品質のためのフック。`Edit` / `Write` の直後に、**そのファイルだけ**を整形し、
自動修正できる lint 違反を直す（api は ruff、web は prettier + eslint、その他は prettier）。
自動で直せない違反だけを exit 2 で Claude に返し、その場で直させる。
検証コマンドを回して失敗を読む往復を減らし、トークンを節約するのが目的。
mypy / tsc のような全体を見る検査は遅いのでここでは回さず、検証コマンドと CI に任せる。

## Consequences

- フックには回帰テスト（`test_guard_tools.py` / `test_format_on_edit.py`）があり、CI でも回す。ルールを足すときは
  **先にテストへケースを足す**。
- 副作用として、コマンド文字列に `.env` というトークンが現れるだけでブロックされる。
  その場合は Bash ではなく `Write` ツールで書くか、`.env` を読むスクリプト
  （例: `scripts/dev-api.sh`）を経由する。
- このガードレールは Claude の「うっかり」を止めるもので、悪意のある回避までは想定しない。
  それを防ぐ層は devcontainer による隔離（[ADR-0001](0001-dev-environment.md)）が担う。

## Alternatives

- **すべて確認する（既定のまま）**: 安全だが、確認のたびに作業が止まり、個人開発では回らない。
- **すべて許可する（`--dangerously-skip-permissions`）**: 隔離された環境ならあり得るが、
  秘密情報の保護までは外したくない。
