import { useState } from 'react';
import type { Approval, ApprovalDecision } from '../../types/api';
import { formatArgument } from '../../utils/format';
import './ApprovalCard.css';

type ApprovalCardProps = {
  approvals: Approval[]; // 1 つの発言が求めた操作すべて
  disabled: boolean;
  onDecide: (decisions: ApprovalDecision[]) => void;
};

const STATUS_LABELS: Record<Exclude<Approval['status'], 'pending'>, string> = {
  approved: '承認しました',
  rejected: '拒否しました',
  expired: '取り消されました（実行していません）',
};

/**
 * エージェントが実行しようとしている操作を見せ、承認か拒否を選ばせる。
 *
 * API は 1 つの発言の承認待ちにまとめて答える形なので、選びかけの答えはここで持ち、
 * すべて選ばれた時点で送る。
 */
export function ApprovalCard({ approvals, disabled, onDecide }: ApprovalCardProps) {
  const [choices, setChoices] = useState<Record<string, boolean>>({});
  const pending = approvals.filter((a) => a.status === 'pending');

  const choose = (id: string, approved: boolean) => {
    const next = { ...choices, [id]: approved };
    if (!pending.every((a) => a.id in next)) {
      setChoices(next);
    } else {
      // 送るのに失敗すると承認待ちに戻る。前の答えが残っていると、1 つ選び直しただけで
      // 残りの操作まで前の答えのまま送られるので、選び直しから始める。
      setChoices({});
      onDecide(pending.map((a) => ({ approval_id: a.id, approved: next[a.id] })));
    }
  };

  return (
    <div className="approval">
      {pending.length > 0 && (
        <p className="approval__lead">
          次の操作には承認が必要です。
          {pending.length > 1 && 'すべてに答えると続きが動きます。'}
          新しいメッセージを送ると取り消されます。
        </p>
      )}
      {approvals.map((approval) => (
        <section className="approval__item" key={approval.id} aria-label={approval.title}>
          <h3 className="approval__title">{approval.title}</h3>
          <dl className="approval__arguments">
            {Object.entries(approval.arguments).map(([name, value]) => (
              <div className="approval__argument" key={name}>
                <dt>{formatArgument(name)}</dt>
                <dd>{formatArgument(value)}</dd>
              </div>
            ))}
          </dl>
          {approval.status === 'pending' ? (
            <div className="approval__actions">
              <button
                type="button"
                className="approval__button"
                aria-label={`${approval.title}を承認する`}
                aria-pressed={choices[approval.id] === true}
                disabled={disabled}
                onClick={() => choose(approval.id, true)}
              >
                承認する
              </button>
              <button
                type="button"
                className="approval__button"
                aria-label={`${approval.title}を拒否する`}
                aria-pressed={choices[approval.id] === false}
                disabled={disabled}
                onClick={() => choose(approval.id, false)}
              >
                拒否する
              </button>
            </div>
          ) : (
            <p className="approval__status">{STATUS_LABELS[approval.status]}</p>
          )}
        </section>
      ))}
    </div>
  );
}
