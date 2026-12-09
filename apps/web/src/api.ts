/** 백엔드 API (Vite 프록시 /api → 127.0.0.1:8000). 실제 서버 값만 쓴다. */

export type Experience = "beginner" | "intermediate" | "expert";
export type Risk = "conservative" | "balanced" | "aggressive";
export type Market = "kr" | "us";

export interface Profile {
  experience: Experience;
  risk: Risk;
  market: Market;
}

export type KeyValueKey = "max_positions" | "position_size_pct" | "stop_loss_pct";

export interface Basis {
  base: number;
  adj: number;
  by: "experience" | "market" | null;
}

export interface Agent {
  version: number;
  created_at: string; // ISO8601 UTC
  profile: Profile;
  key_values: Record<KeyValueKey, number>;
  basis: Record<KeyValueKey, Basis>;
  /** 진단이 만든 버전 (source가 진단인 가장 최근). 진단 결과 화면은 이 값을 쓴다 */
  diagnosis?: Diagnosis;
}

export interface Diagnosis {
  version: number;
  created_at: string; // ISO8601 UTC
  key_values: Record<KeyValueKey, number>;
}

/** 에이전트가 고칠 수 없는 설정. guardrails/defaults.yaml 읽기 전용 (D21) */
export interface Locked {
  mode: "paper" | "live";
  /** 아직 없으면 null. 숫자 형식은 손실 한도를 만드는 스텝에서 정한다 */
  loss_limit: number | string | null;
}

/** 현재 버전 + 하네스 파일 원문 {경로: DB 저장 텍스트} + 잠긴 설정 (D19·D21) */
export interface Harness extends Agent {
  files: Record<string, string>;
  locked: Locked;
}

/** 매매 한 건. runs.trades 저장값 그대로 (D28). 순번 = 배열 인덱스 (D39).
 *  엔진 v2(L1d, D142) 키는 선택 필드: v1 실행엔 없다. 화면이 v1·v2를 가르는 기준은 Run.engine_version */
export interface Trade {
  date: string; // "YYYY-MM-DD". v2: 체결일 (end = 마지막 날, skip = 체결 시도일)
  code: string;
  /** buy: 산 것 / stop: 손절 / end: 기간 끝 평가(매도 아님) / skip(v2): 못 산 것. 그 밖의 값이 올 수도 있다 */
  action: string;
  /** v1: 그날 종가. v2: 체결가 = 시가 (end는 마지막 종가, skip은 시가 또는 null). 시장 통화 (미국은 달러) */
  price: number | null;
  /** v1: 원화 기준 소수 수량(화면에 쓰지 않는다). v2: 정수 주 (판단 기록 펼침 "주 수", L1e2) */
  shares: number;
  /** buy: 낸 돈 / stop: 받은 돈 / end: 마지막 날 값 (원). v2는 비용 반영(buy 더함, stop·end 뺌), skip 0 */
  amount_krw: number;
  /** v2: 비용 전 금액 (원) */
  gross_krw?: number;
  /** v2: 비용 항목 (원 정수). 국내 commission·tax, 미국 commission·sec_fee·taf·fx, + total */
  costs_krw?: Record<string, number>;
  /** v2: 쓴 원/달러 환율. 국내 null */
  fx_rate?: number | null;
  /** v2: end만 true (가상 매도) */
  virtual?: boolean;
  /** v2: 판단한 날 (buy·skip = 기간 첫날, stop = 손절 판단일, end = null) */
  signal_date?: string | null;
  /** buy: entry·position_size_pct(+v2 budget_krw) / stop: entry_price·stop_loss_pct·threshold(+v2 signal_close)
   *  / end: 비어 있음 또는 v2 pending / skip: buy 키 + why */
  reason: {
    entry?: string;
    position_size_pct?: number;
    budget_krw?: number;
    why?: "budget" | "no_open";
    entry_price?: number;
    stop_loss_pct?: number;
    threshold?: number;
    signal_close?: number;
    pending?: { action: string; signal_date: string; signal_close: number };
  };
}

