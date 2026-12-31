"""アプリ所有テーブルの SQLAlchemy モデル。

ここで定義するのは「UI が読む会話履歴」（conversations / messages）だけ。
ADK の `DatabaseSessionService` が同じ PostgreSQL に自動生成するテーブル
（エージェントの内部状態・作業記憶）とは完全に別系統であり、本アプリの
コードからは一切触らない。表示用の履歴＝アプリ、エージェントの内部状態＝ADK
という分離がこのテンプレートの設計意図であるため、混同しないこと。

スキーマの唯一の定義はこの SQLAlchemy モデルであり、起動時に
`Base.metadata.create_all` 相当（`conn.run_sync`）でテーブルを作成する。
マイグレーションツールは導入していない。本番運用では Alembic 等の
マイグレーションツールに置き換えることを想定している。

型は PostgreSQL 固有の型（例: `sqlalchemy.dialects.postgresql.UUID`）を
使わず、`sa.Uuid` / `sa.Text` / `sa.DateTime(timezone=True)` のような
標準型のみを使う。これによりテストを SQLite（aiosqlite）で実行できる。
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import sqlalchemy as sa
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    """アプリ所有テーブル用の宣言的ベースクラス。"""


def _utcnow() -> datetime:
    """DB 側の `now()` 方言差（PostgreSQL/SQLite）を避け、Python 側で統一する。"""
    return datetime.now(UTC)


class Conversation(Base):
    """会話（チャットスレッド）。"""

    __tablename__ = "conversations"
    __table_args__ = (
        # 一覧は「所有者で絞って updated_at 順に並べる」ため、この順の複合インデックスにする。
        sa.Index("ix_conversations_owner_id_updated_at", "owner_id", "updated_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid.uuid4)
    # 既定値を持たせない。渡し忘れを「誰かの所有物」として保存せず、エラーにするため。
    owner_id: Mapped[str] = mapped_column(sa.Text, nullable=False)
    title: Mapped[str] = mapped_column(sa.Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), nullable=False, default=_utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), nullable=False, default=_utcnow
    )

    messages: Mapped[list[Message]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="Message.created_at",
    )


class Message(Base):
    """会話内の 1 発言（user または assistant）。"""

    __tablename__ = "messages"
    __table_args__ = (
        # 会話詳細取得時は「conversation_id で絞って created_at 順に並べる」が
        # 主なアクセスパターンなので、複合インデックスをこの順で張る。
        sa.Index("ix_messages_conversation_id_created_at", "conversation_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid.uuid4)
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid,
        sa.ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
    )
    role: Mapped[str] = mapped_column(sa.Text, nullable=False)
    content: Mapped[str] = mapped_column(sa.Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), nullable=False, default=_utcnow
    )

    conversation: Mapped[Conversation] = relationship(back_populates="messages")
    attachments: Mapped[list[FileRecord]] = relationship(
        back_populates="message",
        cascade="all, delete-orphan",
        order_by="FileRecord.created_at",
    )
    approvals: Mapped[list[ToolApproval]] = relationship(
        back_populates="message",
        cascade="all, delete-orphan",
        order_by="ToolApproval.created_at",
    )


class ToolApproval(Base):
    """エージェントが承認を求めた操作と、利用者の答えの記録。

    ADK のセッションにも同じ要求が残るが、あちらはエージェントの作業記憶なので、画面の表示と
    「誰が何を承認したか」の正はこちらに置く（ADR-0003 と同じ分け方）。
    """

    __tablename__ = "tool_approvals"
    __table_args__ = (sa.Index("ix_tool_approvals_message_id", "message_id"),)

    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid.uuid4)
    message_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, sa.ForeignKey("messages.id", ondelete="CASCADE"), nullable=False
    )
    # エージェント層が続きを動かすための ID。API には出さない。
    call_id: Mapped[str] = mapped_column(sa.Text, nullable=False)
    title: Mapped[str] = mapped_column(sa.Text, nullable=False)
    arguments: Mapped[dict[str, str]] = mapped_column(sa.JSON, nullable=False)
    status: Mapped[str] = mapped_column(sa.Text, nullable=False, default="pending")
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), nullable=False, default=_utcnow
    )
    decided_at: Mapped[datetime | None] = mapped_column(sa.DateTime(timezone=True), nullable=True)

    message: Mapped[Message] = relationship(back_populates="approvals")


class FileRecord(Base):
    """ファイル置き場のメタデータ。実体は `FileStorage` 側にあり、ここには入れない
    （DB に BLOB を入れない方針）。

    `conversation_id` は持たせない。`useChat` はメッセージ送信の遅延で会話を
    作成するため、アップロード時点では会話がまだ存在しないことがある。また
    ファイル置き場はチャットに従属しない汎用資源として設計しており、紐付けは
    メッセージ経由でのみ行う。

    `owner_id` を会話から辿らずに自分で持つのも同じ理由（未添付のファイルには
    辿る先の会話が無く、所有者を判定できない）。
    """

    __tablename__ = "files"
    __table_args__ = (
        sa.Index("ix_files_message_id", "message_id"),
        # 孤児掃除（message_id IS NULL かつ古いもの）の走査用。
        sa.Index("ix_files_created_at", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(sa.Uuid, primary_key=True, default=uuid.uuid4)
    owner_id: Mapped[str] = mapped_column(sa.Text, nullable=False)
    purpose: Mapped[str] = mapped_column(sa.Text, nullable=False)
    filename: Mapped[str] = mapped_column(sa.Text, nullable=False)
    mime_type: Mapped[str] = mapped_column(sa.Text, nullable=False)
    size_bytes: Mapped[int] = mapped_column(sa.BigInteger, nullable=False)
    storage_key: Mapped[str] = mapped_column(sa.Text, nullable=False, unique=True)
    message_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, sa.ForeignKey("messages.id", ondelete="CASCADE"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), nullable=False, default=_utcnow
    )

    message: Mapped[Message | None] = relationship(back_populates="attachments")
