"""会話・メッセージ（アプリ所有テーブル）に対するリポジトリ層。

ここでの「メッセージ」は UI が表示する履歴であり、ADK がセッション内部で
保持する会話コンテキストとは別物（`app/services/db/models.py` 参照）。
API 層（`servers/api.py`）はこのモジュール経由でのみ DB を操作し、
SQLAlchemy の詳細（クエリの組み立て方など）を意識しなくて済むようにする。

会話を取り出す関数はすべて `Principal` を必須で受け取り、所有者で絞る。
エンドポイント側で取得後に比べる方式だと、比べ忘れがそのまま越境になるため（ADR-0013）。
他人の会話は「存在しない」と区別せずに返す。
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.services.chat.titles import DEFAULT_CONVERSATION_TITLE
from app.services.db.models import Conversation, FileRecord, Message, ToolApproval
from app.types.principal import Principal


async def create_conversation(
    session: AsyncSession, principal: Principal, title: str | None
) -> Conversation:
    """会話を新規作成する。タイトル未指定時はデフォルトタイトルを使う。"""
    conversation = Conversation(
        owner_id=principal.user_id, title=title or DEFAULT_CONVERSATION_TITLE
    )
    session.add(conversation)
    await session.flush()
    return conversation


async def list_conversations(session: AsyncSession, principal: Principal) -> list[Conversation]:
    """本人の会話一覧を `updated_at` 降順で返す。"""
    stmt = (
        select(Conversation)
        .where(Conversation.owner_id == principal.user_id)
        .order_by(Conversation.updated_at.desc())
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def get_conversation(
    session: AsyncSession, principal: Principal, conversation_id: uuid.UUID
) -> Conversation | None:
    """会話 1 件を取得する（メッセージは含まない）。"""
    stmt = select(Conversation).where(
        Conversation.id == conversation_id, Conversation.owner_id == principal.user_id
    )
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def get_conversation_with_messages(
    session: AsyncSession, principal: Principal, conversation_id: uuid.UUID
) -> Conversation | None:
    """会話 1 件をメッセージ込みで取得する。

    `selectinload` で N+1 を避ける（`messages` は `created_at` 順に
    並ぶようリレーション側で `order_by` 済み）。`Message.attachments` / `approvals` も
    合わせて先読みする——**入れ忘れると非同期セッションでは lazy load が
    例外になる**（`AsyncSession` はリクエスト外で暗黙のクエリを発行できない）
    ため、`messages` を辿るときは必ずセットで指定する。
    """
    stmt = (
        select(Conversation)
        .where(Conversation.id == conversation_id, Conversation.owner_id == principal.user_id)
        .options(
            selectinload(Conversation.messages).options(
                selectinload(Message.attachments), selectinload(Message.approvals)
            )
        )
    )
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def delete_conversation(
    session: AsyncSession, principal: Principal, conversation_id: uuid.UUID
) -> bool:
    """会話を削除する。メッセージ・添付ファイル行は ORM の cascade で一緒に消える。

    DB 側の `ON DELETE CASCADE` にも同じ意図で設定しているが、SQLite は
    既定で外部キー制約を強制しないため、バックエンド非依存で確実に消すには
    ORM レベルの cascade（`delete-orphan`）に頼る方が安全。

    添付ファイルの**実体**（`storage/` 上のファイル）は DB 行と違って
    ORM cascade では消えないため、呼び出し元（`app/servers/api.py`）が
    削除前に `storage_key` を集め、DB コミット成功後にベストエフォートで
    `FileStorage.delete` を呼ぶ必要がある。そのための一覧をここで返す。
    """
    # cascade が子を辿れるよう、メッセージと添付まで先読みする取得を使う。
    conversation = await get_conversation_with_messages(session, principal, conversation_id)
    if conversation is None:
        return False
    await session.delete(conversation)
    await session.flush()
    return True


async def collect_attachment_storage_keys(
    session: AsyncSession, principal: Principal, conversation_id: uuid.UUID
) -> list[str]:
    """会話に属する全メッセージの添付ファイルの `storage_key` を集める。

    `delete_conversation` の**前**に呼ぶこと（削除後は当然辿れない）。
    実体削除は DB トランザクションの外（コミット後）で行うため、キーの
    収集とファイル実体の削除を分離できるようにこの関数を独立させている。
    """
    stmt = (
        select(FileRecord.storage_key)
        .join(Message, FileRecord.message_id == Message.id)
        .join(Conversation, Message.conversation_id == Conversation.id)
        .where(Conversation.id == conversation_id, Conversation.owner_id == principal.user_id)
    )
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def lock_conversation(session: AsyncSession, conversation_id: uuid.UUID) -> None:
    """会話の行をコミットまで押さえ、同じ会話への発言と応答の保存を順番に行わせる。

    SQLite には行ロックが無く、この指定は無視される（書き込み自体が 1 つずつになる）。
    """
    await session.execute(
        select(Conversation.id).where(Conversation.id == conversation_id).with_for_update()
    )


async def count_user_messages(session: AsyncSession, conversation_id: uuid.UUID) -> int:
    """利用者の発言の数。応答の間に、次の発言が入ったかどうかを見分けるために使う。"""
    stmt = select(func.count()).where(
        Message.conversation_id == conversation_id, Message.role == "user"
    )
    return (await session.execute(stmt)).scalar_one()


async def add_message(
    session: AsyncSession,
    conversation_id: uuid.UUID,
    role: str,
    content: str,
    *,
    attachments: Sequence[FileRecord] | None = None,
    approvals: Sequence[ToolApproval] | None = None,
) -> Message:
    """メッセージを 1 件追加する。

    ここでは所有者を確かめない。呼び出し元が先に `get_conversation` で本人の会話だと
    確かめておくこと（応答の保存はストリームの終わりに行うため、確認は開始前に済んでいる）。

    `attachments` / `approvals` は**必ずコンストラクタ引数として**（後から
    `message.attachments = ...` を代入するのではなく）渡す。理由:
    `AsyncSession` はまだ一度もロードしていない関連コレクションを、後から
    上書き代入すると「以前の内容との差分を取るために現在の子集合を読む」
    暗黙の SELECT を発行しようとし、これが同期的な greenlet コンテキスト外で
    起きて `MissingGreenlet` エラーになる。作成時（オブジェクトがまだ
    transient で、DB 上に「以前の状態」が存在しない）にコレクションを渡せば、
    この差分読み込みが発生せず安全。渡さなければ空リストになり、その場でもう
    `attachments` 属性が「ロード済み・空」の状態になるため、直後に
    `MessageOut.model_validate(message)` で読んでも lazy load 例外にならない。
    """
    message = Message(
        conversation_id=conversation_id,
        role=role,
        content=content,
        attachments=list(attachments) if attachments else [],
        approvals=list(approvals) if approvals else [],
    )
    session.add(message)
    await session.flush()
    return message


async def touch_conversation(
    session: AsyncSession,
    conversation: Conversation,
    *,
    new_title: str | None = None,
) -> None:
    """応答完了後に会話のメタ情報を更新する。

    `updated_at` を更新して一覧の並び順に反映させる。`new_title` が
    渡された場合はタイトルも差し替える（未設定タイトルへの自動命名用）。
    """
    conversation.updated_at = datetime.now(UTC)
    if new_title is not None:
        conversation.title = new_title
    await session.flush()