/** 모의매매 한 번 돌린 결과 (D28·D32). 그 실행이 쓴 값이라 지금 에이전트 값과 다를 수 있다 */
export interface Run {
  id: number;
  created_at: string; // ISO8601 UTC
  harness_version: number;
  /** 계산한 엔진 버전 (D144). 1 = 그날 종가 체결·비용 없음, 2 = 다음 거래일 시가 체결·비용 반영. 문구를 고르는 기준 */
  engine_version: number;
  market: Market;
  period: { start: string; end: string }; // "YYYY-MM-DD"
  /** 실제 마지막 거래일 = 기간 끝 평가일. 휴장 때문에 period.end보다 이를 수 있다 */
  evaluated_on: string;
  /** 실제 첫 거래일 (일별 자산 첫 날짜). period.start는 구간 시작이라 휴장일일 수 있다 (L1e4b) */
  first_day: string;
  /** 종목을 고른 기준일 (실행 당시 저장값). v2는 첫 거래일과 같다 */
  universe_as_of: string | null;
  capital_krw: number;
  strategy: {
    max_positions: number;
    position_size_pct: number;
    stop_loss_pct: number;
    entry: string;
    pick: string;
  };
  /** 시가총액 순 */
  symbols: { code: string; name: string; stopped_on: string | null }[];
  /** final·pnl = 비용 뺀 값. v2(L1e1)만 gross_final_krw(비용 전)·costs_krw(항목별 원 정수 + total, end 가상 비용 포함).
   *  화면은 비용을 다시 계산하지 않는다 */
  summary: {
    final_krw: number;
    pnl_krw: number;
    pnl_pct: number;
    gross_final_krw?: number;
    costs_krw?: Record<string, number>;
  };
  /** v2 미국만: 그 실행이 쓴 시작·끝 환율 [날짜, 원/달러]. source·series는 문장 고르기용(화면에 안 보임). 국내·v1 = null */
  fx?: { source: string; series: string; first: [string, number]; last: [string, number] } | null;
  /** 계산에 넣지 않은 것 (guardrails costs.yaml excluded 키). L1e1 전 실행·v1 = null */
  costs_excluded?: string[] | null;
  price_source: "fdr" | "fake";
  /** 이 실행의 계산 조건이 지금과 같은가 (서버가 conditions_key로 판단, L1e3). v1·키 없음 = false. 프론트는 키를 비교하지 않는다 */
  same_conditions: boolean;
  /** 날짜순 (D39) */
  trades: Trade[];
  /** 같은 시작에서 함께 계산한 해마다 결과, 해 순 (L1e4, D154). 묶음 없는 실행(v1, L1e3까지) = null.
   *  해 바꾸기 = 그 run_id로 getRun. 합계·평균 키는 없고 화면도 만들지 않는다 */
  years: YearRow[] | null;
}

/** 해 하나의 결과 (비용 뺀 값). window = 해 이름("2021") */
export interface YearRow {
  run_id: number;
  window: string;
  final_krw: number;
  pnl_krw: number;
  pnl_pct: number;
  costs_total_krw: number;
}

/** 지금 평가 조건 (guardrails/backtest.yaml). 결과가 없을 때도 h2에 쓴다 */
export interface Conditions {
  period: { start: string; end: string };
  capital_krw: number;
}

/** 시세를 받지 못함: 503 prices_unavailable 또는 실행 요청 timeout */
export class PricesUnavailableError extends Error {}

/** 저장해 둔 시세가 기록과 다름: 503 prices_mismatch (L1e3). 다시 시도로 안 풀려 PricesUnavailableError와 따로 둔다 */
export class PricesMismatchError extends Error {}

const TIMEOUT_MS = 8000;
const RUN_TIMEOUT_MS = 60_000; // 첫 실행은 시세를 받느라 수 초 (D32)

async function request(path: string, init: RequestInit = {}, timeoutMs = TIMEOUT_MS): Promise<Response> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(path, { ...init, signal: controller.signal });
  } finally {
    clearTimeout(timer);
  }
}

/** 현재 버전. 미진단이면 null. fetch 예외·5xx·timeout은 throw. */
export async function getAgent(): Promise<Agent | null> {
  const res = await request("/api/agent");
  if (!res.ok) throw new Error(`GET /api/agent ${res.status}`);
  const data = (await res.json()) as { agent: Agent | null };
  return data.agent;
}

/** 사용자 설정 (D55). 하네스 files 밖, 사용자만 바꾼다 */
export interface Settings {
  auto_apply: boolean;
}

/** 현재 버전 + 파일 원문(미진단이면 harness null) + 사용자 설정. 오류 규칙은 getAgent와 같다. */
export async function getHarness(): Promise<{ harness: Harness | null; settings: Settings }> {
  const res = await request("/api/agent/harness");
  if (!res.ok) throw new Error(`GET /api/agent/harness ${res.status}`);
  return (await res.json()) as { harness: Harness | null; settings: Settings };
}

/** 자동 적용 스위치 (D55·D63). 200 → 바뀐 뒤 설정. 그 밖(409·422·5xx·timeout)은 throw. */
export async function putAutoApply(enabled: boolean): Promise<Settings> {
  const res = await request("/api/settings/auto-apply", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ enabled }),
  });
  if (!res.ok) throw new Error(`PUT /api/settings/auto-apply ${res.status}`);
  return ((await res.json()) as { settings: Settings }).settings;
}

/** v1 생성. 201 → 응답 agent, 409(이미 있음) → GET으로 현재 agent. 그 밖은 throw. */
export async function postOnboarding(profile: Profile): Promise<Agent> {
  const res = await request("/api/onboarding", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(profile),
  });
  if (res.status === 201) return ((await res.json()) as { agent: Agent }).agent;
  if (res.status === 409) {
    const agent = await getAgent();
    if (agent) return agent;
  }
  throw new Error(`POST /api/onboarding ${res.status}`);
}

/** 최근 실행 + 지금 평가 조건. 실행이 없으면 run null. 오류 규칙은 getAgent와 같다. */
export async function getLatestRun(): Promise<{ run: Run | null; conditions: Conditions }> {
  const res = await request("/api/runs/latest");
  if (!res.ok) throw new Error(`GET /api/runs/latest ${res.status}`);
  return (await res.json()) as { run: Run | null; conditions: Conditions };
}

