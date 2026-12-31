"""承認の記録に対する DB アクセス。

承認の可否をエージェント層の状態だけに頼らず、ここで確定させる。同じ承認が 2 回届いても
（二重クリック・複数のタブ・通信の再送）、操作が 1 回しか動かないようにするため。
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any, cast

from sqlalchemy import CursorResult, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.db.models import Conversation, Message, ToolApproval
from app.types.principal import Principal


async def list_approvals(
    session: AsyncSession, principal: Principal, conversation_id: uuid.UUID
) -> list[ToolApproval]:
    """会話の承認の記録を、答えの有無を問わず返す（404 と 409 を呼び出し元が区別するため）。"""
    stmt = (
        select(ToolApproval)
        .join(Message, ToolApproval.message_id == Message.id)
        .join(Conversation, Message.conversation_id == Conversation.id)
        .where(Conversation.id == conversation_id, Conversation.owner_id == principal.user_id)
        .order_by(ToolApproval.created_at)
    )
    return list((await session.execute(stmt)).scalars().all())


async def decide_approvals(session: AsyncSession, decisions: Mapping[uuid.UUID, bool]) -> bool:
    """承認待ちを確定させる。1 件でも先に確定していたら False（呼び出し元が rollback する）。

    読んでから書くと、同時に届いた 2 つの答えが両方とも「承認待ち」を見てしまう。更新の条件に
    状態を入れ、更新できた件数で判断する。
    """
    updated = 0
    for approved in (True, False):
        ids = [approval_id for approval_id, value in decisions.items() if value is approved]
        if ids:
            updated += await _set_status(session, ids, "approved" if approved else "rejected")
    return updated == len(decisions)


async def expire_pending_approvals(session: AsyncSession, conversation_id: uuid.UUID) -> None:
    """会話の承認待ちを取り消す。

    話が先に進んだ後で、前の文脈の操作を承認できてしまうと、利用者の意図とずれるため。
    """
    stmt = (
        select(ToolApproval.id)
        .join(Message, ToolApproval.message_id == Message.id)
        .where(Message.conversation_id == conversation_id, ToolApproval.status == "pending")
    )
    ids = (await session.execute(stmt)).scalars().all()
    if ids:
        await _set_status(session, ids, "expired")


async def _set_status(session: AsyncSession, ids: Sequence[uuid.UUID], status: str) -> int:
    stmt = (
        update(ToolApproval)
        .where(ToolApproval.id.in_(ids), ToolApproval.status == "pending")
        .values(status=status, decided_at=datetime.now(UTC))
    )
    result = cast(CursorResult[Any], await session.execute(stmt))
    return result.rowcount
