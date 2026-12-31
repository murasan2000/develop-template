# 計画: 副作用のある操作の承認

## ゴール

[docs/features/tool-approval.md](../features/tool-approval.md)

## 現状調査

- `api/app/services/policy/tools.py`: 副作用のあるツールは `NEEDS_APPROVAL` になる。
  `agents/skills.py` の `_PolicyFilter` が、それをモデルに見せていない。
- ADK 2.9 の `FunctionTool` は、確認が要ると実行せずに止まり、`adk_request_confirmation` という
  関数呼び出しのイベントを出す（`tools/function_tool.py`）。同じ ID の `function_response` を
  次のメッセージで渡すと、履歴の呼び出しと突き合わせてから実行する
  （`flows/llm_flows/request_confirmation.py`）。ADK のセッションに残るので、再起動しても続けられる。
- `ChatAgentRuntime.stream_reply` は文字列だけを yield する。承認の要求を流す口が無い。
- `api.py` の `send_message` の中に、ストリーム・部分保存・エラー変換がまとまっている。承認後の
  続きも同じ扱いが要る。
- web の `useChat.sendMessage` も同じ形。`Message` を差し込めば再読み込みでも表示が揃う。

## 契約変更

`docs/api-contract.md` を先に直す。

- `Message.approvals: Approval[]` を足す（無ければ空配列）。承認の要求は、それを出した assistant の
  発言に付く。`done` は `Message` なので、**SSE のイベントの種類は増えない**。
- `POST /api/conversations/{id}/approvals`（応答は SSE。`user` イベントは流れない）
- エージェント層: `stream_reply` は `str | ApprovalRequest` を yield する。`resume` を足す。

## 層ごとの変更

### api/app/services/agents/

- `tools.py`: `RegisteredTool` に、承認カードに出す `title` を足す
- `skills.py`: 承認が要るツールも見せ、実行の直前にポリシーで確認の要否を決める
- `runtime.py`: 確認のイベントを `ApprovalRequest` に変え、`resume` で答えを渡す

### api/（agents を除く）

- `types/approvals.py`、`types/agent_runtime.py`、`types/api.py`
- `services/db/models.py`: `tool_approvals`（新しい表なので、既存の DB の移行は要らない）
- `services/chat/approvals.py`: 確定（`pending` のものだけを更新）と取り消し
- `servers/api.py`: ストリームの処理を共通化し、エンドポイントを足す

### web/

- `api/client.ts` の SSE の読み取りと、`hooks/useChat.ts` のイベント処理を共通化する
- `components/chat/ApprovalCard.tsx` を足し、`MessageBubble` から出す

### どの層にも属さないもの

- 契約、ADR-0015、`docs/SECURITY.md`、`adk-agent-design` スキル

## 進め方

契約 → エージェント層 → api → web の順に、自分で実装する。

## 検証

- `CLAUDE.md` の検証コマンド
- 台本どおりに動く偽のモデルと試験用のツールで API を起動し、受け入れ条件を画面から確かめる

## リスク・未決事項

- ADK の確認の仕組みは experimental。本物の ADK を使うテストで、版を上げたときの変化に気づけるようにする。
- 承認の後、実行の途中で失敗すると、実行されたかどうかは分からない。二重の実行を避け、
  同じ承認のやり直しはさせない。