/** 그 실행 하나. 없거나 내 것 아니면 null (D39). 오류 규칙은 getAgent와 같다. */
export async function getRun(id: number): Promise<Run | null> {
  const res = await request(`/api/runs/${id}`);
  if (!res.ok) throw new Error(`GET /api/runs/${id} ${res.status}`);
  return ((await res.json()) as { run: Run | null }).run;
}

/** 한 번 돌리기 (동기). 201 → run. 503 prices_unavailable·timeout → PricesUnavailableError,
 * 503 prices_mismatch → PricesMismatchError. 그 밖은 throw. */
export async function postRun(): Promise<Run> {
  let res: Response;
  try {
    res = await request("/api/runs", { method: "POST" }, RUN_TIMEOUT_MS);
  } catch (e) {
    if (e instanceof DOMException && e.name === "AbortError") throw new PricesUnavailableError("timeout");
    throw e;
  }
  if (res.status === 201) return ((await res.json()) as { run: Run }).run;
  if (res.status === 503) {
    // 프록시가 백엔드 꺼짐을 5xx로 돌려줄 수 있어 detail로 구분한다
    const detail = await res
      .json()
      .then((d: { detail?: unknown }) => d.detail)
      .catch(() => undefined);
    if (detail === "prices_unavailable") throw new PricesUnavailableError(detail);
    if (detail === "prices_mismatch") throw new PricesMismatchError(detail);
  }
  throw new Error(`POST /api/runs ${res.status}`);
}

/** 변경 제안 (S5a.arch.md 6절). 본문은 만든 때 글자 그대로 (D50) */
/** 실행 결과 숫자 (최종 금액, 손익 원, 손익 %) */
export type Summary = Run["summary"];

export type ProposalStatus = "pending" | "rejected" | "approved" | "auto_applied" | "held" | "expired";

export interface Proposal {
  id: number;
  created_at: string; // ISO8601 UTC
  /** 이 제안이 본 버전 번호. 화면에 쓰지 않는다 */
  base_version: number;
  status: ProposalStatus;
  decided: { by: "user" | "auto"; at: string; applied_version: number | null } | null;
  change: { key: KeyValueKey; from: number; to: number };
  position_krw: number;
  problem: string;
  expected: string;
  risk: string;
  steps: { kind: "checked" | "found" | "so"; text: string }[];
  /** 근거 매매 건 주소 → /decisions?run={run_id}&t={t} (D39) */
  evidence: { run_id: number; t: number; date: string }[];
  /** 검증 전이면 null. current = 근거 실행, proposed = 바꾼 규칙으로 다시 계산한 결과 (D53) */
  validation: { run_id: number; current: Summary; proposed: Summary } | null;
  /** 근거 실행의 계산 조건이 지금과 같은가 (서버가 Run.same_conditions와 같은 기준으로 판단). v1 근거 = false.
   * 거짓이면 승인·검증 불가(409 conditions_changed), 거절만 된다 */
  same_conditions: boolean;
}

/** 기다리는(열린) 제안인가: 링크 판단 (D56) */
export function isOpen(p: Proposal | null): boolean {
  return p !== null && (p.status === "pending" || p.status === "held");
}

/** 자동으로 바뀐 제안인가 (D64). 내 에이전트는 지금 버전, 모의매매는 보고 있는 실행 id와 맞을 때만 링크 */
export function autoAppliedTo(p: Proposal | null, target: { version: number } | { runId: number }): boolean {
  if (p === null || p.status !== "auto_applied") return false;
  if ("version" in target) return p.decided?.applied_version === target.version;
  return p.evidence[0]?.run_id === target.runId;
}

/** 제안 상태가 이미 바뀜 (409 not_open·already_validated·not_validated·stale): 다시 불러와 그 상태를 보인다 */
export class NotOpenError extends Error {}

/** 계산 조건이 바뀌어 비교할 수 없음 (409 conditions_changed·strategy_invalid) */
export class ConditionsChangedError extends Error {}

async function detailOf(res: Response): Promise<unknown> {
  return res
    .json()
    .then((d: { detail?: unknown }) => d.detail)
    .catch(() => undefined);
}

/** 가장 최근 제안 1건(상태 무관), 없으면 null. 오류 규칙은 getAgent와 같다. */
export async function getLatestProposal(): Promise<Proposal | null> {
  const res = await request("/api/proposals/latest");
  if (!res.ok) throw new Error(`GET /api/proposals/latest ${res.status}`);
  return ((await res.json()) as { proposal: Proposal | null }).proposal;
}

/** 거절. 200 → proposal. 409 → NotOpenError(다시 불러와 상태 표시). 그 밖은 throw. */
export async function rejectProposal(id: number): Promise<Proposal> {
  const res = await request(`/api/proposals/${id}/reject`, { method: "POST" });
  if (res.ok) return ((await res.json()) as { proposal: Proposal }).proposal;
  if (res.status === 409) throw new NotOpenError("not_open");
  throw new Error(`POST /api/proposals/${id}/reject ${res.status}`);
}

/** 검증 (동기, 시세를 받는다). 201 → proposal. 503 prices_unavailable·timeout → PricesUnavailableError,
 * 503 prices_mismatch → PricesMismatchError, 409 조건 바뀜 → ConditionsChangedError, 그 밖의 409 → NotOpenError. 그 밖은 throw. */
