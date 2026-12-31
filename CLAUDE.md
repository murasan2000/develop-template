# CLAUDE.md

**チャットアプリ開発テンプレート**の開発ガイド。React + FastAPI + Google ADK（Gemini）+ PostgreSQL。
新しいアプリはこれをコピーして始め、アプリ固有の事情はコピー先で追記する。

このファイルは毎ターン読み込まれるため、**守るルールだけ**を書く。
理由・背景は `docs/adr/`（必要なときだけ読む）に置き、ここからリンクする。
迷ったときの判断基準: `docs/PRODUCT.md`（プロダクト原則）/ `docs/DESIGN.md`（設計原則）/
`docs/SECURITY.md`（脅威モデルと既知の穴。認可・外部入力・ツールに触れる変更では必ず読む）。

## 構成

```
api/   FastAPI（Python 3.13 / uv）
  app/servers/api.py      エンドポイント・lifespan
  app/config.py           設定（環境変数を読む唯一の場所）
  app/services/db|chat|files|storage/   永続化・ファイル置き場
  app/services/agents/    AI エージェント（Google ADK）
  app/services/policy/    ツールの宣言と可否の判定
  app/skills/<name>/SKILL.md  アプリのエージェントの Skill
  app/types/  app/utils/  型 / 純粋関数
  tests/                  pytest（LLM・ネットワーク非依存）
  evals/                  エージェントの評価（本物の LLM を呼ぶ。手で実行）
web/   React + TypeScript + Vite
  src/components/ 表示   src/hooks/ 状態と API 呼び出し
  src/api/client.ts       バックエンド呼び出しの集約（SSE 含む）
  src/types/api.ts        画面が使う型（generated.ts の再公開 + SSE の手書き分）
  src/types/generated.ts  API の OpenAPI から生成（手で編集しない）
docs/  api-contract.md（層の間の契約）/ features/（機能仕様）/ plans/（実装計画）/ adr/（設計判断）
      PRODUCT.md / DESIGN.md / SECURITY.md（今の方針）
      guide.html（人が読む、使い方と仕組みの詳細）
scripts/dev-api.sh        devcontainer 内で api を起動する
scripts/eval-agent.sh     エージェントの評価を実行する
scripts/verify/           動作確認のスクリプト（verify スキルが使う）
```

## 起動と検証

開発は devcontainer（`dev` + `db`）の中で行う（[ADR-0001](docs/adr/0001-dev-environment.md)）。

```bash
cp .env.example .env              # GOOGLE_API_KEY を埋める（ホスト側で）
./scripts/dev-api.sh              # api :8000（dev コンテナ内）
cd web && npm run dev             # web :5173（dev コンテナ内）
docker compose up --build         # 本番に近い形の最終確認（ホストから人間が実行）
```

検証コマンド（CI `.github/workflows/ci.yml` と同じ内容。**両方通るのが正常**）:

```bash
cd api && uv run ruff check app/ tests/ evals/ && uv run ruff format --check app/ tests/ evals/ && uv run mypy app/ evals/ && uv run pytest -q
cd web && npm run lint && npm run build && npm run check:api-types
python3 .claude/hooks/test_guard_tools.py && python3 .claude/hooks/test_format_on_edit.py
```

- テストは LLM を呼ばない。エージェント層は `Protocol` 境界でフェイクに差し替え、DB は
  `sqlite+aiosqlite`。API キー無しで全テストが通るのが正常。
- 品質は「型（mypy strict / tsc）+ lint + 契約 + 既存テスト」で担保する。TDD はしない
  （[ADR-0008](docs/adr/0008-feature-driven-flow.md)）。
  既存テストは回帰検知として通し続け、バグを直したときは再発防止のケースを足す。

## アーキテクチャのルール

1. **層を跨ぐ形は `docs/api-contract.md` が唯一の正**。3 層に跨る変更は契約を先に直す。
   片側だけ直して辻褄を合わせない。→ [ADR-0002](docs/adr/0002-three-layer-contract.md)
   `api/app/types/api.py` かエンドポイントを変えたら `cd web && npm run generate:api-types` で
   web の型を作り直す（CI が差分を検査する）。→ [ADR-0012](docs/adr/0012-generated-web-types.md)
2. **`conversations` / `messages`（表示用）と ADK の SessionService（作業記憶）を統合しない**。
   スキーマは SQLAlchemy モデルが正で `create_all`。本番前に Alembic に置き換える。
   → [ADR-0003](docs/adr/0003-two-history-stores.md)
3. **応答は SSE**。開始後の失敗は `event: error`（200 のまま）。部分テキストは必ず保存する。
   `X-Accel-Buffering: no` / `Cache-Control: no-cache` を付ける。
   → [ADR-0004](docs/adr/0004-sse-streaming.md)
