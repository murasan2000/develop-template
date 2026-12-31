# API と画面の型のずれを自動で検出する

- 状態: in-progress
- Issue: murasan2000/develop-template#17
- 計画: —（型の受け渡しだけの変更で、層の間の形は変えない）
- 契約の変更: なし（契約どおり、レスポンスの既定値つきフィールドを OpenAPI でも必須にする）

## なぜ

API の型を変えて画面側の型を直し忘れると、型チェックもテストも通るのに実行時に壊れる。
テンプレートから作ったアプリの開発者が、このずれに PR の時点で気づけるようにする。

## 受け入れ条件

1. `cd web && npm run generate:api-types` で、DB も API キーも無しに web の型が作り直される。
2. API の型だけを変えて web の型を作り直さないと、`npm run check:api-types` と CI が落ちる。
3. 作り直した型と画面のコードが食い違うと、`npm run build` が落ちる。
4. 会話の作成・送信・再読み込み後の表示が、これまでどおり動く。

## 非ゴール

- SSE イベントの型の生成（OpenAPI に出ない。手書きのまま）。
- API クライアントのコードの生成（`client.ts` は手書きのまま）。
- `docs/api-contract.md` と Pydantic の型の自動比較。
