# 機能一覧（Feature List）

FDD（Feature-Driven Development）の考え方を軽く取り入れ、**ユーザーから見た機能単位**で
仕様と進捗を管理する。1 機能 1 ファイル（`<topic>.md`）。経緯は
[ADR-0008](../adr/0008-feature-driven-flow.md)。

| ファイル                   | 役割                                                     | 書く人・タイミング                    |
| -------------------------- | -------------------------------------------------------- | ------------------------------------- |
| `docs/features/<topic>.md` | **何を・どこまで作るか**（受け入れ条件・非ゴール・状態） | 着手前に必ず。短く                    |
| `docs/plans/<topic>.md`    | **どう作るか**（層への分割・契約・並列度）               | 3 層に跨るときだけ `task-planning` で |
| `docs/adr/NNNN-*.md`       | **なぜそう決めたか**                                     | 判断が出たときだけ                    |

## 機能の粒度

- 1 機能 = 1 PR で入る大きさ（目安: 数時間〜2 日）。それより大きければ分ける。
- 名前は「<動作> + <対象>」で書く（例: 「会話をタイトルで検索する」）。
  技術用語（「SSE を導入する」）ではなく、ユーザーにとっての価値で名付ける。

## 状態

`planned`（書いただけ）→ `in-progress`（ブランチを切った）→ `done`（main に入った）。
PR を出すとき、その機能の状態と下の一覧を更新する。

## 一覧

| 機能                                                                       | 状態        | Issue / PR                      | 計画                                 |
| -------------------------------------------------------------------------- | ----------- | ------------------------------- | ------------------------------------ |
| [会話してストリーミングで返答を受け取る](chat.md)                          | done        | —                               | —                                    |
| [ファイルを添付して会話する](file-attachments.md)                          | done        | murasan2000/develop-template#1  | [plan](../plans/file-attachments.md) |
| [アシスタントの返答を外部へ漏らさずに表示する](safe-assistant-markdown.md) | done        | murasan2000/develop-template#9  | —                                    |
| [自分の会話とファイルだけを見られるようにする](data-ownership.md)          | done        | murasan2000/develop-template#16 | —                                    |
| [API と画面の型のずれを自動で検出する](generated-api-types.md)             | done        | murasan2000/develop-template#17 | —                                    |
| [質問に合った手順とツールで答える](agent-skills.md)                        | done        | murasan2000/develop-template#15 | —                                    |
| [エージェントの操作を、実行の前に承認する](tool-approval.md)               | done        | murasan2000/develop-template#15 | [plan](../plans/tool-approval.md)    |
| [エージェントの良し悪しを、変更の前後で比べる](agent-evals.md)             | in-progress | murasan2000/develop-template#15 | —                                    |

## テンプレート

```markdown
# <動作> + <対象>

- 状態: planned | in-progress | done
- Issue: owner/repo#N
- 計画: ../plans/<topic>.md（3 層に跨る場合のみ）
- 契約の変更: あり / なし（ありなら docs/api-contract.md のどこか）

## なぜ

誰が何に困っていて、これで何ができるようになるか（2〜3 行）。

## 受け入れ条件

ユーザーから見て、次ができたら完了。動作確認はこの箇条書きをそのまま手順にする。

1. ...

## 非ゴール

意図的に作らないもの。実装中にスコープを広げないための歯止め。

- ...
```