export async function validateProposal(id: number): Promise<Proposal> {
  let res: Response;
  try {
    res = await request(`/api/proposals/${id}/validate`, { method: "POST" }, RUN_TIMEOUT_MS);
  } catch (e) {
    if (e instanceof DOMException && e.name === "AbortError") throw new PricesUnavailableError("timeout");
    throw e;
  }
  if (res.status === 201) return ((await res.json()) as { proposal: Proposal }).proposal;
  if (res.status === 503 || res.status === 409) {
    const detail = await detailOf(res); // 프록시의 5xx와 구분
    if (detail === "prices_unavailable") throw new PricesUnavailableError(detail);
    if (detail === "prices_mismatch") throw new PricesMismatchError(detail);
    if (detail === "conditions_changed" || detail === "strategy_invalid") throw new ConditionsChangedError(detail);
    if (res.status === 409) throw new NotOpenError(String(detail));
  }
  throw new Error(`POST /api/proposals/${id}/validate ${res.status}`);
}

/** 승인. 200 → {proposal, agent}. 409 conditions_changed → ConditionsChangedError,
 * 그 밖의 409 → NotOpenError(다시 불러와 상태 표시). 그 밖은 throw. */
export async function approveProposal(id: number): Promise<{ proposal: Proposal; agent: Agent }> {
  const res = await request(`/api/proposals/${id}/approve`, { method: "POST" });
  if (res.ok) return (await res.json()) as { proposal: Proposal; agent: Agent };
  if (res.status === 409) {
    const detail = await detailOf(res);
    if (detail === "conditions_changed") throw new ConditionsChangedError(detail);
    throw new NotOpenError(String(detail));
  }
  throw new Error(`POST /api/proposals/${id}/approve ${res.status}`);
}

/** 변경 이력 한 줄 = 버전 1개 (S5a.arch 6절 + S6a.spec 보완). 버전 번호는 주소 ?v= 에만 쓴다 */
export interface HistoryItem {
  version: number;
  created_at: string; // ISO8601 UTC
  source: "onboarding" | "proposal" | "rollback";
  /** 진단이면 null */
  by: "user" | "auto" | null;
  /** 부모와 비교한 바뀐 값. 진단이면 [] */
  changes: { key: KeyValueKey; from: number; to: number }[];
  /** 그 버전의 세 값 (그래서 표 금액, 처음 규칙 표) */
  key_values: Record<KeyValueKey, number>;
  rollback_to: number | null;
  proposal: Pick<Proposal, "id" | "problem" | "steps" | "evidence" | "validation"> | null;
  /** 그 버전으로 돌린 가장 최근 모의매매(검증 제외). 없으면 null */
  after: (Summary & { run_id: number; period_start: string }) | null;
}

/** 변경 이력, 최신순. 에이전트 없으면 []. 오류 규칙은 getAgent와 같다. */
export async function getHistory(): Promise<HistoryItem[]> {
  const res = await request("/api/agent/history");
  if (!res.ok) throw new Error(`GET /api/agent/history ${res.status}`);
  return ((await res.json()) as { versions: HistoryItem[] }).versions;
}

/** 되돌릴 규칙이 지금 규칙과 같음 (409 no_change) */
export class NoChangeError extends Error {}

/** 되돌리기 (S6b): 그 버전 규칙을 그대로 새 버전으로. 201 → 지금 에이전트.
 * 409 no_change → NoChangeError. 그 밖의 409(no_agent·invalid_target)·5xx·네트워크는 throw. */
export async function postRollback(toVersion: number): Promise<Agent> {
  const res = await request("/api/agent/rollback", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ to_version: toVersion }),
  });
  if (res.status === 201) return ((await res.json()) as { agent: Agent }).agent;
  if (res.status === 409) {
    const detail = await detailOf(res);
    if (detail === "no_change") throw new NoChangeError(detail);
  }
  throw new Error(`POST /api/agent/rollback ${res.status}`);
}

/* ---- 종목 (S7a·S7b, D69·D70) ---- */

export type Exchange = "KOSPI" | "KOSDAQ" | "NASDAQ" | "NYSE" | "AMEX";

/** 목록의 한 종목 (검색 결과 한 줄, 시세 실패 때 머리) */
export interface StockBasics {
  market: Market;
  exchange: Exchange;
  code: string;
  /** 한글 이름 (미국도 토스 목록이면 한글) */
  name: string;
  /** 미국 검색 결과만: 영문 이름 */
  name_en?: string | null;
}

/** 날짜("YYYY-MM-DD", 시장 현지)와 그날 종가(시장 통화) */
export interface ClosePoint {
  date: string;
  close: number;
}

export type ChartRange = "1d" | "1m" | "3m" | "6m" | "1y" | "3y" | "5y";
/** 봉 단위: 일·주·월. 1일(분봉)은 응답 interval이 "min" */
export type ChartInterval = "d" | "w" | "m";

/** 봉 한 개: 날짜(묶음의 첫 거래일), 시가, 고가, 저가, 종가, 거래량(없으면 null) */
export type Candle = [string, number, number, number, number, number | null];

/** 날짜와 그날 고가(최고) 또는 저가(최저) */
export interface PricePoint {
  date: string;
  price: number;
}

