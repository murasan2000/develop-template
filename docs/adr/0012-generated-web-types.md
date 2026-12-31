# ADR-0012: web の HTTP の型は OpenAPI から生成し、契約とのずれを CI で検出する

- Status: Accepted
- Date: 2026-12-31

## Context

[ADR-0002](0002-three-layer-contract.md) は `docs/api-contract.md` を層の間の唯一の正とし、
`web/src/types/api.ts` を手で 1:1 に合わせると決めた。同じ型が Pydantic と TypeScript の
2 か所で手書きになり、片方だけ直したずれは型チェックでもテストでも見つからない。
FastAPI は Pydantic の型から OpenAPI を出せる。

## Decision

- **正は引き続き `docs/api-contract.md`**。OpenAPI は契約そのものではなく、契約のうち
  HTTP の部分を実装した Pydantic 型の写しとして扱う。変更の順番も変えない
  （契約 → Pydantic → 型の生成）。
- web の HTTP の型は、openapi-typescript で `web/src/types/generated.ts` に生成して
  コミットする。`api.ts` はそれを契約の名前で再公開するだけにし、画面は `api.ts` だけを使う。
- CI の `api-types` ジョブが生成し直して比べ、差があれば落とす。
- OpenAPI はサーバを起動せずに書き出す（DB と API キーを CI に要求しないため）。
- レスポンスの型では、既定値のあるフィールドも必須として出力する（必ず返るため）。
  リクエストでは省略可のままにする。
- SSE のイベントの型は手書きのまま残す（FastAPI の OpenAPI に出ていないため）。

## Consequences

- web と API の HTTP の型は、ずれたまま main に入らない。
- `api-contract.md`（Markdown）と Pydantic のずれは、今も人が見るしかない。SSE も同じ。
- API の docstring の変更や FastAPI / Pydantic の更新でも生成物が変わることがある。
  そのときは作り直して、差分を確かめてからコミットする。
- web の開発依存が 1 つ増える（本番のバンドルには入らない）。型の生成には `uv` も要る。

## Alternatives

- **クライアントのコードまで生成する（orval など）**: SSE を扱えず `client.ts` は結局手で書く。
  依存も大きい。
- **OpenAPI を契約の正にする**: SSE のイベントの順序やエージェント層のインターフェースを
  表せない（ADR-0002 と同じ理由）。
- **生成物をコミットせず、ビルドのたびに生成する**: web のビルド（Docker を含む）に Python が
  必要になり、型の変化が PR の差分にも出ない。
- **手書きのまま続ける**: ずれを検出する仕組みが無い。
