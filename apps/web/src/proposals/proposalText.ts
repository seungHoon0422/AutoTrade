/** 변경 제안 화면 문구 전부 (docs/steps/S5a.design.md 6절, S5b.design.md 7절).
 * 확인한 것·찾은 것·기대·위험 문장은 서버가 만든 때 저장한 글자를 그대로 쓴다 (D50). */
import type { KeyValueKey } from "../api";

export const TEXT = {
  pageTitle: "변경 제안",
  createdSuffix: "에 만들었어요",
  loading: "불러오고 있어요",
  error: "서버에 연결하지 못했어요.",
  retry: "다시 시도",
  noAgent: "에이전트가 아직 없어요.",
  startOnboarding: "진단 시작",
  none: "지금은 바꿀 게 없어요.",
  goSimulation: "돌려 보기",

  rowChecked: "확인한 것",
  rowFound: "찾은 것",
  rowSo: "그래서",
  rowExpected: "기대",
  rowRisk: "위험",
  evidenceLink: (date: string) => `${date} 기록 보기`,

  colNow: "지금",
  colNext: "바꾸면",
  /** 승인 뒤 그래서 표와 결과 줄 열 제목 */
  colBefore: "바꾸기 전",
  colAfter: "바꾼 뒤",
  caption: {
    position_size_pct: "1회 매수 비중을 바꾸면",
    max_positions: "최대 보유 종목을 바꾸면",
    stop_loss_pct: "손절 기준을 바꾸면",
  } satisfies Record<KeyValueKey, string>,

  reject: "거절",
  rejectFailed: "거절하지 못했어요.",
  rejected: "거절했어요. 지금 규칙 그대로예요.",
  agentLink: "내 에이전트",

  validate: "검증",
  approve: "승인",
  validateNote: (year: number) => `바꾼 규칙으로 ${year}년을 다시 계산해요.`,
  validating: "시세를 받고 있어요",
  pricesFailed: "시세를 받지 못했어요.",
  validateFailed: "검증하지 못했어요.",
  conditionsChanged: "계산 조건이 바뀌어서 비교할 수 없어요.",
  /** 저장해 둔 시세가 기록과 다름 (L1e3). 검증 버튼을 숨긴다 */
  pricesMismatch: "저장해 둔 시세가 맞지 않아 계산을 멈췄어요.",
  approveFailed: "승인하지 못했어요.",
  /** 설정 이름 셋 모두 받침으로 끝나 "이" */
  approved: (label: string, value: string) => `승인했어요. 이제 ${label}이 ${value}예요.`,
  expired: "규칙이 바뀌어서 더는 승인할 수 없어요.",
  /** 자동 적용 (S5c.design 5절). 설정 이름 셋 모두 받침으로 끝나 "이" */
  autoApplied: (label: string, value: string) => `자동으로 바꿨어요. 이제 ${label}이 ${value}예요.`,
  /** 문턱 미달로 그대로 둔 제안, 버튼 옆 */
  held: "결과가 낮아서 그대로 뒀어요.",

  rowResult: "결과",
  colCurrentRule: "지금 규칙이면",
  colChanged: "바꾸면",
  shortfall: (won: string) => `바꿨다면 ${won} 적었어요.`,

  /** 내 에이전트, 모의매매 화면의 링크 */
  waitingLink: "기다리는 제안이 있어요",
  autoAppliedLink: "규칙을 자동으로 바꿨어요",
} as const;

export const PROPOSALS_PATH = "/agent/proposals";
