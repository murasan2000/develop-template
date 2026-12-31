"""本物の ADK を、LLM だけフェイクにして動かすテストの共通部品。"""

from __future__ import annotations

from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Any

from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.genai import types
from pydantic import PrivateAttr


class ScriptedLlm(BaseLlm):
    """決めた順にツールを呼び、最後に文章を返す。届いたリクエストの要点を記録する。"""

    model: str = "scripted-fake-model"
    # send_mail の結果を渡されたときに、1 度だけ投げる例外。
    _error_after_tool: Exception | None = PrivateAttr(default=None)
    _tool_results: list[list[Any]] = PrivateAttr(default_factory=list)
    # 1 要素が 1 回の応答。リストを入れると、1 回の応答で複数のツールを呼ぶ。
    _calls: list[Any] = PrivateAttr(default_factory=list)
    _visible: list[set[str]] = PrivateAttr(default_factory=list)
    _instructions: list[str] = PrivateAttr(default_factory=list)

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse]:
        self._visible.append(set(llm_request.tools_dict))
        self._instructions.append(str(llm_request.config.system_instruction))
        responses = [p.function_response for p in llm_request.contents[-1].parts or []]
        self._tool_results.append([r.response for r in responses if r])
        if self._error_after_tool and any(r and r.name == "send_mail" for r in responses):
            error, self._error_after_tool = self._error_after_tool, None
            raise error
        step = self._calls.pop(0) if self._calls else None
        calls = step if isinstance(step, list) else [step] if step else []
        parts = [types.Part(function_call=call) for call in calls]
        yield LlmResponse(
            content=types.Content(role="model", parts=parts or [types.Part(text="終わりました")])
        )


def write_skill(root: Path, name: str, tools: list[str]) -> None:
    directory = root / name
    directory.mkdir()
    (directory / "SKILL.md").write_text(
        f"---\nname: {name}\ndescription: テスト用\n"
        f"metadata:\n  adk_additional_tools: {tools}\n---\n本文の手順\n",
        encoding="utf-8",
    )
