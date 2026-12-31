"""OpenAPI スキーマを標準出力に書き出す（web の型生成の入力）。

`python -m app.servers.export_openapi` で使う（`web/package.json` の
`generate:api-types` 参照）。サーバを起動して `/openapi.json` を取りに行かないのは、
lifespan が DB 接続とエージェントの初期化を要求し、CI で型を検査するだけのために
DB と API キーが必要になってしまうため。
"""

from __future__ import annotations

import json
import sys

from app.servers.api import create_app


def main() -> None:
    json.dump(create_app().openapi(), sys.stdout, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
