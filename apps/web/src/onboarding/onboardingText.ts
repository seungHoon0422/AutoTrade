/** 성향 진단 문구와 enum→라벨 맵 (docs/steps/S1.md "문구 전체", S2.design.md 6절 고침). */
import type { Experience, KeyValueKey, Market, Profile, Risk } from "../api";

export const TEXT = {
  pageTitle: "성향 진단",
  loading: "불러오고 있어요",
  error: "서버에 연결하지 못했어요.",
  retry: "다시 시도",
  back: "이전",
  submit: "만들기",
  submitting: "만드는 중",
  resultHeading: "진단 결과",
  basisShow: "근거 보기",
  basisHide: "근거 접기",
  basisHeaders: { base: "기본", adj: "조정", result: "결과" },
  none: "—",
  agentLink: "내 에이전트 보기",
  /** 첫 실행 전에만 (S8 흐름 다듬기) */
  run: "돌려 보기",
  changedSince: "그 뒤에 바뀐 규칙은 내 에이전트에서 볼 수 있어요.",
} as const;

export const EXPERIENCE_LABEL: Record<Experience, string> = {
  beginner: "입문",
  intermediate: "중급",
  expert: "숙련",
};
export const RISK_LABEL: Record<Risk, string> = {
  conservative: "안정",
  balanced: "균형",
  aggressive: "공격",
};
export const MARKET_LABEL: Record<Market, string> = { kr: "국내", us: "미국" };

export const PROFILE_FIELDS: readonly {
  key: keyof Profile;
  label: string;
  values: Record<string, string>;
}[] = [
  { key: "experience", label: "경험", values: EXPERIENCE_LABEL },
  { key: "risk", label: "성향", values: RISK_LABEL },
  { key: "market", label: "시장", values: MARKET_LABEL },
];

export const QUESTIONS = [
  {
    field: "experience",
    heading: "직접 주식을 사고판 적 있나요?",
    choices: [
      { value: "beginner", label: "없거나 거의 없어요" },
      { value: "intermediate", label: "몇 번 해 봤어요" },
      { value: "expert", label: "꾸준히 해 왔어요" },
    ],
  },
  {
    field: "risk",
    heading: "손실은 어디까지 견딜 수 있나요?",
    choices: [
      { value: "conservative", label: "잃지 않는 게 먼저예요" },
      { value: "balanced", label: "어느 정도는 괜찮아요" },
      { value: "aggressive", label: "크게 잃어도 크게 벌고 싶어요" },
    ],
  },
  {
    field: "market",
    heading: "어느 시장에서 거래하나요?",
    choices: [
      { value: "kr", label: "국내" },
      { value: "us", label: "미국" },
    ],
  },
] as const satisfies readonly {
  field: keyof Profile;
  heading: string;
  choices: readonly { value: string; label: string }[];
}[];

export const KEY_VALUES: readonly { key: KeyValueKey; label: string; unit: string; sub: string }[] = [
  { key: "position_size_pct", label: "1회 매수 비중", unit: "%", sub: "계좌에서 한 종목에 넣는 몫이에요" },
  { key: "max_positions", label: "최대 보유 종목", unit: "개", sub: "동시에 이만큼까지 들고 있어요" },
  { key: "stop_loss_pct", label: "손절 기준", unit: "%", sub: "산 값보다 이만큼 내리면 팔아요" },
];

export const ADJ_UNIT = "%p";
