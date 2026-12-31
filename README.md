# develop-template

AI チャットアプリ（React + FastAPI + Google ADK + PostgreSQL）の動く見本と、Claude Code で開発する
ための環境・ルールをまとめた**開発テンプレート**。新しいアプリはこれをコピーして始める。

**使い方と仕組みの詳細は [docs/guide.html](docs/guide.html)**。GitHub ではソースが表示されるので、
クローンしたファイルをブラウザで開いて読む。

## 動かす

```bash
cp .env.example .env      # GOOGLE_API_KEY を埋める（https://aistudio.google.com/apikey）
docker compose up --build
```

web は <http://localhost:5173>、api は <http://localhost:8000/docs>。

## 開発する

ホストで `.env` を用意し、VS Code の「Reopen in Container」で開発コンテナに入る。上の
`docker compose` とはポートが衝突するので、同時に起動しない。

```bash
./scripts/dev-api.sh      # api :8000
cd web && npm run dev     # web :5173（別のターミナル）
```

検証コマンド・規約・進め方は [CLAUDE.md](CLAUDE.md)。

## 新しいアプリを作る

1. このリポジトリをコピーする。
2. `.devcontainer/devcontainer.json`・`docker-compose.yml`・`api/pyproject.toml` の `name` を書き換える。
3. `CLAUDE.md` の冒頭と `docs/PRODUCT.md` を、そのアプリの内容に差し替える。

認証が無いため、**このまま公開しない**。公開前に要ることは [docs/SECURITY.md](docs/SECURITY.md)。
