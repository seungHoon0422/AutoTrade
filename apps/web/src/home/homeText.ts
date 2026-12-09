/** 홈 화면 문구 전부 (docs/steps/S8.design.md 5절). 공통 문구는 다른 화면과 같은 글자로 다시 적는다. */
import type { Home, KeyValueKey } from "../api";
import { ordinal } from "../agent/historyText";
import { formatLocalDay } from "../format";
import { KEY_VALUES } from "../onboarding/onboardingText";
import type { Stale } from "../simulation/simText";

export const TEXT = {
  pageTitle: "홈",
  loading: "불러오고 있어요",
  error: "서버에 연결하지 못했어요.",
  retry: "다시 시도",
  empty: "에이전트가 아직 없어요.",
  startOnboarding: "진단 시작",

  proposalLink: "보기",
  proposalLinkLabel: "제안 보기",

  hSimulation: "모의매매",
  hDecisions: "판단 기록",
  hAgent: "내 에이전트",
  hStocks: "종목",

  heading: (year: number, won: string) => `${year}년에 ${won}을 맡겼다면`,
  run: "돌려 보기",
  ruleChanged: "바뀐 규칙으로는 아직 돌리지 않았어요.",
  /** L1e.design 14절: 계산 조건만(v1 포함), 둘 다 */
  conditionsChanged: "바뀐 계산 조건으로는 아직 돌리지 않았어요.",
  bothChanged: "바뀐 규칙과 계산 조건으로는 아직 돌리지 않았어요.",
  chartLabel: (year: number) => `${year}년 날마다 바뀐 자산 그래프예요.`,

  risk: "성향",
  market: "시장",
  /** 맨 위 시장 줄: 화면 읽기 끝말 (S9b) */
  marketLink: "시장 보기",
  autoOn: "자동 적용이 켜져 있어요.",
  autoOff: "자동 적용은 꺼져 있어요.",
} as const;

/** 홈 바뀜 줄: 이유(staleOf) 하나에 줄 하나 */
export const HOME_STALE_LINE: Record<Stale, string> = {
  rule: TEXT.ruleChanged,
  conditions: TEXT.conditionsChanged,
  both: TEXT.bothChanged,
};

/** "손절 기준" + "%" */
function keyLabel(key: KeyValueKey): { label: string; unit: string } {
  const kv = KEY_VALUES.find((k) => k.key === key);
  return { label: kv?.label ?? key, unit: kv?.unit ?? "" };
}

/** 설정 이름 셋 모두 받침으로 끝나 "을", 단위 %, 개 모두 "로" */
export function proposalLine(change: { key: KeyValueKey; from: number; to: number }): string {
  const { label, unit } = keyLabel(change.key);
  return `${label}을 ${change.from}${unit}에서 ${change.to}${unit}로 바꾸자는 제안이 있어요.`;
}

/** 최근 변경 한 줄. 문장으로 만들 수 없으면 null */
export function changeLine(c: NonNullable<Home["last_change"]>): string | null {
  const day = formatLocalDay(c.created_at);
  if (c.source === "rollback") {
    return c.rollback_to === null ? null : `${day}에 ${ordinal(c.rollback_to)} 규칙으로 되돌렸어요.`;
  }
  const first = c.changes[0];
  if (c.source !== "proposal" || !first) return null;
  const { label, unit } = keyLabel(first.key);
  const how = c.by === "auto" ? "자동으로 " : "";
  return `${day}에 ${label}을 ${first.from}${unit}에서 ${first.to}${unit}로 ${how}바꿨어요.`;
}
