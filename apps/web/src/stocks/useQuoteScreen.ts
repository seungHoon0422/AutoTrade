/** 종목 화면과 지수 화면이 같이 쓰는 상태 (S9a·S9b): 주소(range·interval·type), 불러오기 순서, 지표 켜기, 일별 표 펼침.
 * 화면 하나 = 읽기 API 하나 (D19). 기간·봉을 바꾸면 같은 API를 다시 부르고, 늦게 온 앞 응답은 버린다. */
import { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import type { ChartInterval, ChartRange, ClosePoint, DayQuote, DayRow, Experience, PricePoint, StockChart } from "../api";
import { allowed, DEFAULT_INTERVAL, DEFAULT_RANGE, INTERVALS, RANGES, TYPES, type ChartType } from "./stockText";
import { defaultDailyOpen, defaultToggles, defaultType, type Toggles } from "./toggles";

/** 머리·차트·표가 쓰는 공통 값 (종목 응답, 지수 응답 둘 다 이 모양을 품음) */
export interface QuoteData {
  name: string;
  decimals: number;
  last: DayQuote;
  prev: ClosePoint | null;
  change: number | null;
  change_pct: number | null;
  w52: { high: PricePoint; low: PricePoint };
  chart: StockChart;
  days: DayRow[];
  experience: Experience;
  shares?: number | null;
  market_cap?: number | null;
  amount?: { value: number; date: string } | null;
}

export type Failure<B> = { kind: "pricesError"; basics: B | null } | { kind: "listingError" } | { kind: "serverError" };

export type LoadState<T, B> =
  | { key: string; kind: "ready"; data: T }
  | { key: string; kind: "notFound" }
  | ({ key: string } & Failure<B>);

/** 이 시간 전에는 숫자 자리를 비워 둔다(깜빡임 방지). 15초 timeout은 api.ts */
const LOADING_DELAY_MS = 300;

function isRange(value: string | null): value is ChartRange {
  return RANGES.some((r) => r.value === value);
}

function isInterval(value: string | null): value is ChartInterval {
  return INTERVALS.some((i) => i.value === value);
}

function isType(value: string | null): value is ChartType {
  return TYPES.some((t) => t.value === value);
}

interface Options<T, B> {
  /** 화면 대상(종목·지수). 바뀌면 처음 불러오기 */
  key: string;
  /** false면 부르지 않음(주소 고치는 중 등) */
  enabled: boolean;
  load: (range: ChartRange, interval: ChartInterval) => Promise<T | null>;
  /** 실패를 화면 상태로 */
  fail: (e: unknown) => Failure<B>;
}

export function useQuoteScreen<T extends QuoteData, B>({ key, enabled, load, fail }: Options<T, B>) {
  const [params, setParams] = useSearchParams();
  const rangeParam = params.get("range");
  const range: ChartRange = isRange(rangeParam) ? rangeParam : DEFAULT_RANGE; // 이상한 값 → 1년
  const intervalParam = params.get("interval");
  // 이상한 값이나 그 기간에 안 되는 봉 → 일봉. 서버에 묻기 전에 고친다(422를 화면에 안 보임)
  const interval: ChartInterval =
    isInterval(intervalParam) && allowed(range, intervalParam) ? intervalParam : DEFAULT_INTERVAL;
  const typeParam = params.get("type");

  const [state, setState] = useState<LoadState<T, B> | null>(null);
  const [chartError, setChartError] = useState<"server" | "prices" | null>(null);
  const [showLoading, setShowLoading] = useState(false);
  const [retrying, setRetrying] = useState(false);
  const [attempt, setAttempt] = useState(0);
  // 지표 켜기·일별 표 펼침: 첫 응답의 경험으로 한 번 정하고, 그다음은 사용자가 바꾼 대로
  const [toggles, setToggles] = useState<Toggles | null>(null);
  const [dailyOpen, setDailyOpen] = useState<boolean | null>(null);
  const seq = useRef(0);
  const stateRef = useRef(state);
  stateRef.current = state;
  const loadRef = useRef(load);
  loadRef.current = load;
  const failRef = useRef(fail);
  failRef.current = fail;

  useEffect(() => {
    if (!enabled) return;
    const mine = ++seq.current;
    const prev = stateRef.current;
    // 같은 대상이 이미 떠 있으면 옵션만 바꾸는 중: 머리·차트는 새 응답이 올 때까지 앞 값 그대로
    const optionOnly = prev?.key === key && prev.kind === "ready";
    let timer: ReturnType<typeof setTimeout> | undefined;
    if (prev?.key !== key) {
      setShowLoading(false);
      setChartError(null);
      timer = setTimeout(() => setShowLoading(true), LOADING_DELAY_MS);
    }
    loadRef.current(range, interval)
      .then((data) => {
        if (mine !== seq.current) return; // 늦게 온 앞 응답은 버린다
        setChartError(null);
        if (data) {
          setToggles((t) => t ?? defaultToggles(data.experience));
          setDailyOpen((o) => o ?? defaultDailyOpen(data.experience));
        }
        setState(data ? { key, kind: "ready", data } : { key, kind: "notFound" });
      })
      .catch((e: unknown) => {
        if (mine !== seq.current) return;
        const f = failRef.current(e);
        if (optionOnly) {
          setChartError(f.kind === "pricesError" ? "prices" : "server");
          return;
        }
        setState({ key, ...f });
      })
      .finally(() => {
        if (mine === seq.current) setRetrying(false);
      });
    return () => clearTimeout(timer);
  }, [enabled, key, range, interval, attempt]);

  function retry() {
    setRetrying(true);
    setAttempt((n) => n + 1);
  }

  /** 같은 옵션으로 조용히 다시 받기(1일 차트 장중 갱신). 화면은 새 응답까지 그대로 */
  const refresh = useCallback(() => setAttempt((n) => n + 1), []);

  /** 버튼은 그 값만 바꿔 replace. 주소에 없던 값을 새로 쓰지 않는다 */
  function setParam(name: string, value: string, also?: [string, string]) {
    const p = new URLSearchParams(params);
    p.set(name, value);
    if (also) p.set(also[0], also[1]);
    setParams(p, { replace: true });
  }

  const current = state?.key === key ? state : null;
  const experience: Experience = current?.kind === "ready" ? current.data.experience : "beginner";
  const type: ChartType = isType(typeParam) ? typeParam : defaultType(experience);

  return {
    current,
    showLoading,
    chartError,
    retrying,
    retry,
    refresh,
    range,
    interval,
    type,
    show: toggles ?? defaultToggles(experience),
    dailyOpen: dailyOpen ?? defaultDailyOpen(experience),
    pickRange(next: ChartRange) {
      if (next === range) return;
      // 지금 봉이 새 기간에 안 되면 일봉으로 같이 바꾼다
      setParam("range", next, allowed(next, interval) ? undefined : ["interval", DEFAULT_INTERVAL]);
    },
    pickInterval(next: ChartInterval) {
      if (next !== interval && allowed(range, next)) setParam("interval", next);
    },
    pickType(next: ChartType) {
      if (next !== type) setParam("type", next);
    },
    toggle(name: keyof Toggles) {
      setToggles((t) => {
        const base = t ?? defaultToggles(experience);
        return { ...base, [name]: !base[name] };
      });
    },
    toggleDaily() {
      setDailyOpen((o) => !(o ?? defaultDailyOpen(experience)));
    },
  };
}

export type QuoteScreen = ReturnType<typeof useQuoteScreen>;
