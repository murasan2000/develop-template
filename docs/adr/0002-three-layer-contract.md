# ADR-0002: web / api / agent の 3 層と、`api-contract.md` を唯一の契約にする

- Status: Amended by [ADR-0012](0012-generated-web-types.md)（`web/src/types/api.ts` の合わせ方）
- Date: 2026-12-21（決定自体は初期実装時。記録のみこの日）

## Context

アプリは `web/`・`api/`（エージェント以外）・`api/app/services/agents/` の 3 層に分かれる。
層の境界にある型（エンドポイント・スキーマ・SSE イベント・エージェントの入出力）が
食い違うと、それぞれ単体では型もテストも通るのに、繋ぐと実行時に壊れる。
これが一番見つけにくく、一番高くつく壊れ方。

## Decision

- **層を跨ぐ形は `docs/api-contract.md` が唯一の正**。
- 3 層に跨る変更は、**まず契約ファイルを更新してから**各層を直す。
- 片側だけ直して辻褄を合わせない。
- `web/src/types/api.ts` は契約と 1:1 に対応させる。
- 層の境界は `.claude/agents/` の builder エージェントの担当範囲と一致させる
  （[ADR-0010](0010-dev-operating-model.md) で builder は廃止。今は「並列に分けるときの分け方」の基準）
  （並列に実装させても衝突しないようにするため）。

## Consequences

- 契約の更新という手間が 1 段増えるが、食い違いは実装前に見つかる。
- 契約（Markdown）と実装（Pydantic / TS 型）の同期は今は手作業。将来 OpenAPI からの
  型の自動生成を入れれば、TS 側の手書きを減らせる。

## Alternatives

- **コード（Pydantic モデル）を正とし、ドキュメントは持たない**: 手間は減るが、
  SSE のイベント列やエージェント層のインターフェースは OpenAPI で表しきれない。