export interface StockChart {
  range: ChartRange;
  /** "min" = 1일 분봉(S11d): 봉 날짜 자리가 한국 시각 ISO(봉 끝 시각) */
  interval: ChartInterval | "min";
  /** 1일만: ok / not_connected / unsupported / unavailable. ok가 아니면 bars [] (D112) */
  state?: PanelState;
  /** 1일만: 그 분봉의 거래일, 오늘이면 true, 받기 실패로 직전 값이면 stale */
  day?: string;
  today?: boolean;
  stale?: boolean;
  /** 고른 봉 단위의 캐시 전부, 날짜 오름차순 (D82). 지표 계산용 앞 봉 포함 */
  bars: Candle[];
  /** 기간 첫 봉 순번. 화면엔 bars[from:]만 보인다 */
  from: number;
  /** 기간 안 일봉 기준 (봉 단위와 무관) */
  first: ClosePoint;
  last: ClosePoint;
  high: PricePoint;
  low: PricePoint;
  change: number;
  change_pct: number;
  /** 일·주·월: 끝 묶음에 들어간 마지막 일봉 (S12c, D122의 chart.today — 분봉의 today(불리언)와 겹쳐 이름만 다름). mergeLive가 지금 값으로 끝 묶음을 고칠 때 뺄 몫 */
  today_bar?: Candle | null;
}

/** 하루 시세 (마지막 날, 일별 시세 한 줄) */
export interface DayQuote {
  date: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number | null;
}

export interface DayRow extends DayQuote {
  /** 전날 대비. 앞 봉이 없으면 null */
  change: number | null;
  change_pct: number | null;
}

/** 내 에이전트와의 관계 (D75). 서버는 사실만, 문구는 화면에서 */
export interface StockRelation {
  candidate: boolean;
  universe_as_of: string;
  /** 최근 모의매매에서 이 종목 매매가 없으면 null. t = 그 실행 trades 순번 (D39) */
  run: {
    id: number;
    period: { start: string; end: string };
    trades: { t: number; date: string; action: string }[];
  } | null;
}

export interface Stock extends StockBasics {
  currency: "KRW" | "USD";
  /** 가격 소수 자릿수: 국내 0, 미국 2 (D80) */
  decimals: number;
  last: DayQuote;
  /** 직전 봉. 봉이 하나뿐이면 null (change·change_pct도 null) */
  prev: ClosePoint | null;
  change: number | null;
  change_pct: number | null;
  /** 52주 최고·최저 (일봉 고가·저가) */
  w52: { high: PricePoint; low: PricePoint };
  /** 국내만. 못 받았거나 미국이면 null */
  shares: number | null;
  market_cap: number | null;
  /** 거래대금 (D102): 종목 메인 표 캐시에 행이 있고 날짜가 마지막 봉과 같을 때만. 없으면 null(칸 숨김) */
  amount: { value: number; date: string } | null;
  chart: StockChart;
  /** 최근 20거래일, 최신 먼저 */
  days: DayRow[];
  relation: StockRelation | null;
  /** 화면 기본값을 정할 사용자 경험(에이전트 없으면 beginner) */
  experience: Experience;
}

/** 종목 목록 파일을 아직 받지 못함 (503 listing_unavailable) */
export class ListingUnavailableError extends Error {}

/** 종목은 목록에 있는데 시세를 받지 못함 (503 prices_unavailable). 이름을 띄울 기본값을 싣는다 */
export class StockPricesError extends PricesUnavailableError {
  stock: StockBasics | null;
  constructor(stock: StockBasics | null) {
    super("prices_unavailable");
    this.stock = stock;
  }
}

const SEARCH_TIMEOUT_MS = 10_000;
const STOCK_TIMEOUT_MS = 15_000;

/** 종목 찾기. 최대 20, 서버 순서 그대로 (D69). 503 listing_unavailable → ListingUnavailableError.
 * 그 밖(5xx·네트워크·timeout)은 throw. */
export async function searchStocks(q: string): Promise<StockBasics[]> {
  const res = await request(`/api/stocks/search?q=${encodeURIComponent(q)}`, {}, SEARCH_TIMEOUT_MS);
  if (res.ok) return ((await res.json()) as { results: StockBasics[] }).results;
  if (res.status === 503 && (await detailOf(res)) === "listing_unavailable") throw new ListingUnavailableError();
  throw new Error(`GET /api/stocks/search ${res.status}`);
}

/** 종목 화면 하나 (D70). 없는 종목 → null. 503 listing_unavailable → ListingUnavailableError,
 * 503 prices_unavailable → StockPricesError(기본값 포함). 그 밖은 throw. */
export async function getStock(
  market: Market,
  code: string,
  range: ChartRange,
  interval: ChartInterval,
): Promise<Stock | null> {
  const path = `/api/stocks/${market}/${encodeURIComponent(code)}?range=${range}&interval=${interval}`;
  const res = await request(path, {}, STOCK_TIMEOUT_MS);
  if (res.ok) return ((await res.json()) as { stock: Stock | null }).stock;
  if (res.status === 503) {
    // 프록시가 백엔드 꺼짐을 5xx로 돌려줄 수 있어 detail로 구분한다
    const body = (await res.json().catch(() => ({}))) as { detail?: unknown; stock?: StockBasics };
    if (body.detail === "listing_unavailable") throw new ListingUnavailableError();
    if (body.detail === "prices_unavailable") throw new StockPricesError(body.stock ?? null);
  }
  throw new Error(`GET /api/stocks/${market}/${code} ${res.status}`);
}

