/** 지금 값(S11) 순수 계산: 장 상태, 한국 시각 글자, 다음 갱신까지, 지난 종가 화면 값에 지금 값 덧씌우기.
 * 화면 시각은 전부 한국 시각(사용자 결정). 미국 일봉 날짜는 미국 거래일 그대로. liveMath.test.mjs로 확인한다. */
import type { Board, BoardPreview, BoardRow, Candle, DayQuote, DayRow, Live, Market, Panel, Phase, Session, StockChart } from "../api";
import { roundHalfUp } from "./indicators.ts"; // .ts: node --test가 바로 읽게
import type { QuoteData } from "./useQuoteScreen";

/** 열려 있는 단계: 이때만 폴링 (스펙 S11 0절) */
export const OPEN_PHASES: readonly Phase[] = ["pre", "regular", "after", "day"];

export function isOpen(session: Session | null | undefined): boolean {
  return !!session && OPEN_PHASES.includes(session.phase);
}

/** 장 상태 라벨 (토스 장 운영 그대로). 국내는 통합 시간 기준이라 프리·정규·애프터를 "장 중" 하나로 */
export function phaseLabel(market: Market, phase: Phase): string {
  if (market === "kr") {
    if (phase === "before") return "장 전";
    if (phase === "holiday") return "휴장";
    if (phase === "closed") return "장 마감";
    return "장 중";
  }
  const us: Record<Phase, string> = {
    before: "장 마감",
    pre: "프리마켓",
    regular: "정규장",
    after: "애프터마켓",
    day: "데이마켓",
    closed: "장 마감",
    holiday: "휴장",
  };
  return us[phase];
}

const KST = new Intl.DateTimeFormat("en-US", {
  timeZone: "Asia/Seoul",
  year: "numeric",
  month: "numeric",
  day: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});

/** ISO → 한국 시각 조각. 이상한 값이면 null */
export function kst(iso: string | number): { day: string; m: number; d: number; hm: string } | null {
  const t = new Date(iso);
  if (Number.isNaN(t.getTime())) return null;
  const parts = KST.formatToParts(t);
  const get = (type: string) => parts.find((p) => p.type === type)?.value ?? "";
  const y = get("year");
  const m = Number(get("month"));
  const d = Number(get("day"));
  const p2 = (n: number) => String(n).padStart(2, "0");
  return { day: `${y}-${p2(m)}-${p2(d)}`, m, d, hm: `${get("hour")}:${get("minute")}` };
}

/** 한국 날짜 "YYYY-MM-DD" (지금) */
export function kstToday(nowMs: number): string {
  return kst(nowMs)?.day ?? "";
}

/** 시각 글자: 오늘(한국)이면 "HH:MM", 아니면 "M월 D일 HH:MM" */
export function clock(iso: string, nowMs: number): string | null {
  const k = kst(iso);
  if (!k) return null;
  return k.day === kstToday(nowMs) ? k.hm : `${k.m}월 ${k.d}일 ${k.hm}`;
}

const OPEN_MS = 15_000;
const MAX_WAIT_MS = 6 * 3600_000; // 다음 상태가 멀어도 이만큼 지나면 다시 확인
const AFTER_CHANGE_MS = 2_000; // 상태 바뀌는 시각 조금 뒤에 묻는다
// 닫힘인데 다음 상태 시각이 이만큼보다 더 지났으면 그 시계는 지금이 아니다(가짜 시계·멈춘 달력) → 바로 다시 묻지 않는다.
// 이보다 덜 지났으면 서버 장 상태가 막 바뀌는 중이라 every 뒤 다시 묻는다
export const STALE_CHANGE_MS = 10 * 60_000;

/** 다음에 부를 때까지(ms) (D120, 패널 모양과 무관): 장 열림·장 상태 모름·값 없음 → every,
 * 닫힘 → 다음 상태 바뀌는 시각 조금 뒤(최대 6시간). 그 시각이 STALE_CHANGE_MS보다 더 지났으면 6시간(D133).
 * 표·미리보기·지금 값·호가가 같이 쓴다 */
export function nextDelayFor(session: Session | null | undefined, ok: boolean, nowMs: number, every = OPEN_MS): number {
  if (!ok || !session || isOpen(session)) return every;
  if (!session.next_change) return MAX_WAIT_MS;
  const at = new Date(session.next_change).getTime();
  if (Number.isNaN(at)) return MAX_WAIT_MS;
  if (nowMs - at > STALE_CHANGE_MS) return MAX_WAIT_MS;
  return Math.min(MAX_WAIT_MS, Math.max(every, at - nowMs + AFTER_CHANGE_MS));
}

