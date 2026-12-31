"""エージェントが使えるツールの一覧。

ADK は素の関数をそのままツールとして扱う。関数の型注釈とシグネチャから
パラメータスキーマを、docstring から LLM に見せる説明文を生成するため、
docstring は「実装メモ」ではなく「LLM向けの仕様書」として日本語で書く。

テンプレートの動作確認をオフラインで完結させたいので、ここに置く例は
外部ネットワークに一切出ないものに限定する（実運用でツールを追加する際は
このモジュールに関数を足し、宣言を付けて `TOOLS` に登録し、使う Skill の
`adk_additional_tools` に名前を書く）。
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

from app.services.policy import DataSensitivity, SideEffect, ToolDeclaration


@dataclass(frozen=True, slots=True)
class RegisteredTool:
    """宣言付きのツール。宣言が必須の引数なので、宣言の無いツールは登録できない。"""

    function: Callable[..., Any]
    declaration: ToolDeclaration

    @property
    def name(self) -> str:
        """モデルから見える名前。ADK が関数名をそのまま使うのに合わせる。"""
        return self.function.__name__


# 夏時間が無いので固定の差で足りる（`zoneinfo` は、軽いイメージに時差のデータが無いことがある）。
_JAPAN = timezone(timedelta(hours=9))
# 曜日はモデルに計算させると間違えるので、こちらで出す。
_WEEKDAYS = ("月曜日", "火曜日", "水曜日", "木曜日", "金曜日", "土曜日", "日曜日")


def get_current_time() -> dict[str, str]:
    """現在の日時を、UTC と日本時間で返す。

    ユーザーが「今何時？」「今日の日付は？」のように尋ねたときに使う。
    このツール自身は日時を推測せず、実行時刻をそのまま返す。

    Returns:
        dict: `status`（常に "ok"）、`iso8601`（UTC の ISO 8601 文字列）、
            `japan_iso8601`（日本時間の ISO 8601 文字列）、`japan_weekday`（日本時間での
            曜日。例: "木曜日"）を含む辞書。
    """
    now = datetime.now(UTC)
    japan = now.astimezone(_JAPAN)
    return {
        "status": "ok",
        "iso8601": now.isoformat(),
        "japan_iso8601": japan.isoformat(),
        "japan_weekday": _WEEKDAYS[japan.weekday()],
    }


TOOLS: tuple[RegisteredTool, ...] = (
    RegisteredTool(
        get_current_time,
        ToolDeclaration(side_effect=SideEffect.NONE, data=DataSensitivity.PUBLIC),
    ),
)
