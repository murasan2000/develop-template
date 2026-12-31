"""ツールの宣言と、それに基づく可否の判定。

ADK の型を持ち込まない純粋な判定にしている。モデルやフレームワークの都合と切り離して
読める・試せることが、守りの要になる部分では重要なため。
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from app.types.principal import Principal


class SideEffect(Enum):
    """ツールが外界に与える影響。複数当てはまるなら、より下のものを選ぶ。"""

    NONE = "none"
    WRITE = "write"
    EXTERNAL_SEND = "external_send"


class DataSensitivity(Enum):
    """ツールが返す・扱うデータの機密度。"""

    PUBLIC = "public"
    USER_PRIVATE = "user_private"


@dataclass(frozen=True, slots=True)
class ToolDeclaration:
    """ツールを登録するときに必ず付ける宣言。

    既定値は持たせない。書き忘れが「副作用なし・公開」として通るのを防ぐため。
    """

    side_effect: SideEffect
    data: DataSensitivity


class Decision(Enum):
    ALLOW = "allow"
    NEEDS_APPROVAL = "needs_approval"
    DENY = "deny"


def decide_tool(principal: Principal, declaration: ToolDeclaration) -> Decision:
    """この利用者に、このツールをどう使わせるかを決める。

    既定では全員に同じ判定をし、副作用があるものだけ承認を求める。利用者ごとの制限は、
    派生プロジェクトがここに `principal` を見る条件（`DENY`）を足す。

    `data` だけでは止めない。機密データの持ち出しには外部への送信が要り、それは
    `EXTERNAL_SEND` として必ず承認に回るため（ADR-0009 の 4）。
    """
    if declaration.side_effect is SideEffect.NONE:
        return Decision.ALLOW
    return Decision.NEEDS_APPROVAL
