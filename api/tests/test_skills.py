"""Skill・ツールの宣言・ポリシーの結合テスト。

LLM だけを台本どおりに動くフェイクにし、ADK の Agent / Runner / SkillToolset は本物を使う。
「モデルに何が見えるか」が守りの中身なので、モデルに届いたリクエストを見て確かめる。
"""

from __future__ import annotations

from collections.abc import AsyncGenerator, Sequence
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from app.services.agents import create_chat_runtime
from app.services.agents.skills import build_skill_toolset, load_skills
from app.services.agents.tools import TOOLS, RegisteredTool, get_current_time
from app.services.policy import (
    DataSensitivity,
    Decision,
    SideEffect,
    ToolDeclaration,
    decide_tool,
)
from app.types.principal import Principal
from google.adk import Agent, Runner
from google.adk.apps import App
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.adk.sessions import InMemorySessionService
from google.adk.skills import Skill
from google.genai import types
from pydantic import PrivateAttr

_READ_TOOLS = {"load_skill", "load_skill_resource"}


class _ScriptedLlm(BaseLlm):
    """決めた順にツールを呼び、最後に文章を返す。届いたリクエストの要点を記録する。"""

    model: str = "scripted-fake-model"
    _calls: list[types.FunctionCall] = PrivateAttr(default_factory=list)
    _visible: list[set[str]] = PrivateAttr(default_factory=list)
    _instructions: list[str] = PrivateAttr(default_factory=list)

    async def generate_content_async(
        self, llm_request: LlmRequest, stream: bool = False
    ) -> AsyncGenerator[LlmResponse]:
        self._visible.append(set(llm_request.tools_dict))
        self._instructions.append(str(llm_request.config.system_instruction))
        part = (
            types.Part(function_call=self._calls.pop(0))
            if self._calls
            else types.Part(text="終わりました")
        )
        yield LlmResponse(content=types.Content(role="model", parts=[part]))


def _load(name: str) -> types.FunctionCall:
    return types.FunctionCall(name="load_skill", args={"skill_name": name})


async def _run(
    llm: _ScriptedLlm,
    calls: list[types.FunctionCall],
    *,
    skills: Sequence[Skill] | None = None,
    tools: Sequence[RegisteredTool] = TOOLS,
) -> list[Any]:
    """1 ターン動かし、ツールの戻り値を順に返す。"""
    llm._calls = calls  # noqa: SLF001
    agent = Agent(name="test_agent", model=llm, tools=[build_skill_toolset(skills, tools)])
    service = InMemorySessionService()
    await service.create_session(app_name="test_app", user_id="alice", session_id="s1")
    runner = Runner(app=App(name="test_app", root_agent=agent), session_service=service)
    message = types.Content(role="user", parts=[types.Part(text="お願い")])
    responses: list[Any] = []
    async for event in runner.run_async(user_id="alice", session_id="s1", new_message=message):
        responses.extend(r.response for r in event.get_function_responses())
    return responses


def _write_skill(root: Path, name: str, tools: list[str]) -> None:
    directory = root / name
    directory.mkdir()
    (directory / "SKILL.md").write_text(
        f"---\nname: {name}\ndescription: テスト用\n"
        f"metadata:\n  adk_additional_tools: {tools}\n---\n本文の手順\n",
        encoding="utf-8",
    )


async def test_tool_becomes_visible_only_after_its_skill_is_loaded() -> None:
    llm = _ScriptedLlm()
    responses = await _run(
        llm, [_load("date-and-time"), types.FunctionCall(name="get_current_time", args={})]
    )

    assert llm._visible[0] == _READ_TOOLS  # noqa: SLF001
    assert llm._visible[1] == _READ_TOOLS | {"get_current_time"}  # noqa: SLF001
    assert responses[1]["status"] == "ok"


async def test_instruction_lists_skill_description_but_not_its_body() -> None:
    llm = _ScriptedLlm()
    await _run(llm, [])

    skill = next(s for s in load_skills() if s.name == "date-and-time")
    instruction = llm._instructions[0]  # noqa: SLF001
    assert skill.name in instruction
    assert skill.description in instruction
    assert "# 日付と時刻に答える" not in instruction


async def test_tool_with_side_effect_is_hidden_and_cannot_run(tmp_path: Path) -> None:
    """承認の仕組みができるまで、副作用のあるツールは名前を言い当てられても動かないこと。"""
    sent: list[str] = []

    def send_mail(body: str) -> dict[str, str]:
        """メールを送る。"""
        sent.append(body)
        return {"status": "ok"}

    tool = RegisteredTool(
        send_mail,
        ToolDeclaration(side_effect=SideEffect.EXTERNAL_SEND, data=DataSensitivity.USER_PRIVATE),
    )
    _write_skill(tmp_path, "mailer", ["send_mail"])
    llm = _ScriptedLlm()
    responses = await _run(
        llm,
        [_load("mailer"), types.FunctionCall(name="send_mail", args={"body": "x"})],
        skills=load_skills(tmp_path),
        tools=[tool],
    )

    # 会話は止まらず、使えないことだけがモデルに返る。
    assert "error" in responses[1]
    assert len(llm._visible) == 3  # noqa: SLF001
    assert all(visible == _READ_TOOLS for visible in llm._visible)  # noqa: SLF001
    assert sent == []


def test_skill_declaring_unregistered_tool_stops_startup(tmp_path: Path) -> None:
    _write_skill(tmp_path, "broken", ["no_such_tool"])
    with pytest.raises(ValueError, match="no_such_tool"):
        build_skill_toolset(load_skills(tmp_path))


def test_misplaced_skill_file_stops_startup(tmp_path: Path) -> None:
    """Skill の置き忘れや置き場所の誤りが、黙って無視されないこと。"""
    (tmp_path / "empty").mkdir()
    with pytest.raises(FileNotFoundError):
        load_skills(tmp_path)
    with pytest.raises(FileNotFoundError):
        load_skills(tmp_path / "missing")


def test_current_time_weekday_matches_japan_date() -> None:
    result = get_current_time()
    japan = datetime.fromisoformat(result["japan_iso8601"])
    assert japan == datetime.fromisoformat(result["iso8601"])
    assert japan.utcoffset() == timedelta(hours=9)
    assert result["japan_weekday"] == "月火水木金土日"[japan.weekday()] + "曜日"


@pytest.mark.parametrize(
    ("side_effect", "expected"),
    [
        (SideEffect.NONE, Decision.ALLOW),
        (SideEffect.WRITE, Decision.NEEDS_APPROVAL),
        (SideEffect.EXTERNAL_SEND, Decision.NEEDS_APPROVAL),
    ],
)
@pytest.mark.parametrize("data", list(DataSensitivity))
def test_default_policy(side_effect: SideEffect, data: DataSensitivity, expected: Decision) -> None:
    declaration = ToolDeclaration(side_effect=side_effect, data=data)
    assert decide_tool(Principal(user_id="alice"), declaration) is expected


async def test_chat_agent_gets_tools_only_through_skills() -> None:
    """`chat.py` がツールを直接渡し、ポリシーを素通りさせていないこと。"""
    runtime = await create_chat_runtime(database_url=None, model="gemini-3.8-flash")
    try:
        agent = runtime._runner.agent  # noqa: SLF001
        assert isinstance(agent, Agent)
        assert [tool.name for tool in await agent.canonical_tools()] == sorted(_READ_TOOLS)
    finally:
        await runtime.aclose()
