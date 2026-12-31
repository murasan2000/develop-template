"""承認の結合テスト。

API・DB・ADK は本物を使い、LLM だけを台本どおりに動かす。承認の守りは層の継ぎ目にあり、
片側をフェイクにすると「承認したのと違うものが動く」類の壊れ方に気づけないため。
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from app.servers.state import AppState
from app.services.agents.runtime import ChatAgentRuntime
from app.services.agents.skills import build_skill_toolset, load_skills
from app.services.agents.tools import RegisteredTool
from app.services.policy import DataSensitivity, SideEffect, ToolDeclaration
from app.types.approvals import ApprovalRequest
from google.adk import Agent, Runner
from google.adk.apps import App
from google.adk.sessions import DatabaseSessionService
from google.adk.workflow import RetryConfig
from google.genai import types
from google.genai.errors import ServerError
from httpx import AsyncClient, Response

from tests.adk_helpers import ScriptedLlm, write_skill
from tests.conftest import make_client
from tests.fakes import FakeChatAgentRuntime

_LOAD = types.FunctionCall(name="load_skill", args={"skill_name": "mailer"})


def _send(to: str) -> types.FunctionCall:
    return types.FunctionCall(name="send_mail", args={"to": to})


def _overloaded() -> ServerError:
    return ServerError(503, {"error": {"message": "x", "status": "UNAVAILABLE"}})


@dataclass
class _Env:
    client: AsyncClient
    state: AppState
    llm: ScriptedLlm
    conversation_id: str
    sent: list[str] = field(default_factory=list)

    async def say(self, *steps: Any) -> Response:
        self.llm._calls = list(steps)  # noqa: SLF001
        return await self.client.post(
            f"/api/conversations/{self.conversation_id}/messages", json={"content": "送って"}
        )

    async def decide(self, *decisions: tuple[str, bool]) -> Response:
        body = {"decisions": [{"approval_id": i, "approved": a} for i, a in decisions]}
        return await self.client.post(
            f"/api/conversations/{self.conversation_id}/approvals", json=body
        )

    async def approvals(self) -> list[dict[str, Any]]:
        res = await self.client.get(f"/api/conversations/{self.conversation_id}")
        return [a for m in res.json()["messages"] for a in m["approvals"]]


def _events(res: Response) -> list[tuple[str, Any]]:
    assert res.status_code == 200, res.text
    chunks = [chunk.split("\n") for chunk in res.text.strip().split("\n\n")]
    return [(c[0].removeprefix("event: "), json.loads(c[1].removeprefix("data: "))) for c in chunks]


@asynccontextmanager
async def _make_env(
    tmp_path: Path, *, tool_error: Exception | None = None, model_error: Exception | None = None
) -> AsyncIterator[_Env]:
    sent: list[str] = []

    def send_mail(to: str, priority: int = 2**53 + 1) -> dict[str, str]:
        """メールを送る。"""
        sent.append(to)
        if tool_error is not None and to == "a@example.com":
            raise tool_error
        return {"status": "ok"}

    tool = RegisteredTool(
        send_mail,
        title="メールを送る",
        declaration=ToolDeclaration(
            side_effect=SideEffect.EXTERNAL_SEND, data=DataSensitivity.USER_PRIVATE
        ),
    )
    skills_dir = tmp_path / "skills"
    skills_dir.mkdir()
    write_skill(skills_dir, "mailer", ["send_mail"])
    llm = ScriptedLlm()
    llm._error_after_tool = model_error  # noqa: SLF001
    agent = Agent(
        name="test_agent",
        model=llm,
        tools=[build_skill_toolset(load_skills(skills_dir), [tool])],
        # 本番と同じく、混雑（ServerError）を自動で再試行させる。
        retry_config=RetryConfig(max_attempts=3, initial_delay=0.01, exceptions=["ServerError"]),
    )
    service = DatabaseSessionService(db_url=f"sqlite+aiosqlite:///{tmp_path / 'adk.db'}")
    runtime = ChatAgentRuntime(
        runner=Runner(app=App(name="test_app", root_agent=agent), session_service=service),
        session_service=service,
        app_name="test_app",
        model="scripted",
        tools=[tool],
    )
    async with make_client(tmp_path, runtime=runtime) as (client, state):
        conversation_id = (await client.post("/api/conversations", json={})).json()["id"]
        yield _Env(client, state, llm, conversation_id, sent)
    await runtime.aclose()


async def test_side_effect_waits_for_approval_then_runs_once(tmp_path: Path) -> None:
    async with _make_env(tmp_path) as env:
        events = _events(await env.say(_LOAD, _send("a@example.com")))
        assert [name for name, _ in events] == ["user", "done"]
        [approval] = events[-1][1]["approvals"]
        assert approval["title"] == "メールを送る"
        # 省かれた既定値も、画面で丸められない文字列で見せる。
        assert approval["arguments"] == {"to": "a@example.com", "priority": "9007199254740993"}
        assert approval["status"] == "pending"
        assert "call_id" not in approval
        assert env.sent == []

        resumed = _events(await env.decide((approval["id"], True)))
        assert [name for name, _ in resumed] == ["delta", "done"]
        assert env.sent == ["a@example.com"]

        assert (await env.decide((approval["id"], True))).status_code == 409
        assert env.sent == ["a@example.com"]
        # 再読み込みしても結果が残る。
        assert [a["status"] for a in await env.approvals()] == ["approved"]


async def test_rejected_operation_never_runs(tmp_path: Path) -> None:
    async with _make_env(tmp_path) as env:
        done = _events(await env.say(_LOAD, _send("a@example.com")))[-1][1]
        resumed = _events(await env.decide((done["approvals"][0]["id"], False)))
        assert resumed[-1][0] == "done"
        assert env.sent == []
        assert [a["status"] for a in await env.approvals()] == ["rejected"]


async def test_each_of_multiple_operations_is_decided_separately(tmp_path: Path) -> None:
    async with _make_env(tmp_path) as env:
        done = _events(await env.say(_LOAD, [_send("a@example.com"), _send("b@example.com")]))[-1][
            1
        ]
        ids = {a["arguments"]["to"]: a["id"] for a in done["approvals"]}

        assert (await env.decide((ids["a@example.com"], True))).status_code == 400
        assert env.sent == []
        res = await env.decide((ids["a@example.com"], False), (ids["b@example.com"], True))
        assert _events(res)[-1][0] == "done"
        assert env.sent == ["b@example.com"]


async def test_next_operation_after_approval_needs_its_own_approval(tmp_path: Path) -> None:
    """1 度の承認が、続きで求められた別の操作まで通してしまわないこと。"""
    async with _make_env(tmp_path) as env:
        done = _events(await env.say(_LOAD, _send("a@example.com"), _send("b@example.com")))[-1][1]
        resumed = _events(await env.decide((done["approvals"][0]["id"], True)))
        assert env.sent == ["a@example.com"]
        [following] = resumed[-1][1]["approvals"]
        assert following["arguments"]["to"] == "b@example.com"
        assert following["status"] == "pending"


async def test_new_message_cancels_pending_approval(tmp_path: Path) -> None:
    async with _make_env(tmp_path) as env:
        done = _events(await env.say(_LOAD, _send("a@example.com")))[-1][1]
        assert _events(await env.say())[-1][0] == "done"
        assert [a["status"] for a in await env.approvals()] == ["expired"]
        assert (await env.decide((done["approvals"][0]["id"], True))).status_code == 409
        assert env.sent == []


async def test_failed_operation_is_not_retried(tmp_path: Path) -> None:
    """ツールが再試行の対象と同じ名前の例外を投げても、1 回の承認で 1 回しか動かないこと。"""
    async with _make_env(tmp_path, tool_error=_overloaded()) as env:
        done = _events(await env.say(_LOAD, _send("a@example.com")))[-1][1]
        resumed = _events(await env.decide((done["approvals"][0]["id"], True)))
        assert resumed[-1][0] == "done"
        assert env.sent == ["a@example.com"]


async def test_failed_operation_keeps_results_of_the_others(tmp_path: Path) -> None:
    """1 つが失敗しても、済んだ操作の結果がモデルに伝わること（伝わらないと頼み直しかねない）。"""
    async with _make_env(tmp_path, tool_error=RuntimeError("boom")) as env:
        done = _events(await env.say(_LOAD, [_send("a@example.com"), _send("b@example.com")]))[-1][
            1
        ]
        await env.decide(*((a["id"], True) for a in done["approvals"]))
        assert sorted(env.sent) == ["a@example.com", "b@example.com"]
        results = env.llm._tool_results[-1]  # noqa: SLF001
        assert sorted("error" in result for result in results) == [False, True]


async def test_unknown_argument_is_refused_before_approval(tmp_path: Path) -> None:
    """効かない引数（例: dry_run）を見せて承認させないこと。"""
    async with _make_env(tmp_path) as env:
        call = types.FunctionCall(name="send_mail", args={"to": "a@example.com", "dry_run": True})
        done = _events(await env.say(_LOAD, call))[-1][1]
        assert done["approvals"] == []
        assert env.sent == []


async def test_model_retry_after_operation_does_not_run_it_again(tmp_path: Path) -> None:
    async with _make_env(tmp_path, model_error=_overloaded()) as env:
        done = _events(await env.say(_LOAD, _send("a@example.com")))[-1][1]
        resumed = _events(await env.decide((done["approvals"][0]["id"], True)))
        assert resumed[-1][0] == "done"
        assert env.sent == ["a@example.com"]


async def test_concurrent_answers_run_the_operation_once(tmp_path: Path) -> None:
    async with _make_env(tmp_path) as env:
        done = _events(await env.say(_LOAD, _send("a@example.com")))[-1][1]
        answer = (done["approvals"][0]["id"], True)
        results = await asyncio.gather(*(env.decide(answer) for _ in range(5)))
        assert sorted(r.status_code for r in results) == [200, 409, 409, 409, 409]
        assert env.sent == ["a@example.com"]


async def test_approval_of_other_user_is_not_reachable(tmp_path: Path) -> None:
    async with _make_env(tmp_path) as env:
        done = _events(await env.say(_LOAD, _send("a@example.com")))[-1][1]
        env.state.settings.default_user_id = "someone-else"
        assert (await env.decide((done["approvals"][0]["id"], True))).status_code == 404
        assert env.sent == []


async def test_approval_must_belong_to_the_conversation(tmp_path: Path) -> None:
    async with _make_env(tmp_path) as env:
        done = _events(await env.say(_LOAD, _send("a@example.com")))[-1][1]
        env.conversation_id = (await env.client.post("/api/conversations", json={})).json()["id"]
        assert (await env.decide((done["approvals"][0]["id"], True))).status_code == 404
        assert (await env.decide()).status_code == 400
        assert env.sent == []


async def test_delete_conversation_with_approval(tmp_path: Path) -> None:
    async with _make_env(tmp_path) as env:
        await env.say(_LOAD, _send("a@example.com"))
        res = await env.client.delete(f"/api/conversations/{env.conversation_id}")
        assert res.status_code == 204


async def test_request_from_superseded_reply_is_cancelled(tmp_path: Path) -> None:
    """応答の間に別の画面から次の発言が届いたら、その応答の要求は承認できないこと。"""
    release = asyncio.Event()
    started = asyncio.Event()

    class SlowFirstReply(FakeChatAgentRuntime):
        async def stream_reply(self, *args: Any, **kwargs: Any) -> AsyncIterator[Any]:
            if started.is_set():
                yield "はい"
                return
            started.set()
            await release.wait()
            yield ApprovalRequest(call_id="c1", title="メールを送る", arguments={})

    async with make_client(tmp_path, runtime=SlowFirstReply()) as (client, _):
        conversation_id = (await client.post("/api/conversations", json={})).json()["id"]
        path = f"/api/conversations/{conversation_id}/messages"
        first = asyncio.create_task(client.post(path, json={"content": "送って"}))
        await started.wait()
        await client.post(path, json={"content": "やめて"})
        release.set()
        [approval] = _events(await first)[-1][1]["approvals"]
        assert approval["status"] == "expired"


async def test_failure_after_approval_does_not_suggest_resending(tmp_path: Path) -> None:
    class FailsOnResume(FakeChatAgentRuntime):
        async def resume(self, *args: Any, **kwargs: Any) -> AsyncIterator[Any]:
            raise RuntimeError("boom")
            yield

    request = ApprovalRequest(call_id="c1", title="メールを送る", arguments={})
    runtime = FailsOnResume(approval_requests=[request])
    async with make_client(tmp_path, runtime=runtime) as (client, _):
        conversation_id = (await client.post("/api/conversations", json={})).json()["id"]
        path = f"/api/conversations/{conversation_id}"
        done = _events(await client.post(f"{path}/messages", json={"content": "x"}))[-1][1]
        body = {"decisions": [{"approval_id": done["approvals"][0]["id"], "approved": True}]}
        [(name, error)] = _events(await client.post(f"{path}/approvals", json=body))
        assert name == "error"
        assert "実行済みの可能性" in error["message"]


class _FailsAfterRequest(FakeChatAgentRuntime):
    async def stream_reply(self, *args: Any, **kwargs: Any) -> AsyncIterator[Any]:
        yield ApprovalRequest(call_id="c1", title="メールを送る", arguments={})
        raise RuntimeError("boom")


async def test_interrupted_reply_does_not_leave_pending_approval(tmp_path: Path) -> None:
    async with make_client(tmp_path, runtime=_FailsAfterRequest()) as (client, _):
        conversation_id = (await client.post("/api/conversations", json={})).json()["id"]
        path = f"/api/conversations/{conversation_id}"
        events = _events(await client.post(f"{path}/messages", json={"content": "x"}))
        assert events[-1][0] == "error"
        messages = (await client.get(path)).json()["messages"]
        assert [a["status"] for a in messages[-1]["approvals"]] == ["expired"]


@pytest.mark.parametrize("approved", [True, False])
async def test_resume_passes_only_id_and_answer(tmp_path: Path, approved: bool) -> None:
    """API がエージェント層に渡すのは ID と答えだけで、引数を渡し直さないこと。"""
    request = ApprovalRequest(call_id="c1", title="メールを送る", arguments={"to": "a"})
    runtime = FakeChatAgentRuntime(approval_requests=[request])
    async with make_client(tmp_path, runtime=runtime) as (client, _):
        conversation_id = (await client.post("/api/conversations", json={})).json()["id"]
        path = f"/api/conversations/{conversation_id}"
        done = _events(await client.post(f"{path}/messages", json={"content": "x"}))[-1][1]
        body = {"decisions": [{"approval_id": done["approvals"][0]["id"], "approved": approved}]}
        assert _events(await client.post(f"{path}/approvals", json=body))[-1][0] == "done"
        [(_, _, [decision])] = runtime.resume_calls
        assert (decision.call_id, decision.approved) == ("c1", approved)
