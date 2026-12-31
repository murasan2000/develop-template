"""API 層とエージェント層の間でやり取りする、承認の型。"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ApprovalRequest:
    """エージェントが、実行の前に承認を求めている操作 1 件。まだ実行されていない。"""

    # `resume` に返す、エージェント層の中での ID。画面には出さない。
    call_id: str
    title: str
    # モデルの説明ではなく、実際にツールへ渡される引数（表示用の文字列）。利用者が見て判断する。
    arguments: dict[str, str]


@dataclass(frozen=True, slots=True)
class ApprovalDecision:
    """承認の要求 1 件に対する、利用者の答え。"""

    call_id: str
    approved: bool
