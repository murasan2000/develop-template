# ADR-0004: 応答は SSE でストリーミングし、失敗は `event: error` で返す

- Status: Accepted
- Date: 2026-12-21（決定自体は初期実装時。記録のみこの日）

## Context

LLM の応答は数秒〜数十秒かかるため、まとめて返すと体感が悪い。
一方で、ストリームを開始した後は HTTP ステータスを変えられない。

## Decision

- `POST /api/conversations/{id}/messages` は `text/event-stream` を返す。
- ストリーム開始後の失敗は `event: error` で返し、ステータスは 200 のままにする。
- **部分的に受け取ったテキストは必ず保存する**。履歴が欠けるのはユーザーにとって最悪の壊れ方のため。
- `X-Accel-Buffering: no` と `Cache-Control: no-cache` を付ける。プロキシのバッファリングで
  「応答が最後にまとめて届く」事故を防ぐため。

## Consequences

- クライアントは HTTP ステータスだけでなく、ストリーム内の `error` イベントも見る必要がある。
- 間にプロキシ（nginx 等）を挟むときは、バッファリングを切る設定が要る。

## Alternatives

- **WebSocket**: 双方向は不要で、プロキシや認証の扱いが SSE より面倒になる。
- **ポーリング**: 実装は単純だが、遅延とリクエスト数が増える。
