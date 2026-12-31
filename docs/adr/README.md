# Architecture Decision Records

「なぜこうなっているか」を 1 決定 1 ファイルで残す場所。

`CLAUDE.md` には**守るべきルールだけ**を書き、理由はここへリンクする。
`CLAUDE.md` は毎ターン読み込まれるため、背景説明まで載せるとトークンを常に消費し続ける。
ADR は必要なときだけ読まれる。

## いつ書くか

次のどれかに当てはまる判断をしたら、実装と同じ PR で ADR を足す。

- 後から「なぜこうした？」と聞かれそうな、直感に反する選択（例: 履歴を 2 系統持つ）
- 代替案を比べて捨てた選択（捨てた理由が残らないと、同じ検討が繰り返される）
- 守らないと壊れる約束事（層の境界、セキュリティ上の制約）

ライブラリのバージョンを上げた、関数を分けた、程度の判断には書かない。

## 書き方

- ファイル名: `NNNN-<kebab-case-title>.md`（番号は連番、欠番を作らない）
- 一度 `Accepted` にした ADR の本文は書き換えない。判断を変えるときは新しい ADR を
  書き、古いほうの Status を `Superseded by ADR-NNNN`（全体を置き換える）か
  `Amended by ADR-NNNN`（一部だけを改訂する）にする（判断の履歴を残すため）。
- 長さは 1 画面に収まる程度。詳細な手順は README やスキルに置き、ADR は判断に集中する。

```markdown
# ADR-NNNN: タイトル

- Status: Proposed | Accepted | Amended by ADR-NNNN | Superseded by ADR-NNNN
- Date: YYYY-MM-DD

## Context

何が問題で、どんな制約があったか。

## Decision

何をすると決めたか。ルールとして読める形で書く。

## Consequences

得るもの・失うもの・今後やらなければならないこと。

## Alternatives

検討して採らなかった案と、その理由。
```

## 一覧

| No.                                           | タイトル                                                                        | Status          |
| --------------------------------------------- | ------------------------------------------------------------------------------- | --------------- |
| [0001](0001-dev-environment.md)               | 開発環境は compose ベースの devcontainer で、Claude を隔離して動かす            | Amended by 0010 |
| [0002](0002-three-layer-contract.md)          | web / api / agent の 3 層と、`api-contract.md` を唯一の契約にする               | Amended by 0012 |
| [0003](0003-two-history-stores.md)            | 会話履歴を「アプリの表示用」と「ADK の作業記憶」の 2 系統で持つ                 | Accepted        |
| [0004](0004-sse-streaming.md)                 | 応答は SSE でストリーミングし、失敗は `event: error` で返す                     | Accepted        |
| [0005](0005-llm-error-translation.md)         | LLM の失敗は機械可読な code に分類し、API 層で文言に変換する                    | Accepted        |
| [0006](0006-file-storage.md)                  | ファイル実体は `FileStorage` 越しの置き場に、DB にはメタデータだけ              | Accepted        |
| [0007](0007-guardrails.md)                    | Claude のガードレールを permissions と PreToolUse フックの 2 段で組む           | Amended by 0010 |
| [0008](0008-feature-driven-flow.md)           | 機能単位の仕様（FDD 風）で進め、TDD は採らない                                  | Accepted        |
| [0009](0009-trust-boundaries.md)              | エージェントの信頼の境界と、基盤とアプリの守りの分担                            | Accepted        |
| [0010](0010-dev-operating-model.md)           | 開発時のエージェントの運用モデル（Skill 中心・クラウドで無人・検証と自動化）    | Accepted        |
| [0011](0011-app-agent-architecture.md)        | アプリのエージェントを「Skill + ツール + ポリシー + 実行環境」で組み立てる      | Accepted        |
| [0012](0012-generated-web-types.md)           | web の HTTP の型は OpenAPI から生成し、契約とのずれを CI で検出する             | Accepted        |
| [0013](0013-principal-and-ownership.md)       | 認証は差し込み口（Principal）だけを持ち、所有者での絞り込みはリポジトリ層で行う | Accepted        |
| [0014](0014-skill-toolset-and-tool-policy.md) | Skill は ADK の SkillToolset に載せ、ツールはポリシーで絞って見せる             | Amended by 0015 |
| [0015](0015-tool-approval.md)                 | 承認は ADK の確認の仕組みで止め、答えはアプリの DB で確定させる                 | Accepted        |
| [0016](0016-agent-evals.md)                   | エージェントの評価は、本番と同じ組み立てをコードの判定で確かめ、手で実行する    | Accepted        |