/** 홈 (S8, D41): 읽기 API 하나. 모양은 각 API 응답 그대로. 에이전트 없으면 agent null, 나머지 null.
 * equity·proposal·last_change는 부가 정보라 서버에서 실패하면 그 키만 null */
export interface Home {
  agent: Agent | null;
  settings: Settings;
  run: Run | null;
  conditions: Conditions | null;
  /** run의 날마다 자산 [[날짜, 원], ...] 저장값 그대로 */
  equity: [string, number][] | null;
  proposal: Proposal | null;
  /** 지금 버전의 이력 한 줄 (진단뿐이면 null) */
  last_change: Pick<HistoryItem, "version" | "created_at" | "source" | "by" | "changes" | "rollback_to"> | null;
}

/** 홈. 오류 규칙은 getAgent와 같다. */
export async function getHome(): Promise<Home> {
  const res = await request("/api/home");
  if (!res.ok) throw new Error(`GET /api/home ${res.status}`);
  return (await res.json()) as Home;
}

/* ---- 시장 (S9b, D86·D87) ---- */

export type IndexUnit = "point" | "KRW";

/** 지수·환율 기본값 (시세 실패 때도 이름을 띄울 수 있게) */
export interface IndexBasics {
  code: string;
  name: string;
  kind: "index" | "fx";
  unit: IndexUnit;
}

/** /stocks 칸 하나. 받지 못하면 error만 */
export interface MarketItem extends IndexBasics {
  decimals: number;
  last?: ClosePoint;
  prev?: ClosePoint | null;
  change?: number | null;
  change_pct?: number | null;
  /** 마지막 봉 − 1개월 이상 종가 */
  spark?: [string, number][];
  error?: "prices_unavailable";
  /** S11e: 지금 값 패널. 미국 지수는 unsupported(지난 종가) */
  live?: Panel<Live>;
}

/** 지수 화면: 종목 화면 숫자 부분과 같은 모양(시가총액·관계 없음) */
export interface IndexView extends IndexBasics {
  currency: "KRW" | null;
  decimals: number;
  last: DayQuote;
  prev: ClosePoint | null;
  change: number | null;
  change_pct: number | null;
  w52: { high: PricePoint; low: PricePoint };
  chart: StockChart;
  days: DayRow[];
  experience: Experience;
}

export class IndexPricesError extends PricesUnavailableError {
  index: IndexBasics | null;
  constructor(index: IndexBasics | null) {
    super("prices_unavailable");
    this.index = index;
  }
}

const MARKET_TIMEOUT_MS = 15_000;

/** 시장 칸 6개. 늘 200(칸마다 error). 그 밖은 throw */
export async function getMarket(): Promise<MarketItem[]> {
  const res = await request("/api/market", {}, MARKET_TIMEOUT_MS);
  if (res.ok) return ((await res.json()) as { items: MarketItem[] }).items;
  throw new Error(`GET /api/market ${res.status}`);
}

/** 지수 화면 하나. 표에 없는 코드 → null. 503 prices_unavailable → IndexPricesError(기본값 포함) */
export async function getMarketIndex(code: string, range: ChartRange, interval: ChartInterval): Promise<IndexView | null> {
  const res = await request(`/api/market/${encodeURIComponent(code)}?range=${range}&interval=${interval}`, {}, STOCK_TIMEOUT_MS);
  if (res.ok) return ((await res.json()) as { index: IndexView | null }).index;
  if (res.status === 503) {
    const body = (await res.json().catch(() => ({}))) as { detail?: unknown; index?: IndexBasics };
    if (body.detail === "prices_unavailable") throw new IndexPricesError(body.index ?? null);
  }
  throw new Error(`GET /api/market/${code} ${res.status}`);
}

/* ---- 종목 메인 표 (S10b, D93~D101) ---- */

export type BoardSort = "amount" | "volume" | "gainers" | "losers" | "cap";

export interface BoardRow {
  rank: number;
  code: string;
  /** 한글 이름 */
  name: string;
  exchange: Exchange;
  price: number;
  /** 전날 종가 대비 %, 소수 2자리 */
  change_pct: number | null;
  volume: number | null;
  amount: number | null;
  /** 상장주식수 × 현재가. 없으면 null */
  market_cap: number | null;
}

export interface Board {
  /** ok / not_connected(증권사 키 없음) / unavailable(받지 못함) */
  state: "ok" | "not_connected" | "unavailable";
  market: Market;
  sort: BoardSort;
  /** 기준 시각 ISO(시간대 포함). 없으면 null */
  as_of: string | null;
  /** 받기 실패로 직전 값을 보여 주는 중 */
  stale: boolean;
  /** 국내: 전날 정규장 종가를 아직 못 받은 행이 있음(그 행 등락률 null, D134) → 장 밖이어도 곧 다시 부름 */
  pending?: boolean;
  currency: "KRW" | "USD";
  /** 거래대금·시가총액 통화. 미국도 토스 순위 응답이 원화 환산이면 KRW (S11f) */
  amount_currency: "KRW" | "USD" | null;
  decimals: number;
  /** 그 시장 장 상태. 모르면 null */
  session: Session | null;
  rows: BoardRow[];
  experience: Experience;
}

