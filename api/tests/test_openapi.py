"""OpenAPI スキーマのテスト（web の型の生成元なので、契約とのずれがそのまま画面に伝わる）。"""

from __future__ import annotations

from typing import Any

from app.servers.api import create_app


def _response_schema_names(node: Any, schemas: dict[str, Any], found: set[str]) -> set[str]:
    """`$ref` をたどり、参照されているスキーマ名をすべて集める。"""
    if isinstance(node, dict):
        ref = node.get("$ref")
        if isinstance(ref, str):
            name = ref.rsplit("/", 1)[-1]
            if name not in found:
                found.add(name)
                _response_schema_names(schemas[name], schemas, found)
        for value in node.values():
            _response_schema_names(value, schemas, found)
    elif isinstance(node, list):
        for value in node:
            _response_schema_names(value, schemas, found)
    return found


def test_response_fields_are_all_required() -> None:
    """レスポンスのフィールドは省略されない（契約）。

    既定値を持つフィールドは Pydantic の設定を忘れると「省略されうる」と出力され、
    生成される web の型が `attachments?:` になってしまう。
    """
    spec = create_app().openapi()
    schemas = spec["components"]["schemas"]
    names: set[str] = set()
    for operations in spec["paths"].values():
        for operation in operations.values():
            for status, response in operation["responses"].items():
                if status.startswith("2"):
                    _response_schema_names(response, schemas, names)

    assert {"MessageOut", "FileOut", "HealthResponse"} <= names
    for name in names:
        schema = schemas[name]
        assert set(schema["required"]) == set(schema["properties"]), name
