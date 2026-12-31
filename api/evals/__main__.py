"""評価のコマンド。`scripts/eval-agent.sh` から呼ぶ。

終了コード: 0 = すべて合格 / 1 = 不合格がある / 2 = モデルを呼べず、評価できなかった。
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from collections.abc import Sequence

from app.config import get_settings
from app.services.agents.runtime import create_chat_runtime
from google.adk.models.base_llm import BaseLlm

from evals.cases import CASES, Case
from evals.runner import CaseResult, ModelUnavailableError, ToolRecorder, run_case


def _positive_int(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("1 以上にしてください")
    return number


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="eval-agent.sh", description="エージェントの評価")
    names = [case.name for case in CASES]
    parser.add_argument("--case", action="append", choices=names, help="動かすタスク（複数可）")
    parser.add_argument("--repeat", type=_positive_int, default=3, help="繰り返す回数（既定 3）")
    parser.add_argument("--verbose", action="store_true", help="合格したときの返答も出す")
    return parser.parse_args(argv)


def _print_details(result: CaseResult) -> None:
    for problem in result.problems:
        print(f"    期待と違う点: {problem}")
    for turn in result.turns:
        print(f"    Skill: {turn.skills}  ツール: {turn.tools}  承認を求めた操作: {turn.approvals}")
        print("    返答: " + turn.reply.strip().replace("\n", "\n          "))


def _print_results(case: Case, results: Sequence[CaseResult], verbose: bool) -> None:
    passed = sum(not result.problems for result in results)
    label = "合格  " if passed == len(results) else "不合格"
    print(f"{label} {passed}/{len(results)}  {case.name}")
    for result in results:
        if result.problems or verbose:
            _print_details(result)


async def evaluate(
    cases: Sequence[Case],
    *,
    model: str | BaseLlm,
    repeat: int,
    max_retry_attempts: int,
    verbose: bool,
) -> int:
    """タスクを順に動かして結果を出し、終了コードを返す。"""
    recorder = ToolRecorder()
    # セッションはメモリに置く。評価の会話をアプリの DB に混ぜないため。
    runtime = await create_chat_runtime(
        database_url=None,
        model=model,
        max_retry_attempts=max_retry_attempts,
        plugins=[recorder],
    )
    all_passed = True
    try:
        for case in cases:
            results: list[CaseResult] = []
            try:
                for _ in range(repeat):
                    results.append(await run_case(case, runtime, recorder))
            except ModelUnavailableError as exc:
                # 鍵の誤りや混雑を不合格に数えると、エージェントが悪くなったように見えてしまう。
                # 済んだ分には料金がかかっているので、捨てずに出す。
                if results:
                    _print_results(case, results, verbose)
                print(f"モデルを呼べず、評価を途中で止めました: {exc}", file=sys.stderr)
                return 2
            _print_results(case, results, verbose)
            all_passed = all_passed and not any(result.problems for result in results)
    finally:
        await runtime.aclose()
    return 0 if all_passed else 1


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv)
    if not args.verbose:
        # ADK は失敗のたびに長いトレースを出し、結果が埋もれる。失敗の内容は evaluate が出す。
        logging.disable(logging.ERROR)
    settings = get_settings()
    cases = [case for case in CASES if not args.case or case.name in args.case]
    print(f"モデル: {settings.gemini_model}（{len(cases)} タスク x {args.repeat} 回）")
    return asyncio.run(
        evaluate(
            cases,
            model=settings.gemini_model,
            repeat=args.repeat,
            max_retry_attempts=settings.agent_retry_max_attempts,
            verbose=args.verbose,
        )
    )


if __name__ == "__main__":
    sys.exit(main())