const BOARD_TIMEOUT_MS = 15_000;
const PREVIEW_TIMEOUT_MS = 5_000; // 넘으면 차트 자리만 빔 (D101)

/** 표 하나. 늘 200(state로 구분). 그 밖(서버 꺼짐·5xx·timeout)은 throw */
export async function getBoard(market: Market, sort: BoardSort): Promise<Board> {
  const res = await request(`/api/board?market=${market}&sort=${sort}`, {}, BOARD_TIMEOUT_MS);
  if (res.ok) return (await res.json()) as Board;
  throw new Error(`GET /api/board ${res.status}`);
}

/** 미리보기 (D101·D123): 상세 머리와 같은 함수·캐시 값. 표에 없는 코드·시세 실패 → null. 5초 넘으면 throw */
export interface BoardPreview {
  code: string;
  name: string;
  decimals: number;
  currency: "KRW" | "USD";
  /** 3개월 일봉 [날짜, 시, 고, 저, 종] (오늘 봉 포함) */
  bars: [string, number, number, number, number][];
  /** 52주 최고·최저 (일봉 고가·저가, D81) */
  w52: { high: PricePoint; low: PricePoint };
  /** 발행주식수(상세 종목 정보와 같은 그날 캐시, 국내는 없으면 목록 값). × 지금 가격 = 시가총액 */
  shares: number | null;
  /** 거래대금 (D102) */
  amount: { value: number; date: string } | null;
  /** 지금 가격 패널(상세 /live와 같은 캐시) */
  live: Panel<Live>;
}

export async function getBoardPreview(market: Market, code: string): Promise<BoardPreview | null> {
  const res = await request(`/api/board/preview?market=${market}&code=${encodeURIComponent(code)}`, {}, PREVIEW_TIMEOUT_MS);
  if (res.ok) return ((await res.json()) as { preview: BoardPreview | null }).preview;
  throw new Error(`GET /api/board/preview ${res.status}`);
}

/* ---- 토스 연결 (S11, D112): 칸마다 패널 ---- */

export type PanelState = "ok" | "not_connected" | "unsupported" | "unavailable";

/** 한 칸의 값과 출처. ok가 아니면 data null(unavailable이어도 직전 값이 있으면 stale + data) */
export interface Panel<T> {
  state: PanelState;
  source: string | null;
  /** 값의 기준 시각 ISO. 공급자가 안 주면 null */
  as_of: string | null;
  stale: boolean;
  data: T | null;
}

export type Phase = "before" | "pre" | "regular" | "after" | "day" | "closed" | "holiday";

/** 장 상태: 오늘 거래일, 지금 단계, 다음 단계로 바뀌는 시각(ISO, 없으면 null) */
export interface Session {
  market: Market;
  day: string;
  phase: Phase;
  next_change: string | null;
}

/** 지금 값 (S11a·S11e). bar = 오늘 봉(종가 = 지금 값), 체결 없으면 null */
export interface Live {
  price: number;
  /** 체결·값 시각 ISO. 토스 지수는 null */
  at: string | null;
  /** 전 거래일 종가 */
  prev: ClosePoint | null;
  change: number | null;
  change_pct: number | null;
  bar: DayQuote | null;
  in_progress: boolean;
  /** 환율은 null */
  session: Session | null;
  decimals: number;
  /** /live?tail= 일 때만 (S12c, D122): 그 시각 이후 1일 분봉(tail 봉 포함). 다른 날이면 그날 전부. 분봉 없음 → null */
  minutes?: { day: string; today: boolean; bars: Candle[] } | null;
}

export type StockKind = "stock" | "etf" | "etn" | "reit" | "dr" | "fund" | "other";

/** 거래소 지정 사항: code는 받은 그대로(모르는 코드 허용). 기간 끝이 없으면 null */
export interface Notice {
  code: string;
  start: string | null;
  end: string | null;
}

/** 종목 정보 (S11b). 없는 값은 null */
export interface StockInfo {
  name_en: string | null;
  kind: StockKind;
  leverage: number | null;
  suspended: boolean | null;
  listed_on: string | null;
  shares: number | null;
  /** 국내만 */
  limits: { upper: number; lower: number } | null;
  /** 받지 못했으면 null(칸 없음) */
  notices: Notice[] | null;
}

/** 투자자별 매매 한 줄 (S11g). 순매수 주, 잠정 기록의 빈 값은 null */
export interface InvestorRow {
  date: string;
  individual: number | null;
  foreign: number | null;
  institution: number | null;
  provisional: boolean;
  /** 외국인 보유율 %, 소수 2자리 */
  foreign_rate: number | null;
}

const LIVE_TIMEOUT_MS = 10_000;

async function getPanel<T>(path: string, key: string): Promise<Panel<T> | null> {
  const res = await request(path, {}, LIVE_TIMEOUT_MS);
  if (res.ok) return ((await res.json()) as Record<string, Panel<T> | null>)[key] ?? null;
  throw new Error(`GET ${path} ${res.status}`);
}