4. **ADK エージェントは `adk-agent-design` スキルに従う**（1 エージェント 1 モジュール、
   Runner 組み立ては `runtime.py` だけ、instruction は `prompts.py`、`retry_config` 必須、
   例外を握りつぶさない、`partial=True` だけを流す）。ツールは宣言を付けて `TOOLS` に登録し、
   Skill 経由でだけ渡す。→ [ADR-0014](docs/adr/0014-skill-toolset-and-tool-policy.md)
5. **LLM の生エラーを画面に出さない**。エージェント層は `code` 付き例外を投げ、API 層が
   `app/utils/errors.py` で文言に変換する。→ [ADR-0005](docs/adr/0005-llm-error-translation.md)
6. **フロントは「フック = 状態、コンポーネント = 表示」**。状態管理・UI ライブラリは入れない。
   色は `:root` の CSS 変数で管理し、個別 CSS に生の色コードを書かない。
7. **ファイル実体は `FileStorage` 越しに `storage/<purpose>/<uuid>/<filename>` へ。DB には
   メタデータだけ**。設定値は `app/config.py` に集約。→ [ADR-0006](docs/adr/0006-file-storage.md)
8. **会話・ファイルの取得は `Principal` を渡してリポジトリ層で絞る**。他人のものは 404。
   Principal を決めるのは `app/servers/auth.py` だけ（認証はまだ無く固定値）。
   → [ADR-0013](docs/adr/0013-principal-and-ownership.md)

## コーディング規約

- Python は ruff（`ruff.toml`）+ mypy strict を通す。
- **コメント・docstring は日本語で「なぜ」を書く**（「何を」はコードが語る）。
- 既存のスタイル・粒度に合わせる。新しい抽象を持ち込む前に、似た既存実装を探す。
- 依存の追加は `uv add` / `npm install`。ロックファイルは手で編集しない。
- 直感に反する判断・代替案を捨てた判断をしたら、同じ PR で `docs/adr/` に ADR を足す
  （書き方は `docs/adr/README.md`）。

## 進め方

1. Issue を作る（粒度は `issue-deepdive` スキル）。
2. **`docs/features/<topic>.md` に受け入れ条件と非ゴールを書く**（テンプレートは
   `docs/features/README.md`）。非ゴールに書いたものは実装中に広げない。
3. 3 層に跨るなら `task-planning` スキルで `docs/plans/<topic>.md` を書き、契約の変更有無を
   確定する。自明な修正には使わない。
4. 実装する。既定は自分で順に実装する。契約変更と依存追加を先に済ませる。サブエージェントは
   並列化か読み取りだけの調査に限って使い、commit は自分がまとめて行う
   （[ADR-0010](docs/adr/0010-dev-operating-model.md)）。
5. 上記の検証コマンドを通し、**`verify` スキルで画面から受け入れ条件を確かめる**。
   テストが通っただけでは「動いた」と報告しない。
6. `/code-review` で自己レビューし、セキュリティに関わる変更なら `/security-review` も通す。
7. ブランチ・commit・PR は `git-workflow` スキルに従う（draft PR）。本文に `Closes #N` を書き、
   マージで Issue も閉じるようにする（Issue を完了させない PR だけ `Refs #N`）。
   PR を出すとき、機能ファイルの状態と `docs/features/README.md` の一覧を更新する。
   **使い方・仕組み・構成・設定・スキルを変えたら、同じ PR で `docs/guide.html` も直す**
   （外部リソースと JavaScript を使わない 1 ファイルのまま保つ）。`README.md` には起動・開発・
   コピーに要る最低限だけを書き、詳しい説明はガイドに足す。
8. PR を出したら、CI が緑・競合なし・レビューに答え済みになるまで `steward` スキルに従って
   面倒を見る。main へのマージは人が判断する。

## ガードレール

`.claude/settings.json`（permissions）と `.claude/hooks/guard-tools.py`（PreToolUse）の 2 段。
加えて `format-on-edit.py`（PostToolUse）が編集したファイルを整形・lint し、自動で直せない
違反だけを返してくる。返ってきたらその場で直す。
意図と仕様は [ADR-0007](docs/adr/0007-guardrails.md)。既定のモードは auto
（[ADR-0010](docs/adr/0010-dev-operating-model.md)）。必ず止めたいものは deny とフックで止める。

- フックのルールを足すときは、**先に `test_guard_tools.py` にケースを足す**。
- コマンド文字列に `.env` が現れるだけでブロックされる。ファイルは `Write` ツールで書く。
- `.mcp.json`（開発時の MCP）にサーバを足すときは、先に `docs/mcp.md` を読む。トークンの値は書かない。
- `.claude/hooks/session-start.sh` は Claude Code on the web でだけ依存をインストールする。
