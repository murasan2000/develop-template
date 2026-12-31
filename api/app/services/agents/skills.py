"""Skill とツールを、ポリシーを通してエージェントに渡す。

「最初は名前と説明だけを見せ、必要になったら本文と使うツールを渡す」仕組みは ADK の
`SkillToolset` が持っているので自作しない（ADR-0014）。このモジュールが足すのは次の 2 つ。

- 起動時の検査: Skill が登録の無いツールを宣言していたら起動を止める。ADK は黙って
  無視するため、そのままだと「Skill の手順どおりに動けない」ことに気づけない。
- ポリシー: モデルに見せるツールを、利用者ごとの判定で絞る。
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from google.adk.agents.readonly_context import ReadonlyContext
from google.adk.skills import Skill, load_skill_from_dir
from google.adk.tools.base_tool import BaseTool
from google.adk.tools.base_toolset import ToolPredicate
from google.adk.tools.function_tool import FunctionTool
from google.adk.tools.skill_toolset import SkillToolset

from app.services.agents.tools import TOOLS, RegisteredTool
from app.services.policy import Decision, ToolDeclaration, decide_tool
from app.types.principal import Principal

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
        # 承認を求める仕組みがまだ無いので、承認が要るツールは見せない。
        return decide_tool(principal, declaration) is Decision.ALLOW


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
        additional_tools=[FunctionTool(tool.function) for tool in tools],
        tool_filter=_PolicyFilter({tool.name: tool.declaration for tool in tools}),
    )
