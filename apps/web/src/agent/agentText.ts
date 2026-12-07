/** 내 에이전트 화면 문구 전부 + 원문 이름·순서 (docs/steps/S2.design.md 5절). */

export const TEXT = {
  pageTitle: "내 에이전트",
  createdSuffix: "에 만들었어요",
  loading: "불러오고 있어요",
  error: "서버에 연결하지 못했어요.",
  retry: "다시 시도",
  empty: "에이전트가 아직 없어요.",
  startOnboarding: "진단 시작",

  // 금액 블록
  moneyHeading: (won: string) => `${won}을 맡기면`,
  moneyChange: "금액 변경",
  moneyNote: "계산해 보는 금액이라 저장되지 않아요.",
  editUnit: "만 원",
  editApply: "적용",
  editCancel: "취소",
  editHint: "100만 원에서 10억 원 사이로 넣어 주세요.",
  editLabel: "맡길 금액, 만 원 단위",
  allStopLabel: (n: number) => `${n}종목 모두 손절하면`,
  allStopPct: (pct: string) => `맡긴 돈의 ${pct}`,
  barLabel: (n: number) => `${n}종목을 다 채우면`,
  barInvest: "투자",
  barCash: "현금",
  barAria: (invest: string, cash: string) => `투자 ${invest}, 현금 ${cash}`,

  // 고칠 수 있는 것
  editableHeading: "에이전트가 고칠 수 있는 것",
  editableNote: "에이전트가 바꾸자고 해도, 승인하기 전엔 바뀌지 않아요.",
  /** 자동 적용이 켜져 있을 때 (S5c.design 5절) */
  editableNoteAuto: "검증 결과가 지금보다 낮지 않은 제안은 승인 없이 바로 적용돼요.",
  colSetting: "설정",
  colAmount: (won: string) => `${won}이면`,
  rowSub: {
    position_size_pct: "종목 하나에 이만큼 써요",
    max_positions: "다 채우면 이만큼 들어가요",
    stop_loss_pct: "한 종목을 손절하면 이만큼 잃어요",
  },
  countUnit: "개",
  pctUnit: "%",

  // 자동 적용 스위치 (S5c.design 5절)
  autoApplyLabel: "자동 적용",
  autoApplySub: "에이전트는 바꿀 수 없어요.",
  autoApplyConfirm: "켤까요? 검증 결과가 지금보다 낮지 않으면 승인 없이 바로 적용돼요.",
  autoApplyOn: "켜기",
  autoApplyCancel: "취소",
  autoApplyFailed: "바꾸지 못했어요.",

  // 고칠 수 없는 것
  lockedHeading: "에이전트가 고칠 수 없는 것",
  lockedNote: "에이전트는 바꿀 수 없어요.",
  modeLabel: "실행 모드",
  mode: {
    paper: { value: "모의 계좌", sub: "실제 돈으로는 주문하지 않아요" },
    live: { value: "실제 계좌", sub: "실제 돈으로 주문해요" },
  },
  lossLimitLabel: "손실 한도",
  lossLimitNone: "아직 없어요",

  // 원문
  rawShow: "원문 보기",
  rawHide: "원문 접기",
  rawLabel: (name: string) => `${name} 원문`,
} as const;

/** 원문 표시 이름과 순서. 목록에 없는 키는 키 그대로, 받은 순서대로 뒤에 붙인다. */
export const RAW_FILES: readonly { key: string; name: string }[] = [
  { key: "strategy.yaml", name: "전략" },
  { key: "workflow.yaml", name: "일하는 순서" },
  { key: "tools.yaml", name: "도구" },
  { key: "prompts/system.md", name: "기본 지침" },
];
