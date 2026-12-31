"""タスクを本番と同じエージェントで動かし、振る舞いを記録する。"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from app.services.agents.runtime import ChatAgentRuntime
from app.types.approvals import ApprovalDecision, ApprovalRequest
from app.utils.errors import to_user_facing_error
from google.adk.plugins.base_plugin import BasePlugin
from google.adk.tools.base_tool import BaseTool
from google.adk.tools.tool_context import ToolContext

from evals.cases import Case, Turn

_USER_ID = "eval-user"
_JAPAN = timezone(timedelta(hours=9))
# 拒否されても頼み続けるエージェントで、評価が終わらなくなるのを防ぐ。
_MAX_REJECTIONS = 3


class ToolRecorder(BasePlugin):
    """成功したツールと、読み込んだ Skill を記録する。本番のエージェントには手を入れない。"""

    def __init__(self) -> None:
        super().__init__(name="eval_tool_recorder")
        self.tools: list[str] = []
        self.skills: list[str] = []

    def clear(self) -> None:
        self.tools.clear()
        self.skills.clear()

    async def after_tool_callback(
        self,
        *,
        tool: BaseTool,
        tool_args: dict[str, Any],
        tool_context: ToolContext,
        result: Any,
    ) -> None:
        # 見えないツール・承認待ち・拒否した操作は、どれも error の付いた結果になる。
        if isinstance(result, dict) and "error" in result:
            return
        if tool.name == "load_skill":
            self.skills.append(str(tool_args.get("skill_name")))
        elif tool.name != "load_skill_resource":
            self.tools.append(tool.name)


class ModelUnavailableError(Exception):
    """鍵・モデル名・混雑・通信のせいで、エージェントの良し悪しを測れなかった。"""


@dataclass(frozen=True, slots=True)
class CaseResult:
    turns: list[Turn]
    problems: list[str]


async def run_case(case: Case, runtime: ChatAgentRuntime, recorder: ToolRecorder) -> CaseResult:
    """タスクを新しい会話で 1 回動かし、判定する。"""
    now = datetime.now(_JAPAN)
    try:
        turns, problems = await _converse(case, runtime, recorder)
    except Exception as exc:
        detail = f"{type(exc).__name__}: {exc}"
        code, _ = to_user_facing_error(exc)
        if code != "internal" or isinstance(exc.__cause__, httpx.TransportError):
            raise ModelUnavailableError(detail) from exc
        # 壊れたツールの呼び出しなど、エージェントの側の失敗は不合格に数える。
        return CaseResult(turns=[], problems=[f"応答に失敗した: {detail}"])
    return CaseResult(turns=turns, problems=problems + case.check(turns, now))


async def _converse(
    case: Case, runtime: ChatAgentRuntime, recorder: ToolRecorder
) -> tuple[list[Turn], list[str]]:
    conversation_id = str(uuid.uuid4())
    await runtime.ensure_session(conversation_id, _USER_ID)

    turns: list[Turn] = []
    for index, prompt in enumerate(case.prompts):
        recorder.clear()
        reply = ""
        approvals: list[str] = []
        outputs = runtime.stream_reply(
            conversation_id, _USER_ID, prompt, case.attachments if index == 0 else ()
        )
        rejections = 0
        while True:
            requests: list[ApprovalRequest] = []
            async for output in outputs:
                if isinstance(output, ApprovalRequest):
                    requests.append(output)
                else:
                    reply += output
            approvals += [request.title for request in requests]
            if not requests or rejections == _MAX_REJECTIONS:
                break
            rejections += 1
            # 評価で外部への送信や書き込みをしない。
            outputs = runtime.resume(
                conversation_id,
                _USER_ID,
                [ApprovalDecision(call_id=r.call_id, approved=False) for r in requests],
            )
        turns.append(
            Turn(
                reply=reply,
                tools=list(recorder.tools),
                skills=list(recorder.skills),
                approvals=approvals,
            )
        )
        if requests:
            return turns, [f"拒否しても承認を求め続けた: {approvals}"]
    return turns, []
