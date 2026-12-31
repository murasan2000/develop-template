# ADR-0001: 開発環境は compose ベースの devcontainer で、Claude を隔離して動かす

- Status: Accepted（実行場所の使い分けを [ADR-0010](0010-dev-operating-model.md) で改訂予定。承認されたら Amended by ADR-0010）
- Date: 2026-12-21

## Context

- Claude Code には、ファイル編集・テスト・`git push` まで確認なしで許している
  （[ADR-0007](0007-guardrails.md)）。ホストで直接動かすと、その権限がホームディレクトリや
  クラウドの認証情報にまで及ぶ。
- 旧 devcontainer は単独コンテナで、中から `docker compose`（db / api / web）を動かせなかった。
  docker ソケットを渡せば動くが、それはホストの root を渡すのと同じで、隔離の意味が無くなる。
- 旧 devcontainer には gcloud / az / aws / terraform が入っていて重かった（約 4.9GB）。
  また `NET_ADMIN` は付いているのに、それを使う egress 制限は無く、sudo も無制限だった。
- 個人開発なので、構成と運用は単純であるほうがよい。

## Decision

1. **devcontainer を compose の 1 サービス（`dev`）として定義し、`db` と同じネットワークに置く**。
   定義は `.devcontainer/compose.yaml`。
2. **api と web は `dev` の中でプロセスとして動かす**（`scripts/dev-api.sh` / `npm run dev`）。
   Claude が自分で起動 → ログ確認 → 修正 → 再起動を回せるようにするため。
   `dev` には docker ソケットを渡さない。
3. **egress は許可リスト方式のファイアウォールで絞る**（`init-firewall.sh`）。
   sudo はそのスクリプトの実行だけに限る（Claude がファイアウォールを外せないようにするため）。
4. **ホストの `~/.claude` はマウントしない**。Claude の設定と認証は名前付きボリュームに置き、
   ログインはプロジェクトごとに 1 回行う。
5. **ルートの `docker-compose.yml`（db / api / web を全部コンテナで動かす）は残す**。
   本番に近い形での最終確認用で、ホストから人間が動かす。

## Consequences

- 得るもの: Claude の操作がリポジトリと許可したホストに閉じる。ツールのバージョンが揃う。
  イメージが軽くなる（クラウド CLI と terraform を外したため）。
- 失うもの: 初回はコンテナのビルドと、コンテナ内での `claude` ログインが必要。
  許可リストに無いホストには届かないので、新しい外部 API を使うときは
  `.devcontainer/firewall-allowlist.txt` に足してリビルドする。
- 許可リストは DNS を引いた時点の IP で登録するため、CDN の IP が変わると届かなくなることがある。
  その場合はコンテナを再起動する（起動時に引き直す）。
- devcontainer とルートの compose を同時に起動すると、ホスト側のポートが衝突する。
  どちらか一方だけを使う。

## Alternatives

- **ホストで Claude Code を動かし、compose で db / api / web を立てる**: 単純で速いが、
  Claude の操作がホストに直接及ぶ。広い権限を与えている今の設定とは相性が悪い。
- **devcontainer に docker ソケットを渡し、中から compose を操作する**: 本番に近い形で
  確認できるが、ソケットを渡すと実質ホストの root になり、隔離が成り立たない。
- **api / web も compose のサービスにし、dev からは HTTP だけ叩く**: 隔離は保てるが、
  Claude がログ確認も再起動もできず、確認のたびに人間の手が要る。