/** 다음에 부를 때까지(ms). null = 부르지 않음(연결 안 됨, 안 줘요).
 * 장 열림 → every, 닫힘 → 다음 상태 바뀌는 시각 뒤, 장 상태가 없는 값(환율) → every */
export function nextDelay(panel: Panel<Live> | null, nowMs: number, every = OPEN_MS): number | null {
  if (!panel) return null;
  if (panel.state === "not_connected" || panel.state === "unsupported") return null;
  return nextDelayFor(panel.data?.session ?? null, panel.state === "ok" && !!panel.data, nowMs, every);
}

/** 종목 표 다음 부를 때 (S12b, D121): 키 없음 → 멈춤, 받지 못함 → 15초 뒤 다시,
 * 전날 종가 못 받은 행 있음(pending, D134) → 15초 뒤 다시(서버 캐시라 순위 재호출 없음), 그 밖은 그 시장 장 상태로 */
export function boardDelay(board: Board, nowMs: number): number | null {
  if (board.state === "not_connected") return null;
  if (board.pending) return OPEN_MS;
  return nextDelayFor(board.session, board.state === "ok", nowMs);
}

/** 바뀐 칸 표시 대상 열 */
export type CellCol = "price" | "pct" | "amount" | "volume" | "cap";
/** up·down = 값이 오름·내림(상승·하락색), flat = 늘 커지기만 하는 값(거래량·거래대금, 중립색) */
export type Flash = "up" | "down" | "flat";
export type Changed = Map<string, Partial<Record<CellCol, Flash>>>;

const CELL_VALUE: [CellCol, keyof BoardRow, boolean][] = [
  ["price", "price", true],
  ["pct", "change_pct", true],
  ["amount", "amount", false],
  ["volume", "volume", false],
  ["cap", "market_cap", true],
];

/** 바뀐 칸 (S12b.design, D121): 같은 종목 코드끼리 **화면 글자**를 비교. 앞 응답이 없으면(처음·탭 바꿈) 빈 값.
 * 새로 들어온 종목은 표시 없음. 순서가 바뀌어 다른 자리로 간 줄도 자기 값 기준 */
export function changedCells(prev: BoardRow[] | null, next: BoardRow[], text: (row: BoardRow) => Record<CellCol, string>): Changed {
  const out: Changed = new Map();
  if (!prev) return out;
  const before = new Map(prev.map((r) => [r.code, r]));
  for (const row of next) {
    const old = before.get(row.code);
    if (!old) continue;
    const a = text(old);
    const b = text(row);
    const cells: Partial<Record<CellCol, Flash>> = {};
    for (const [col, field, signed] of CELL_VALUE) {
      if (a[col] === b[col]) continue;
      const x = old[field] as number | null;
      const y = row[field] as number | null;
      cells[col] = !signed ? "flat" : x === null || y === null || x === y ? "flat" : y > x ? "up" : "down";
    }
    if (Object.keys(cells).length > 0) out.set(row.code, cells);
  }
  return out;
}

/** 패널에 쓸 값이 있나 (stale이어도 직전 값이면 씀) */
export function liveOf(panel: Panel<Live> | null | undefined): Live | null {
  return panel && panel.data && (panel.state === "ok" || panel.state === "unavailable") ? panel.data : null;
}

/** 지난 종가 화면 값(상세 응답)에 지금 값(/live 응답 하나)을 덧씌우는 한 곳 (S11·S12c, D122):
 * 머리(last·prev·전날 대비), 52주, 일별 시세 맨 위 줄, 차트 끝 봉(일·주·월 끝 묶음) + 기간 최고·최저·등락, 1일 분봉 꼬리.
 * 앞에서 덧씌운 값에 다시 덧씌워도 같은 결과(끝 묶음은 chart.today_bar를 지금 봉으로 바꿔 둠). 지금 값이 없으면 그대로. 지수·종목 둘 다 */
