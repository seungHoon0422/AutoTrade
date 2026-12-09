/** 변경 이력 화면 문구 전부 (docs/steps/S6a.design.md 5절, 되돌리기 S6b.design.md 4절).
 * 확인한 것, 찾은 것은 서버가 제안을 만든 때 저장한 글자를 그대로 쓴다 (D50). */
import type { HistoryItem } from "../api";

export const TEXT = {
  pageTitle: "변경 이력",
  intro: "맨 위가 지금 규칙이에요. 금액은 그 규칙의 최근 모의매매 결과예요.",
  loading: "불러오고 있어요",
  error: "서버에 연결하지 못했어요.",
  retry: "다시 시도",
  noAgent: "에이전트가 아직 없어요.",
  startOnboarding: "진단 시작",

  /** 누가 */
  who: (item: HistoryItem): string =>
    item.source === "onboarding"
      ? "진단으로 만들었어요"
      : item.source === "proposal"
        ? item.by === "auto"
          ? "자동으로 바꿨어요"
          : "직접 승인했어요"
        : "직접 되돌렸어요",
  /** 무엇 (제안) "손절 기준 10%에서 12%로". 단위 %, 개 모두 "로" */
  what: (label: string, from: string, to: string) => `${label} ${from}에서 ${to}로`,
  firstRule: "처음 규칙",

  /** 무엇 (되돌리기) "처음 규칙으로" */
  rollbackWhat: (version: number) => `${ordinal(version)} 규칙으로`,

  changedSuffix: "에 바꿨어요",
  rolledBackSuffix: "에 되돌렸어요",
  createdSuffix: "에 만들었어요",

  rowChecked: "확인한 것",
  rowFound: "찾은 것",
  rowSo: "그래서",
  rowValidation: "검증",
  rowRun: "모의매매",
  rowRules: "규칙",

  evidenceLink: (date: string) => `${date} 기록 보기`,
  colBefore: "바꾸기 전",
  colAfter: "바꾼 뒤",
  autoNote: "결과가 낮지 않아서 자동으로 바꿨어요.",
  decisionsLink: "판단 기록 보기",
  noRun: "이 규칙으로는 아직 돌리지 않았어요.",
  run: "돌려 보기",
  /** 모의매매와 같은 POST = 다섯 해 계산 (L1e4b) */
  running: "다섯 해를 계산하고 있어요. 길면 20초쯤 걸려요.",
  pricesFailed: "시세를 받지 못했어요.",
  /** 저장해 둔 시세가 기록과 다름 (L1e3). 버튼 없음 */
  pricesMismatch: "저장해 둔 시세가 맞지 않아 계산을 멈췄어요.",
  diagnosisLink: "진단 결과 보기",

  /** 되돌리기 (S6b) */
  rowChanged: "바뀐 값",
  rowThen: "그때 결과",
  rollback: "되돌리기",
  rollbackCancel: "취소",
  /** 바뀌는 값은 "손절 기준은 12%에서 10%로"처럼 이미 이어 붙인 것. 설정 이름 셋 모두 받침으로 끝나 "은" */
  rollbackConfirm: (version: number, changed: string[]) =>
    `${ordinal(version)} 규칙으로 되돌릴까요? ${changed.join(", ")} 바뀌어요.`,
  rollbackChange: (label: string, from: string, to: string) => `${label}은 ${from}에서 ${to}로`,
  sameAsNow: "지금 규칙과 같아요.",
  rollbackFailed: "되돌리지 못했어요.",
} as const;

const ORDINALS = ["처음", "두 번째", "세 번째", "네 번째", "다섯 번째", "여섯 번째", "일곱 번째", "여덟 번째", "아홉 번째", "열 번째"];

/** 서수 = 버전 번호 (1 처음 … 10 열 번째, 11부터 "11번째"). 버전 코드는 화면에 쓰지 않는다 */
export function ordinal(version: number): string {
  return ORDINALS[version - 1] ?? `${version}번째`;
}

export const HISTORY_PATH = "/agent/history";
