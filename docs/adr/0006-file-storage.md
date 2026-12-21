# ADR-0006: ファイル実体は `FileStorage` 越しの置き場に、DB にはメタデータだけ

- Status: Accepted
- Date: 2026-12-21（決定自体はファイル添付の実装時。記録のみこの日）

## Context

チャットの添付と、将来エージェントが生成するファイルを保存する必要がある。
保存先は開発中はローカル、本番ではオブジェクトストレージ（S3 / Azure Blob 等）になり得る。

## Decision

- **DB に実体（BLOB）を入れない**。`files` テーブルはメタデータだけを持ち、
  実体は `FileStorage`（`app/types/file_storage.py` の `Protocol`）越しに読み書きする。
- レイアウトは `storage/<purpose>/<uuid>/<filename>`。`purpose` は `uploads`（ユーザーの添付）と
  `generated`（エージェントの生成物）。UUID のディレクトリを挟むことで、元のファイル名を残したまま
  衝突を避ける（サニタイズを安全性だけに専念させられる）。
- 実装はローカル版（`LocalFileStorage`）だけ。S3 等へ移すときは実装クラスを足して差し替える。
- 署名付き URL は Protocol に入れない。ローカル実装が偽の URL を返すしかなくなるうえ、
  ダウンロードは将来の認可のためにどのみち API を通す必要があるため。
  必要になったら任意ケイパビリティの Protocol を別に足す。
- 保存先（`STORAGE_DIR`）・サイズ上限・MIME 許可リストは `app/config.py` に集約する。

## Consequences

- **現時点ではファイルに認可が無い**。UUID を知っていれば誰でもダウンロードできる。
  `DEFAULT_USER_ID` を実ユーザー ID に差し替える（認証を足す）段階で、
  `files` に所有者の列を足すこと。

## Alternatives

- **DB に BLOB で保存**: バックアップと移行が重くなり、DB のメモリを圧迫する。
- **ファイル名をそのまま一意キーにする**: 衝突回避のために名前を書き換える必要が出て、
  元のファイル名が失われる。
