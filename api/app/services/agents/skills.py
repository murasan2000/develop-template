"""Skill とツールを、ポリシーを通してエージェントに渡す。

「最初は名前と説明だけを見せ、必要になったら本文と使うツールを渡す」仕組みは ADK の
`SkillToolset` が持っているので自作しない（ADR-0014）。このモジュールが足すのは次の 2 つ。

- 起動時の検査: Skill が登録の無いツールを宣言していたら起動を止める。ADK は黙って
  無視するため、そのままだと「Skill の手順どおりに動けない」ことに気づけない。
- ポリシー: モデルに見せるツールを利用者ごとの判定で絞り、承認が要るものは実行の直前で止める。
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from google.adk.agents.readonly_context import ReadonlyContext
from google.adk.skills import Skill, load_skill_from_dir
from google.adk.tools.base_tool import BaseTool
from google.adk.tools.base_toolset import ToolPredicate
from google.adk.tools.function_tool import FunctionTool
from google.adk.tools.skill_toolset import SkillToolset
from google.adk.tools.tool_context import ToolContext

from app.services.agents.tools import TOOLS, RegisteredTool
from app.services.policy import Decision, SideEffect, ToolDeclaration, decide_tool
from app.types.principal import Principal

logger = logging.getLogger(__name__)

SKILLS_DIR = Path(__file__).resolve().parents[2] / "skills"

# Skill が使うツールを書く frontmatter のキー（`metadata` の下）。ADK の決めた名前。
_SKILL_TOOLS_KEY = "adk_additional_tools"

# ADK が用意するツールのうち、使わせるもの。リポジトリでレビュー済みの Skill を読むだけなので
# 宣言の対象外にしている。`list_skills` は、一覧を最初から instruction に載せるので要らない。
# `run_skill_script` は、API のプロセスと同じ権限でスクリプトが動くため使わせない。
_SKILL_READ_TOOLS = frozenset({"load_skill", "load_skill_resource"})


def load_skills(skills_dir: Path = SKILLS_DIR) -> list[Skill]:
    """Skill をすべて読み込む。壊れた Skill は飛ばさず、例外で起動を止める。"""
    # `SKILL.md` のあるディレクトリだけを拾うと、置き忘れや名前の誤りに気づけない。
    # 全ディレクトリを読ませて失敗させる（`skills_dir` が無いときは iterdir が例外を投げる）。
    directories = sorted(
        path
        for path in skills_dir.iterdir()
        if path.is_dir() and not path.name.startswith((".", "_"))
    )
    return [load_skill_from_dir(directory) for directory in directories]


def _validate_skill_tools(skills: Sequence[Skill], tools: Sequence[RegisteredTool]) -> None:
    registered = {tool.name for tool in tools}
    for skill in skills:
        unknown = set(skill.frontmatter.metadata.get(_SKILL_TOOLS_KEY, [])) - registered
        if unknown:
            raise ValueError(
                f"Skill '{skill.name}' が、登録されていないツールを宣言しています: {sorted(unknown)}"
            )


class _PolicyFilter(ToolPredicate):
    """モデルに見せるツールを、モデルを呼ぶたびにポリシーで絞る。

    見せなかったツールは ADK が呼び出しも受け付けないため、モデルが名前を言い当てても動かない。
    """

    def __init__(self, declarations: dict[str, ToolDeclaration]) -> None:
        self._declarations = declarations

    def __call__(self, tool: BaseTool, readonly_context: ReadonlyContext | None = None) -> bool:
        if tool.name in _SKILL_READ_TOOLS:
            return True
        declaration = self._declarations.get(tool.name)
        if declaration is None or readonly_context is None:
            # 宣言が無い・誰の依頼か分からないものは、使わせない側に倒す。
            return False
        principal = Principal(user_id=readonly_context.user_id)
        return decide_tool(principal, declaration) is not Decision.DENY


class _PolicyTool(FunctionTool):
    """承認が要るなら、実行せずに ADK の確認の仕組みで止まるツール。

    登録時の固定値ではなく呼び出しのたびに判定する。利用者によって答えが変わり得るため。
    """

    def __init__(self, tool: RegisteredTool) -> None:
        super().__init__(tool.function)
        self._tool = tool

    async def check_require_confirmation(
        self, args: dict[str, Any], tool_context: ToolContext
    ) -> bool:
        principal = Principal(user_id=tool_context.user_id)
        return decide_tool(principal, self._tool.declaration) is not Decision.ALLOW

    async def run_async(self, *, args: dict[str, Any], tool_context: ToolContext) -> Any:
        if self._tool.declaration.side_effect is SideEffect.NONE:
            return await super().run_async(args=args, tool_context=tool_context)

        unknown = sorted(args.keys() - self._tool.parameters.keys())
        if unknown:
            # ADK は知らない引数を黙って捨てる。「試すだけ」のような効かない引数を見て承認させない
            # ために、承認を求める前に断る。
            return {"error": f"知らない引数があります: {unknown}"}
        try:
            return await super().run_async(args=args, tool_context=tool_context)
        except Exception:
            # 例外のまま出すと、(1) `retry_config` の対象と同じ名前なら 1 回の承認で何度も動き、
            # (2) 同時に承認した他の操作の結果まで履歴から失われ、モデルがもう一度頼みかねない。
            # 失敗を結果としてモデルに渡し、原因はログに残す。
            logger.exception("approved tool failed: %s", self.name)
            return {
                "error": "操作に失敗しました。途中まで実行された可能性があります。"
                "そのことを利用者に伝え、頼まれるまで同じ操作を繰り返さないでください。"
            }


def build_skill_toolset(
    skills: Sequence[Skill] | None = None, tools: Sequence[RegisteredTool] = TOOLS
) -> SkillToolset:
    """Skill とツールを、ポリシーで絞る 1 つのツールセットにまとめる。

    ツールは、それを宣言した Skill を会話の中で読み込むまでモデルに見えない（最小権限）。
    """
    skills = load_skills() if skills is None else skills
    _validate_skill_tools(skills, tools)
    return SkillToolset(
        skills=list(skills),
        additional_tools=[_PolicyTool(tool) for tool in tools],
        tool_filter=_PolicyFilter({tool.name: tool.declaration for tool in tools}),
    )
