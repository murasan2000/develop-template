# ADR-0012: 認証は差し込み口（Principal）だけを持ち、所有者での絞り込みはリポジトリ層で行う

- Status: Accepted
- Date: 2026-12-31

## Context

テンプレートには認証が無く、会話もファイルも、ID を知っていれば誰でも読めた。
認証方式は派生プロジェクトごとに違うのでテンプレートには入れない（`docs/PRODUCT.md`）。
しかし「誰のデータか」の記録と絞り込みまで派生プロジェクトに任せると、API 全体に
散らばった取得処理を後から直すことになり、漏れがそのまま越境になる。

## Decision

- 「誰の依頼か」は `Principal`（`app/types/principal.py`）で表し、リクエストから決めるのは
  `app/servers/auth.py` の `get_principal` だけにする。今は `DEFAULT_USER_ID` の固定値を返す。
  認証を足すときは、この関数の中身を差し替える。
- `conversations` と `files` に `owner_id` を持たせる。既定値は付けない（渡し忘れをエラーにする）。
- **所有者での絞り込みはリポジトリ層のクエリで行う**。会話・ファイルを取り出す関数は
  `Principal` を必須の引数にする。利用者に紐づかない処理（孤児ファイルの掃除）だけが例外。
- **他人のリソースは 403 ではなく 404 にする**。403 だと、その ID が存在することが伝わる。
- 利用者のデータを返さない `/api/health` 以外の全エンドポイントが `get_principal` に依存する
  ことを、テスト（`api/tests/test_ownership.py`）で検査する。

## Consequences

- 認証の実体は無いままなので、**これだけではアプリを公開できない**。
- `create_all` は既存のテーブルに列を足さない（[ADR-0003](0003-two-history-stores.md)）。
  この変更より前に作った DB は、作り直すか、api を起動する前に次の SQL を流す。
  `local-user` は `DEFAULT_USER_ID` に合わせる。

  ```sql
  BEGIN;
  ALTER TABLE conversations ADD COLUMN owner_id TEXT NOT NULL DEFAULT 'local-user';
  ALTER TABLE conversations ALTER COLUMN owner_id DROP DEFAULT;
  CREATE INDEX ix_conversations_owner_id_updated_at ON conversations (owner_id, updated_at);
  ALTER TABLE files ADD COLUMN owner_id TEXT NOT NULL DEFAULT 'local-user';
  ALTER TABLE files ALTER COLUMN owner_id DROP DEFAULT;
  COMMIT;
  ```

- ツールの認可（[ADR-0011](0011-app-agent-architecture.md)）も同じ `Principal` を使う。
  エージェント層には、今はその `user_id` だけを渡している。

## Alternatives

- **テンプレートに認証まで入れる**: 方式が派生プロジェクトごとに違い、使わない依存が残る。
- **エンドポイントで取得した後に所有者を比べる**: 比べ忘れても動いてしまい、漏れに気づけない。
- **ファイルの所有者を会話から辿る**: 未添付のファイルには会話が無く、判定できない。