/** 종목 지금 값. 목록에 없는 종목 → null. 그 밖(서버 꺼짐·5xx)은 throw.
 * tail = 1일 차트 마지막 분봉 시각(ISO) → 같은 응답에 분봉 꼬리 (S12c) */
export function getStockLive(market: Market, code: string, tail?: string | null): Promise<Panel<Live> | null> {
  const q = tail ? `?tail=${encodeURIComponent(tail)}` : "";
  return getPanel(`/api/stocks/${market}/${encodeURIComponent(code)}/live${q}`, "live");
}

export function getStockInfo(market: Market, code: string): Promise<Panel<StockInfo> | null> {
  return getPanel(`/api/stocks/${market}/${encodeURIComponent(code)}/info`, "info");
}

export function getStockInvestors(market: Market, code: string): Promise<Panel<{ rows: InvestorRow[] }> | null> {
  return getPanel(`/api/stocks/${market}/${encodeURIComponent(code)}/investors`, "investors");
}

/** 시장 칸 지금 값 {코드: 패널}. 표에 없는 코드는 빠짐 */
export async function getMarketLive(codes: string[]): Promise<Record<string, Panel<Live>>> {
  const res = await request(`/api/market/live?codes=${codes.map(encodeURIComponent).join(",")}`, {}, LIVE_TIMEOUT_MS);
  if (res.ok) return ((await res.json()) as { items: Record<string, Panel<Live>> }).items;
  throw new Error(`GET /api/market/live ${res.status}`);
}

/* ---- S12 상세 오른쪽 패널 (D124~D126) ---- */

/** 호가 한 단계. 수량은 미국이면 소수일 수 있음 */
export interface BookLevel {
  price: number;
  volume: number;
}

/** 호가·최근 체결 (S12e, D124). asks 낮은 가격순, bids 높은 가격순(응답 그대로). 체결만 실패하면 trades null */
export interface Book {
  at: string | null;
  asks: BookLevel[];
  bids: BookLevel[];
  trades: { at: string; price: number; volume: number }[] | null;
  session: Session | null;
  decimals: number;
}

export function getStockBook(market: Market, code: string): Promise<Panel<Book> | null> {
  return getPanel(`/api/stocks/${market}/${encodeURIComponent(code)}/book`, "book");
}

/** 일별 동향 한 줄 공통 (S12f, D125): 잠정 = 기록 날짜가 국내 오늘 */
export interface FlowRowBase {
  date: string;
  provisional: boolean;
}

export interface ProgramRow extends FlowRowBase {
  arb_buy: number | null;
  arb_sell: number | null;
  arb_net: number | null;
  non_buy: number | null;
  non_sell: number | null;
  non_net: number | null;
}

/** 비중은 %(응답 ×100 소수 2자리) */
export interface ShortRow extends FlowRowBase {
  volume: number | null;
  amount: number | null;
  volume_rate: number | null;
  amount_rate: number | null;
}

export interface CreditSide {
  new: number | null;
  repaid: number | null;
  balance: number | null;
  /** % 소수 2자리 */
  balance_rate: number | null;
  supply_rate: number | null;
}

/** 그날 한쪽만 있으면 다른 쪽 null */
export interface CreditRow extends FlowRowBase {
  margin: CreditSide | null;
  stock_loan: CreditSide | null;
}

export interface LendingRow extends FlowRowBase {
  executed: number | null;
  repaid: number | null;
  balance: number | null;
  balance_amount: number | null;
}

export interface Activity {
  program: Panel<{ rows: ProgramRow[] }>;
  short: Panel<{ rows: ShortRow[] }>;
  credit: Panel<{ rows: CreditRow[] }>;
  lending: Panel<{ rows: LendingRow[] }>;
}

export async function getStockActivity(market: Market, code: string): Promise<Activity | null> {
  const path = `/api/stocks/${market}/${encodeURIComponent(code)}/activity`;
  const res = await request(path, {}, LIVE_TIMEOUT_MS);
  if (res.ok) return ((await res.json()) as { activity: Activity | null }).activity;
  throw new Error(`GET ${path} ${res.status}`);
}

/** 섹터 목록 한 줄 (S12g, D126). 순번 없음. listed = 우리 목록에 있음(링크·가격은 그때만) */
export interface SectorRow {
  code: string;
  name: string;
  market_cap: number | null;
  /** 응답 통화(미국도 원화 환산으로 옴) */
  cap_currency: "KRW" | "USD" | null;
  me: boolean;
  listed: boolean;
  price: number | null;
}

export interface SectorGroup {
  /** 대 › 중 › 소 */
  path: { id: string; name: string }[];
  total: number;
  rows: SectorRow[];
}

/** 섹터 패널. 안 속하면 groups [] (탭 숨김) */
export interface Sectors {
  saved_on: string;
  groups: SectorGroup[];
  price_at: string | null;
  price_currency: "KRW" | "USD" | null;
  decimals: number;
}

export function getStockSectors(market: Market, code: string, prices = false): Promise<Panel<Sectors> | null> {
  return getPanel(`/api/stocks/${market}/${encodeURIComponent(code)}/sectors${prices ? "?prices=1" : ""}`, "sectors");
}