export function mergeLive<T extends QuoteData>(data: T, live: Live | null): T {
  if (!live) return data;
  const bar = live.bar;
  const last = bar ? { ...bar } : { ...data.last, close: live.price };
  const out: T = { ...data, last };
  if (live.prev && live.change !== null && live.change_pct !== null) {
    out.prev = live.prev;
    out.change = live.change;
    out.change_pct = live.change_pct;
  }
  if (bar) {
    const w52 = { high: data.w52.high, low: data.w52.low };
    if (bar.high > w52.high.price) w52.high = { date: bar.date, price: bar.high };
    if (bar.low < w52.low.price) w52.low = { date: bar.date, price: bar.low };
    out.w52 = w52;
    out.days = mergeDays(data.days, bar, out.change, out.change_pct);
    if (data.chart.range !== "1d") out.chart = mergeEndBar(data.chart, bar, data.decimals);
  }
  if (data.chart.range === "1d" && live.minutes && live.minutes.bars.length > 0) {
    out.chart = mergeMinutes(out.chart, live.minutes, data.decimals);
  }
  return out;
}

/** 묶음 열쇠: 주 = 그 주 월요일, 월 = YYYY-MM (서버 chart._bucket과 같음) */
function bucketOf(day: string, interval: string): string {
  if (interval === "m") return day.slice(0, 7);
  const t = new Date(`${day}T00:00:00Z`);
  const back = (t.getUTCDay() + 6) % 7; // 월 0 … 일 6
  return new Date(t.getTime() - back * 86400_000).toISOString().slice(0, 10);
}

/** 일·주·월 끝 봉을 지금 봉으로 (D122): 같은 묶음이면 고 = max, 저 = min, 종 = 지금, 거래량 = 묶음 − 묶음에 든 오늘 몫 + 지금.
 * 다음 묶음이면 새 봉. 기간 끝·최고·최저·등락도 같이 */
function mergeEndBar(chart: StockChart, bar: DayQuote, dec: number): StockChart {
  if (chart.bars.length === 0) return chart;
  const bars = chart.bars.slice();
  const end = bars[bars.length - 1];
  if (end[0] > bar.date) return chart;
  const candle: Candle = [bar.date, bar.open, bar.high, bar.low, bar.close, bar.volume];
  if (chart.interval === "d" || bucketOf(end[0], chart.interval) !== bucketOf(bar.date, chart.interval)) {
    if (end[0] === bar.date) bars[bars.length - 1] = candle;
    else bars.push(candle);
  } else {
    const prior = chart.today_bar && chart.today_bar[0] === bar.date ? chart.today_bar : null; // 묶음에 이미 든 오늘 몫
    const volume = bar.volume === null ? end[5] : (end[5] ?? 0) - (prior?.[5] ?? 0) + bar.volume;
    bars[bars.length - 1] = [end[0], end[1], Math.max(end[2], bar.high), Math.min(end[3], bar.low), bar.close, volume];
  }
  const change = roundHalfUp(bar.close - chart.first.close, dec);
  return {
    ...chart,
    bars,
    today_bar: candle,
    last: { date: bar.date, close: bar.close },
    high: bar.high > chart.high.price ? { date: bar.date, price: bar.high } : chart.high,
    low: bar.low < chart.low.price ? { date: bar.date, price: bar.low } : chart.low,
    change,
    change_pct: chart.first.close ? roundHalfUp(((bar.close - chart.first.close) / chart.first.close) * 100, 2) : 0,
  };
}

/** 1일 분봉 꼬리 붙이기 (D122): 같은 거래일이면 꼬리 첫 봉 시각부터 바꿔 끼움(마지막 봉은 자라는 중이라 다시 옴),
 * 다른 날이면 통째로. 처음 봉 대비 등락·최고·최저는 서버 minute_view와 같은 규칙(같으면 이른 시각) */
function mergeMinutes(chart: StockChart, minutes: NonNullable<Live["minutes"]>, dec: number): StockChart {
  const tail = minutes.bars;
  const same = chart.day === minutes.day && chart.bars.length > 0;
  const bars = same ? [...chart.bars.filter((b) => b[0] < tail[0][0]), ...tail] : tail.slice();
  let high = bars[0];
  let low = bars[0];
  for (const b of bars) {
    if (b[2] > high[2]) high = b;
    if (b[3] < low[3]) low = b;
  }
  const first = bars[0];
  const lastBar = bars[bars.length - 1];
  return {
    ...chart,
    state: "ok",
    day: minutes.day,
    today: minutes.today,
    bars,
    from: 0,
    first: { date: first[0], close: first[4] },
    last: { date: lastBar[0], close: lastBar[4] },
    high: { date: high[0], price: high[2] },
    low: { date: low[0], price: low[3] },
    change: roundHalfUp(lastBar[4] - first[4], dec),
    change_pct: first[4] ? roundHalfUp(((lastBar[4] - first[4]) / first[4]) * 100, 2) : 0,
  };
}

