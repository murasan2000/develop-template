# ADR-0014: Skill は ADK の SkillToolset に載せ、ツールはポリシーで絞って見せる

- Status: Amended by [ADR-0015](0015-tool-approval.md)
- Date: 2026-12-31

## Context

[ADR-0011](0011-app-agent-architecture.md) の構成のうち、ツールの宣言・Skill・ポリシーを実装する。
ADK 2.x には `SkillToolset` があり、「名前と説明だけを instruction に載せ、モデルが読み込んだら
本文を返し、その Skill が宣言したツールを見せる」ところまでを持っている。

## Decision

- Skill の読み込みは **ADK の `SkillToolset` を使い、自作しない**。Skill が使うツールは、
  ADK の決めた `metadata.adk_additional_tools` に書く。
- ツールは `agents/tools.py` の `TOOLS` に、宣言（副作用・扱うデータ）付きで登録する。宣言に
  既定値は無い。エージェントに直接渡さず、必ず `agents/skills.py` を通す。
- 可否は `app/services/policy/` の `decide_tool` が決める。ADK の型を持ち込まず、
  `SkillToolset` の `tool_filter` から呼ぶ。モデルを呼ぶたびに、その利用者の `Principal` で
  判定するので、一度読み込んだ Skill のツールも毎回ポリシーを通る。
- **承認の仕組みができるまで、承認が要るツールは見せない**。副作用のあるツールを登録しても
  動かない（安全側に倒れる）。
- Skill が登録の無いツールを宣言していたら起動を止める（ADK は黙って無視する）。
- `run_skill_script` は使わせない。API のプロセスと同じ権限でスクリプトが動くため。

## Consequences

- 副作用のあるツールは、承認の実装（契約の変更を伴う。murasan2000/develop-template#15）まで使えない。
- ツールを使う前に Skill を読み込むので、モデルの呼び出しが 1 回増える（会話ごとに 1 度）。
- `SkillToolset` の挙動は ADK の版に左右される。見えるツールの範囲は
  `api/tests/test_skills.py` が本物の ADK で検査する。

## Alternatives

- **Skill の読み込みを自作する**: 同じものを保守することになる。`SKILL.md` の形式も揃わなくなる。
- **ツールは常に全部見せ、実行の直前に止める**: 使えないツールの説明で文脈が膨らみ、モデルが
  選んでは断られる。
- **`allowed-tools` に使うツールを書く**: 標準の項目だが、意味は「承認なしで実行してよいツール」。
  許可を決めるのは Skill ではなくポリシーなので使わない。
