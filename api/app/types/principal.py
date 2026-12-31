"""「誰の依頼か」を表す値。

認証方式（IdP・クラウドの認証など）は派生プロジェクトごとに違うため、API 層より内側は
この型だけを見て認可を判断する。リクエストからの取り出しは `app/servers/auth.py` が担う。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Principal:
    """リクエストの主体。

    処理の途中で別人に書き換わると認可の前提が崩れるため、不変にしている。
    """

    user_id: str
