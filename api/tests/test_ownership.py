"""他人の会話・ファイルに触れられないことの結合テスト（ADR-0013）。

固定の利用者 ID を途中で差し替えて、同じ DB に 2 人の利用者がいる状態を作る。
他人のものは「存在しない」と同じ 404 になり、かつ中身が変わっていないことを確かめる。
"""

from __future__ import annotations

from app.servers.api import router
from app.servers.auth import get_principal
from app.servers.state import AppState
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute
from httpx import AsyncClient

# 認証なしで到達してよいエンドポイント。増やすときは、利用者のデータを返さないことを確かめる。
_PUBLIC_PATHS = {"/api/health"}


def _switch_user(state: AppState, user_id: str) -> None:
    state.settings.default_user_id = user_id


async def _upload(client: AsyncClient) -> str:
    res = await client.post("/api/files", files={"file": ("note.txt", b"secret", "text/plain")})
    assert res.status_code == 201
    return str(res.json()["id"])


async def test_other_users_conversation_is_not_reachable(
    client_and_state: tuple[AsyncClient, AppState],
) -> None:
    client, state = client_and_state
    _switch_user(state, "alice")
    conversation_id = (await client.post("/api/conversations", json={"title": "秘密"})).json()["id"]
    path = f"/api/conversations/{conversation_id}"

    _switch_user(state, "bob")
    assert (await client.get("/api/conversations")).json() == []
    assert (await client.get(path)).status_code == 404
    assert (await client.post(f"{path}/messages", json={"content": "hi"})).status_code == 404
    assert (await client.delete(path)).status_code == 404

    _switch_user(state, "alice")
    assert [c["id"] for c in (await client.get("/api/conversations")).json()] == [conversation_id]
    detail = await client.get(path)
    assert detail.status_code == 200
    assert detail.json()["messages"] == []


async def test_other_users_file_is_not_reachable(
    client_and_state: tuple[AsyncClient, AppState],
) -> None:
    client, state = client_and_state
    _switch_user(state, "alice")
    file_id = await _upload(client)

    _switch_user(state, "bob")
    assert (await client.get(f"/api/files/{file_id}/content")).status_code == 404
    assert (await client.delete(f"/api/files/{file_id}")).status_code == 404

    _switch_user(state, "alice")
    assert (await client.get(f"/api/files/{file_id}/content")).content == b"secret"


async def test_other_users_file_cannot_be_attached(
    client_and_state: tuple[AsyncClient, AppState],
) -> None:
    """自分の会話に他人のファイルを添付して、エージェントに中身を読ませる経路を塞ぐ。"""
    client, state = client_and_state
    _switch_user(state, "alice")
    file_id = await _upload(client)

    _switch_user(state, "bob")
    conversation_id = (await client.post("/api/conversations", json={})).json()["id"]
    path = f"/api/conversations/{conversation_id}/messages"
    body = {"content": "読んで", "attachment_ids": [file_id]}
    assert (await client.post(path, json=body)).status_code == 404

    # 添付済みかどうか（409）からも、他人のファイルの存在が分からないこと。
    _switch_user(state, "alice")
    own_id = (await client.post("/api/conversations", json={})).json()["id"]
    own = await client.post(f"/api/conversations/{own_id}/messages", json=body)
    assert own.status_code == 200
    _switch_user(state, "bob")
    assert (await client.post(path, json=body)).status_code == 404


def _uses_principal(dependant: Dependant) -> bool:
    return dependant.call is get_principal or any(
        _uses_principal(child) for child in dependant.dependencies
    )


def test_every_endpoint_requires_principal() -> None:
    """エンドポイントを足したときの Principal の付け忘れを検出する。"""
    routes = [route for route in router.routes if isinstance(route, APIRoute)]
    assert routes
    missing = {route.path for route in routes if not _uses_principal(route.dependant)}
    assert missing == _PUBLIC_PATHS
