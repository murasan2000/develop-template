"""認証の差し込み口。

リクエストから Principal（誰の依頼か）を決める唯一の場所。テンプレートは認証を持たないので
固定値を返す。認証を足すときは `get_principal` の中身だけを差し替え、認証できなければ
401 を送出する（ADR-0012）。
"""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request

from app.servers.state import get_app_state
from app.types.principal import Principal


async def get_principal(request: Request) -> Principal:
    """このリクエストの主体を返す。

    今は検証をしていないので、到達できる人は全員が同じ利用者として扱われる。
    クライアントが自由に書けるヘッダをそのまま信用する実装にはしないこと（なりすませるため）。
    """
    return Principal(user_id=get_app_state(request).settings.default_user_id)


PrincipalDep = Annotated[Principal, Depends(get_principal)]
