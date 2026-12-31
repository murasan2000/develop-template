# ADR-0005: LLM の失敗は機械可読な code に分類し、API 層で文言に変換する

- Status: Accepted
- Date: 2026-12-21（決定自体は初期実装時。記録のみこの日）

## Context

- プロバイダが返す生のペイロード（`{'error': {'code': 503, ...}}`）をそのまま画面に出すと、
  ユーザーには意味が分からず、内部情報も漏れる。
- Gemini は混雑時に一時的な `503 UNAVAILABLE` を返す。ADK は `Agent(retry_config=...)` を
  渡さない限りリトライしない。さらに、リトライする場合でも先にエラーイベントを流す。

## Decision

- エージェント層は機械可読な `code` を持つ例外を投げる。**API 層が `app/utils/errors.py` の
  純粋関数でユーザー向けの文言に変換する**（混雑 / レート制限 / 設定ミス / その他）。
  詳細はサーバのログに残す。
- 分類の目的は、**クライアントが「再送を勧めてよいか」を判断できるようにすること**。
  混雑とレート制限は再送で直るが、モデル名の誤りや権限不足は何度送っても直らない。
- `Agent(retry_config=...)` を必ず渡す。
- `error_code` 付きのイベントを見た瞬間に例外にしない。エラーは保持だけして、
  **ストリーム終了時に「テキストが 1 つも出ず、かつエラーを見た」ときだけ**例外にする
  （回復するはずの実行を潰さないため）。

ADK 側の詳細と検証済み API は `.claude/skills/adk-agent-design/SKILL.md` にある。

## Consequences

- 新しい種類の失敗を扱うときは、`errors.py` の分類とテストを足す。
- プロバイダが専用の型や status を持たない失敗（例: API キー未設定で google-genai が投げる
  素の `ValueError`）は、**エージェント層（`runtime.py`）が文言で検出して `code` を付ける**
  （API キー等の未設定は `MISSING_CREDENTIALS` → `model_unavailable`）。プロバイダ固有の
  文言を知るのはエージェント層だけにし、`errors.py` は `code` とクラス名しか見ない。

## Alternatives

- **エージェント層で文言まで作る**: エージェント層が UI の都合を知ることになり、
  層の境界（[ADR-0002](0002-three-layer-contract.md)）が崩れる。