/** 1일 화면 처음부터(분봉을 아직 못 받음) = 그날 봉 전부 */
const FROM_START = "1970-01-01T00:00:00+00:00";

/** 1일 화면이면 꼬리를 달라고 보낼 시각 = 지금 차트 마지막 분봉 시각(없으면 처음부터). 그 밖·연결 안 됨·안 줘요는 null */
export function minuteTail(chart: StockChart | null | undefined): string | null {
  if (!chart || chart.range !== "1d" || chart.state === "not_connected" || chart.state === "unsupported") return null;
  return chart.bars.length > 0 ? chart.bars[chart.bars.length - 1][0] : FROM_START;
}

function mergeDays(days: DayRow[], bar: NonNullable<Live["bar"]>, change: number | null, pct: number | null): DayRow[] {
  const row: DayRow = { ...bar, change, change_pct: pct };
  if (days.length === 0) return [row];
  if (days[0].date === bar.date) return [row, ...days.slice(1)];
  if (days[0].date < bar.date) return [row, ...days.slice(0, days.length - 1)];
  return days;
}

/** 분봉 시각 글자(봉 날짜 자리 = 한국 시각 ISO): 그날이 오늘이면 "HH:MM", 아니면 "M월 D일 HH:MM" */
export function minuteLabel(iso: string, today: boolean): string {
  const k = kst(iso);
  if (!k) return iso;
  return today ? k.hm : `${k.m}월 ${k.d}일 ${k.hm}`;
}

/** 분봉 날짜 자리(ISO) → 차트 시간 값(초). 축 글자를 UTC로 읽으면 한국 시각이 되게 9시간 민다 */
export function minuteTime(iso: string): number {
  return Math.floor(new Date(iso).getTime() / 1000) + 9 * 3600;
}

/** 미리보기 칸 값 (S12d, D123). 응답이 없거나 늦으면 표 행 값(이름·현재가·등락률·거래량·거래대금)만, 나머지 null(칸 빔).
 * 지금 값이 있으면 상세 머리와 같은 식: 1일 범위 = 오늘 봉 저·고, 52주 = 서버 값 ∪ 오늘 봉, 시가총액 = 발행주식수 × 지금 가격,
 * 3개월 봉 끝 = 오늘 봉 */
export interface PreviewView {
  price: number;
  change: number | null;
  pct: number | null;
  at: string | null;
  day: { low: number; high: number } | null;
  w52: { high: { date: string; price: number }; low: { date: string; price: number } } | null;
  open: number | null;
  volume: number | null;
  amount: number | null;
  cap: number | null;
  bars: Candle[] | null;
}

export function previewView(row: BoardRow, p: BoardPreview | null): PreviewView {
  const live = p ? liveOf(p.live) : null;
  const bar = live?.bar ?? null;
  const price = live ? live.price : row.price;
  let w52: PreviewView["w52"] = null;
  if (p) {
    w52 = { high: p.w52.high, low: p.w52.low };
    if (bar && bar.high > w52.high.price) w52.high = { date: bar.date, price: bar.high };
    if (bar && bar.low < w52.low.price) w52.low = { date: bar.date, price: bar.low };
  }
  let bars: Candle[] | null = null;
  if (p) {
    bars = p.bars.map(([d, o, h, l, c]) => [d, o, h, l, c, null] as Candle);
    if (bar && bars.length > 0) {
      const candle: Candle = [bar.date, bar.open, bar.high, bar.low, bar.close, null];
      const end = bars[bars.length - 1][0];
      if (end === bar.date) bars[bars.length - 1] = candle;
      else if (end < bar.date) bars.push(candle);
    }
  }
  return {
    price,
    change: live && live.change !== null ? live.change : null,
    pct: live && live.change_pct !== null ? live.change_pct : row.change_pct,
    at: live?.at ?? null,
    day: bar ? { low: bar.low, high: bar.high } : null,
    w52,
    open: bar ? bar.open : null,
    volume: bar?.volume ?? row.volume,
    amount: p?.amount?.value ?? row.amount,
    cap: p && p.shares !== null && live ? p.shares * price : null,
    bars,
  };
}
