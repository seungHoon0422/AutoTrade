/** 변경 이력 화면 문구 전부 (docs/steps/S6a.design.md 5절).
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

  /** 누가 (S6b 되돌리기 문구는 S6b에서) */
  who: (item: HistoryItem): string =>
    item.source === "onboarding"
      ? "진단으로 만들었어요"
      : item.source === "proposal"
        ? item.by === "auto"
          ? "자동으로 바꿨어요"
          : "직접 승인했어요"
        : "",
  /** 무엇 (제안) "손절 기준 10%에서 12%로". 단위 %, 개 모두 "로" */
  what: (label: string, from: string, to: string) => `${label} ${from}에서 ${to}로`,
  firstRule: "처음 규칙",

  changedSuffix: "에 바꿨어요",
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
  running: "시세를 받고 있어요",
  pricesFailed: "시세를 받지 못했어요.",
  diagnosisLink: "진단 결과 보기",
} as const;

export const HISTORY_PATH = "/agent/history";
