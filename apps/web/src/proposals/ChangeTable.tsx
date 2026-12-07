import type { KeyValueKey } from "../api";
import { TEXT as AGENT_TEXT } from "../agent/agentText";
import { computeMoney, DEFAULT_AMOUNT_MAN, WON_PER_MAN, type Money } from "../agent/money";
import { formatWon } from "../format";
import { KEY_VALUES } from "../onboarding/onboardingText";
import { TEXT } from "./proposalText";

/** 바뀌는 키 → 금액 행이 쓰는 칸 (S2 EDITABLE_ROWS.amount와 같은 짝) */
const AMOUNT_OF: Record<KeyValueKey, keyof Money> = {
  position_size_pct: "buy",
  max_positions: "invest",
  stop_loss_pct: "stop",
};

interface Props {
  change: { key: KeyValueKey; from: number; to: number };
  /** 금액 계산 기준 세 값. 제안 화면 = 지금 에이전트, 변경 이력 = 그 버전 (S6a) */
  keyValues: Record<KeyValueKey, number>;
  /** 승인 뒤면 열 제목이 바꾸기 전 / 바꾼 뒤 */
  approved: boolean;
}

/** "그래서" 표 (S5a.design). 바뀌는 키만 전 / 후 값으로 바꿔 1,000만 원 기준 금액 (S2 computeMoney 그대로) */
export default function ChangeTable({ change, keyValues, approved }: Props) {
  const { key, from, to } = change;
  const kv = KEY_VALUES.find((k) => k.key === key);
  const base = DEFAULT_AMOUNT_MAN * WON_PER_MAN;
  const now = computeMoney(base, { ...keyValues, [key]: from });
  const next = computeMoney(base, { ...keyValues, [key]: to });
  const amount = AMOUNT_OF[key];
  const unit = kv?.unit ?? "";

  return (
    <table className="basis-table prop-table">
      <caption className="sim-sr">{TEXT.caption[key]}</caption>
      <thead>
        <tr>
          <td />
          <th scope="col">{approved ? TEXT.colBefore : TEXT.colNow}</th>
          <th scope="col">{approved ? TEXT.colAfter : TEXT.colNext}</th>
        </tr>
      </thead>
      <tbody>
        <tr>
          <th scope="row">
            {kv?.label ?? key}
            <span className="basis-source">{kv?.sub}</span>
          </th>
          <td className="prop-now">
            {from}
            {unit}
          </td>
          <td className="prop-next">
            {to}
            {unit}
          </td>
        </tr>
        <tr>
          <th scope="row">
            {AGENT_TEXT.colAmount(formatWon(base))}
            <span className="basis-source">{AGENT_TEXT.rowSub[key]}</span>
          </th>
          <td className="prop-now">{formatWon(now[amount])}</td>
          <td className="prop-next">{formatWon(next[amount])}</td>
        </tr>
      </tbody>
    </table>
  );
}
