"""会話・メッセージ（アプリ所有テーブル）の永続化とビジネスロジック。"""

from app.services.chat.approvals import (
    decide_approvals,
    expire_pending_approvals,
    list_approvals,
)
from app.services.chat.repository import (
    add_message,
    collect_attachment_storage_keys,
    count_user_messages,
    create_conversation,
    delete_conversation,
    get_conversation,
    get_conversation_with_messages,
    list_conversations,
    lock_conversation,
    touch_conversation,
)
from app.services.chat.titles import (
    DEFAULT_CONVERSATION_TITLE,
    derive_title_from_content,
    is_default_title,
)

__all__ = [
    "DEFAULT_CONVERSATION_TITLE",
    "add_message",
    "count_user_messages",
    "lock_conversation",
    "collect_attachment_storage_keys",
    "create_conversation",
    "decide_approvals",
    "delete_conversation",
    "derive_title_from_content",
    "expire_pending_approvals",
    "get_conversation",
    "get_conversation_with_messages",
    "is_default_title",
    "list_approvals",
    "list_conversations",
    "touch_conversation",
]
