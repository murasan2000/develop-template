# 開発コンテナ

VS Code と Claude Code が入って作業するコンテナ（`dev`）と、PostgreSQL（`db`）を
compose で立てる。なぜこの形にしたかは [ADR-0001](../docs/adr/0001-dev-environment.md)。

```
.devcontainer/compose.yaml
├─ dev  … ソースをマウント。api / web はこの中でプロセスとして動かす
└─ db   … PostgreSQL（ホストにポートは公開しない。dev からは db:5432）
```

## 使い方

1. ホストで `cp .env.example .env` し、`GOOGLE_API_KEY` を埋める。
2. VS Code で「Reopen in Container」。初回はビルドに数分かかる。
3. コンテナ内のターミナルで `claude` を起動し、ログインする（初回だけ。認証は名前付き
   ボリュームに残る）。
4. 起動:

   ```bash
   ./scripts/dev-api.sh       # api  http://localhost:8000/docs
   cd web && npm run dev      # web  http://localhost:5173
   ```

本番に近い形（api / web も別コンテナ）での確認は、ホストでリポジトリ直下の
`docker compose up --build` を使う。**devcontainer と同時に起動しない**（ポートが衝突する）。

## egress ファイアウォール

起動のたびに `init-firewall.sh` が、外へ出られる先を `firewall-allowlist.txt` と
GitHub の IP レンジに絞る。最後に「example.com に届かない」「api.github.com に届く」を
確かめ、どちらかが崩れていたらコンテナの起動を失敗させる。

- 許可先を足す: `firewall-allowlist.txt` に追記してリビルドする。ファイルはイメージに
  焼き込まれるので、ワークスペース側を書き換えただけでは効かない（Claude が自分で
  許可先を広げられないようにするため）。
- MCP サーバを足すとき: そのサーバのホストも要る。手順は [docs/mcp.md](../docs/mcp.md)。
- 一時的に外す: ホストで `DEVCONTAINER_FIREWALL=0` を設定してコンテナを作り直す。
- 許可先が届かなくなった: CDN の IP が変わった可能性がある。コンテナを再起動すれば
  DNS を引き直す。

`sudo` は `init-firewall.sh` の実行にしか使えない。システムパッケージが必要なら
`Dockerfile` に足す（手元のコンテナに入れても、作り直すと消える）。

## ルール

1. **コンテナ定義の変更はリポジトリで行い、コミットする。**
2. **`postCreateCommand` でツールを入れない。** 恒久的に必要なものは Dockerfile に書く。
   `post-create.sh` は依存の解決（`uv sync` / `npm ci`）と pre-commit の導入だけを行う。
3. **バージョンは `compose.yaml` の `build.args` の既定値としてコミットする。**
4. **認証情報をイメージやリポジトリに焼き込まない。** 名前付きボリュームに置く。
   ホストの `~/.claude` はマウントしない。

## バージョン指定

`compose.yaml` の `services.dev.build.args` が唯一の指定場所。

| ツール      | build arg             | 既定値   |
| ----------- | --------------------- | -------- |
| Node        | `NODE_VERSION`        | 22       |
| Python      | `PYTHON_VERSION`      | 3.13     |
| Debian      | `DEBIAN_VARIANT`      | bookworm |
| Claude Code | `CLAUDE_CODE_VERSION` | latest   |
| Playwright  | `PLAYWRIGHT_VERSION`  | 1.66.1   |

変えたらリビルドが必要。

## 同梱ツール

| 分類        | 内容                                                       |
| ----------- | ---------------------------------------------------------- |
| ランタイム  | Node.js / Python（uv 管理）                                |
| Lint / 整形 | `ruff` / `eslint` / `prettier` / `yamllint` / `shellcheck` |
| Git         | `gh` / `git-delta` / `pre-commit`                          |
| その他      | `claude` / `uv` / `jq` / `make` / `zsh`（oh-my-zsh）       |
| 動作確認    | `playwright` + Chromium（`verify` スキルが使う）           |

クラウド CLI（gcloud / az / aws）と terraform は入れていない。必要になったら
`Dockerfile` に足し、使うホストを `firewall-allowlist.txt` に足す。

## Dockerfile を編集する

- 重いレイヤ（apt）を上、変更頻度の高いものを下に置く。
- root が必要な処理は `USER developer` より前に置く。
- ログインシェルは `/etc/profile` が PATH を上書きするため、PATH を足すときは
  `ENV` だけでなく `/etc/profile.d/` にも反映する。
- `/opt/uv` はコンテナユーザーの所有。`uv tool install` は sudo なしで通る。

ローカルでのビルド確認:

```bash
docker compose -f .devcontainer/compose.yaml build dev
```
