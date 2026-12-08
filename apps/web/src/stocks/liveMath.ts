/** 지금 값(S11) 순수 계산: 장 상태, 한국 시각 글자, 다음 갱신까지, 지난 종가 화면 값에 지금 값 덧씌우기.
 * 화면 시각은 전부 한국 시각(사용자 결정). 미국 일봉 날짜는 미국 거래일 그대로. liveMath.test.mjs로 확인한다. */
import type { Candle, DayRow, Live, Market, Panel, Phase, Session } from "../api";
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

/** 다음에 부를 때까지(ms). null = 부르지 않음(연결 안 됨, 안 줘요).
 * 장 열림 → every, 닫힘 → 다음 상태 바뀌는 시각 뒤, 장 상태가 없는 값(환율) → every */
export function nextDelay(panel: Panel<Live> | null, nowMs: number, every = OPEN_MS): number | null {
  if (!panel) return null;
  if (panel.state === "not_connected" || panel.state === "unsupported") return null;
  const session = panel.data?.session ?? null;
  if (!panel.data || panel.state !== "ok" || !session || isOpen(session)) return every;
  if (!session.next_change) return MAX_WAIT_MS;
  const at = new Date(session.next_change).getTime();
  if (Number.isNaN(at)) return MAX_WAIT_MS;
  return Math.min(MAX_WAIT_MS, Math.max(every, at - nowMs + AFTER_CHANGE_MS));
}

/** 패널에 쓸 값이 있나 (stale이어도 직전 값이면 씀) */
export function liveOf(panel: Panel<Live> | null | undefined): Live | null {
  return panel && panel.data && (panel.state === "ok" || panel.state === "unavailable") ? panel.data : null;
}

/** 지난 종가 화면 값(일봉 응답)에 지금 값을 덧씌운다: 머리(last·prev·전날 대비), 52주, 차트 끝 봉(일봉만), 일별 시세 맨 위 줄.
 * 지금 값이 없으면 그대로. 지수·종목 둘 다 */
export function mergeLive<T extends QuoteData>(data: T, live: Live | null): T {
  if (!live) return data;
  const dec = data.decimals;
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
    const chart = data.chart;
    if (chart.interval === "d" && chart.range !== "1d" && chart.bars.length > 0) {
      const bars = chart.bars.slice();
      const end = bars[bars.length - 1][0];
      const candle: Candle = [bar.date, bar.open, bar.high, bar.low, bar.close, bar.volume];
      if (end === bar.date) bars[bars.length - 1] = candle;
      else if (end < bar.date) bars.push(candle);
      if (bars !== chart.bars) {
        const change = roundHalfUp(bar.close - chart.first.close, dec);
        out.chart = {
          ...chart,
          bars,
          last: { date: bar.date, close: bar.close },
          high: bar.high > chart.high.price ? { date: bar.date, price: bar.high } : chart.high,
          low: bar.low < chart.low.price ? { date: bar.date, price: bar.low } : chart.low,
          change,
          change_pct: chart.first.close ? roundHalfUp(((bar.close - chart.first.close) / chart.first.close) * 100, 2) : 0,
        };
      }
    }
  }
  return out;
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
