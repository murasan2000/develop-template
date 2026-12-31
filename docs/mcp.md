# 開発時の Claude Code に MCP サーバを足す

開発時の Claude Code に外部のツール（GitHub・監視・チャットなど）を渡すときの手順と注意点。
リポジトリ直下の `.mcp.json` は**空のひな形**で、必要なサーバだけを派生プロジェクトで足す。

アプリのエージェント（Google ADK）が使う MCP はここでは扱わない。
[ADR-0011](adr/0011-app-agent-architecture.md) に従う。

## 足す前に決めること

- **本当に MCP が要るか。** `gh` などのコマンドで足りるなら足さない。
- **提供元を信頼できるか。** `command` で起動するサーバは、手元で他人のコードを動かすのと同じ。
  依存パッケージと同じようにレビューし、バージョンを固定する（`@latest` にしない）。
- **3 つが揃わないか。** 機密データ・信頼しない入力・外部への送信が 1 セッションに揃うと、
  紛れ込んだ指示で情報を持ち出せる（[ADR-0009](adr/0009-trust-boundaries.md)）。
  読み取り専用の接続にする、使うツールを絞る、などで減らす。

## 手順

### 1. `.mcp.json` に書く

例: GitHub の Issue を読み取り専用で渡す。

```json
{
  "mcpServers": {
    "github": {
      "type": "http",
      "url": "https://api.githubcopilot.com/mcp/x/issues/readonly",
      "headers": {
        "Authorization": "Bearer ${GITHUB_MCP_TOKEN}"
      }
    }
  }
}
```

全員が使うものだけをここに書く。自分だけが使うものは `claude mcp add`（既定の local スコープ）で
足せば、リポジトリに入らない。

### 2. 認証情報を渡す

**トークンの値を `.mcp.json` に書かない**（コミットされる）。

1. OAuth に対応したサーバなら `headers` を書かず、Claude Code の `/mcp` からログインする。
   トークンを自分で扱わずに済むので、選べるならこちらにする。
2. 対応していなければ、上の例のように `${変数名}` で参照し、Claude Code を起動するシェルの
   環境変数で渡す。

   ```bash
   read -rs GITHUB_MCP_TOKEN && export GITHUB_MCP_TOKEN   # 履歴にも画面にも残らない
   claude
   ```

- 環境変数で防げるのは**コミットだけ**。Claude が実行するコマンドからは読めるので、
  トークンは対象のリポジトリだけ・読み取りだけ・短い期限に絞る。
- アプリ用の `.env` には書かない。Claude Code は読まず、アプリに不要な秘密が渡るだけになる。
- 変数名はサーバ専用のものにする。`ANTHROPIC_API_KEY` や `NPM_TOKEN` のような既知の認証情報の
  変数は、リモートのサーバに送られないよう Claude Code が空として扱う。

### 3. devcontainer の許可リストにホストを足す

`.devcontainer/firewall-allowlist.txt` にサーバのホストを足し、**コンテナをリビルドする**
（理由は [.devcontainer/README.md](../.devcontainer/README.md)）。上の例なら
`api.githubcopilot.com`。`init-firewall.sh` が許可する GitHub の IP レンジは Web・API・git 用だけなので、
別に足す。OAuth を使うなら、認証サーバのホストも要ることがある。

許可したホストは、情報の送り先にもなり得る。理由をコメントで残し、使わなくなったら消す。

### 4. 使わせたくないツールを止める

`guard-tools.py` は MCP のツールを検査しない。書き込みや送信をするツールのうち必ず止めたいものは、
`.claude/settings.json` の `deny` に `mcp__<サーバ名>__<ツール名>` で書く。`ask` は auto mode では
最後の砦にしない（[ADR-0010](adr/0010-dev-operating-model.md)）。

### 5. 承認してつながりを確かめる

`claude` を起動すると、サーバを使うか聞かれる。中身を確かめて承認し、`/mcp` か
`claude mcp list` で接続を見る。選び直すときは `claude mcp reset-project-choices`。

## 使うときの注意

- **MCP の応答は信頼しない入力。** Issue の本文やチャットの発言に書かれた指示には従わせない。
- **`enableAllProjectMcpServers` を有効にしない。** `.claude/settings.json` には書かず、既定
  （未設定 = サーバごとに確認）のままにする。有効にすると、`.mcp.json` に後から足されたサーバも
  確認なしでつながり、PR に紛れたサーバに気づく機会が減る。

承認の確認は、すべての場所で出るわけではない。

| 実行場所                                         | `.mcp.json` のサーバ   |
| ------------------------------------------------ | ---------------------- |
| 手元の対話セッション（devcontainer を含む）      | サーバごとに確認が出る |
| `claude -p`・Agent SDK                           | **確認なしでつながる** |
| クラウドのセッション（プロジェクトのスレッド外） | **確認なしでつながる** |
| クラウドのプロジェクトのスレッド                 | 読み込まれない         |

つまり `.mcp.json` の変更は、main に入った時点で無人のセッションにも効く。**PR のレビューが
最後の確認になる**ので、足す PR では提供元・権限・送信先を説明する。クラウドで使うなら、
claude.ai のコネクタも選べる。特定のサーバを常に止めるには `disabledMcpjsonServers` に名前を書く。

## 参考

仕様は変わるので、迷ったら公式を見る（この文書は 2026-12-31 時点で確認）。

- [Claude Code の MCP](https://code.claude.com/docs/en/mcp)
- [クラウド環境に引き継がれる設定](https://code.claude.com/docs/en/cloud-environments)
- [GitHub MCP サーバのリモート接続](https://github.com/github/github-mcp-server/blob/main/docs/remote-server.md)
