/** 종목 차트 (S9a, D85). lightweight-charts 5.3.0을 import하는 유일한 파일. StockChart가 React.lazy로 불러온다.
 * 받은 봉 값을 그대로 그릴 뿐 계산은 안 한다(지표는 indicators.ts). 캔버스 안에 브랜드 파랑·글자·신호 표시 없음.
 * 정보 상자·기간 최고최저 표시(S10a)는 캔버스 밖 HTML이 그린다: 여기서는 좌표만 알려 준다(onHover·onLayout).
 * 라이선스: layout.attributionLogo 켠 채(tradingview.com 링크 포함, D85). */
import { useEffect, useRef } from "react";
import {
  CandlestickSeries,
  ColorType,
  createChart,
  CrosshairMode,
  HistogramSeries,
  LineSeries,
  LineStyle,
  TickMarkType,
  type IChartApi,
  type ISeriesApi,
  type SeriesType,
  type LineWidth,
  type Logical,
  type MouseEventParams,
  type Time,
} from "lightweight-charts";
import type { Candle } from "../api";
import { MOBILE, useMedia, WIDE } from "../components/useMedia";
import { formatCount, formatNum } from "../format";
import type { Series } from "./indicators";
import { minuteTime } from "./liveMath";
import type { ChartType } from "./stockText";
import type { Toggles } from "./toggles";

export interface ChartLines {
  ma: { key: "ma5" | "ma20" | "ma60" | "ma120"; color: string; values: Series }[];
  bb: { upper: Series; mid: Series; lower: Series };
  rsi: Series;
  macd: { macd: Series; signal: Series; hist: Series };
}

/** 올려 보는 봉: 순번, 봉 가운데 x(차트 왼쪽 기준 px), 손가락인지 */
export interface ChartHover {
  index: number;
  x: number;
  touch: boolean;
}

/** 덧그림 자리: 그림 영역 폭(가격 축 왼쪽 선까지), 가격 칸 높이, 최고·최저 봉의 꼬리 끝 좌표 */
export interface ChartLayout {
  plotW: number;
  priceH: number;
  high: { x: number; y: number } | null;
  low: { x: number; y: number } | null;
  /** 라이선스 로고(D85)가 가격 칸 안에 있을 때 그 자리(가격 칸 기준). 아래 칸이 있으면 로고는 맨 아래 칸으로 가서 null */
  logo: { left: number; top: number; right: number; bottom: number } | null;
}

/** 기간 최고·최저 (D81: 고가·저가 기준). 순번은 bars 기준 */
export interface ChartMarks {
  highIndex: number;
  highPrice: number;
  lowIndex: number;
  lowPrice: number;
}

interface CandleChartProps {
  bars: Candle[];
  /** 기간 첫 봉 순번. bars[from:]만 보인다 */
  from: number;
  decimals: number;
  type: ChartType;
  /** 선 모드 색 = 기간 등락 부호 */
  tone: "up" | "down" | "flat";
  /** 선 모드 점선 = 기간 첫 종가 */
  baseline: number;
  show: Toggles;
  hasVolume: boolean;
  lines: ChartLines;
  /** 기간 최고·최저 봉. 선 모드도 이 값이 가격 축 안에 들게 한다 */
  marks: ChartMarks | null;
  /** 올려 보기: 그 봉, 손을 떼면 null */
  onHover: (hover: ChartHover | null) => void;
  /** 크기·축이 바뀔 때마다 */
  onLayout: (layout: ChartLayout | null) => void;
  label: string;
  /** 종목 메인 미리보기(S10b): 높이 --preview-chart-h, 십자선·점선 없음, 화면 읽기에서 숨김 */
  compact?: boolean;
}

const THIN = 1.5 as LineWidth; // 지표 선 1.5px (타입은 정수만 적혀 있지만 그리기는 실수 폭을 받는다)

/** 시간 축 글자: 연 "2026년", 월 "3월", 일 "17일", 분봉 "HH:MM"(한국 시각, minuteTime이 9시간 민 값을 UTC로 읽음) */
function tick(time: Time, type: TickMarkType): string {
  let y: number;
  let m: number;
  let d: number;
  if (typeof time === "string") [y, m, d] = time.split("-").map(Number);
  else if (typeof time === "number") {
    const t = new Date(time * 1000);
    [y, m, d] = [t.getUTCFullYear(), t.getUTCMonth() + 1, t.getUTCDate()];
    if (type === TickMarkType.Time || type === TickMarkType.TimeWithSeconds) {
      const p2 = (n: number) => String(n).padStart(2, "0");
      return `${p2(t.getUTCHours())}:${p2(t.getUTCMinutes())}`;
    }
  } else ({ year: y, month: m, day: d } = time);
  if (type === TickMarkType.Year) return `${y}년`;
  if (type === TickMarkType.Month) return `${m}월`;
  return `${d}일`;
}

/** 봉 날짜 자리 → 차트 시간: 일·주·월봉은 "YYYY-MM-DD" 그대로, 분봉(ISO 시각)은 초 */
function toTime(day: string): Time {
  return (day.length > 10 ? minuteTime(day) : day) as Time;
}

export default function CandleChart(props: CandleChartProps) {
  const { bars, from, decimals, type, tone, baseline, show, hasVolume, lines, marks, label, compact = false } = props;
  const boxRef = useRef<HTMLDivElement>(null);
  const hoverRef = useRef(props.onHover);
  hoverRef.current = props.onHover;
  const layoutRef = useRef(props.onLayout);
  layoutRef.current = props.onLayout;
  const mobile = useMedia(MOBILE);
  // 1280 이상은 칸이 더 높다(S10c). 넘나들 때 차트를 새로 만들지 않고 높이만 바꾼다(아래 효과)
  const wide = useMedia(WIDE);
  const wideRef = useRef(wide);
  wideRef.current = wide;
  const resizeRef = useRef<(() => void) | null>(null);
  // 지금 올려 둔 봉(S12c): 값 갱신으로 차트를 다시 그려도 같은 자리에 상자를 다시 띄운다. 차트 밖으로 나가면 null
  const heldRef = useRef<{ index: number; touch: boolean } | null>(null);

  useEffect(() => {
    const box = boxRef.current;
    if (!box || bars.length === 0) return;
    const css = getComputedStyle(box);
    const tok = (name: string) => css.getPropertyValue(name).trim();
    const px = (name: string) => parseFloat(tok(name));
    const c = {
      up: tok("--up"),
      down: tok("--down"),
      flat: tok("--ink-500"),
      ink: tok("--ink-900"),
      muted: tok("--ink-500"),
      line: tok("--line"),
      bg: tok("--bg"),
    };
    const volumeOn = show.volume && hasVolume;
    const heightsNow = () => {
      const sm = mobile ? "-sm" : wideRef.current ? "-wide" : "";
      const h = (name: string) => {
        const v = px(`${name}${sm}`);
        return Number.isFinite(v) ? v : px(name); // 그 폭의 토큰이 없으면 기본 높이
      };
      if (compact) {
        // 미리보기: 감싼 칸 높이(남는 높이, CSS가 min~max로 정함)를 채운다. 칸 높이가 없으면 토큰 높이
        const room = box.parentElement?.clientHeight ?? 0;
        return [(room > 0 ? room : px("--preview-chart-h")) - px("--candle-axis-h")];
      }
      const out = [h("--candle-price-h")];
      if (volumeOn) out.push(h("--candle-volume-h"));
      if (show.rsi) out.push(h("--candle-sub-h"));
      if (show.macd) out.push(h("--candle-sub-h"));
      return out;
    };
    let heights = heightsNow();
    const sepW = px("--border-w");
    const setBoxHeight = () => {
      box.style.height = `${heights.reduce((a, b) => a + b, 0) + sepW * (heights.length - 1) + px("--candle-axis-h")}px`;
    };
    setBoxHeight();

    const priceFmt = { type: "custom" as const, formatter: (v: number) => formatNum(v, decimals), minMove: 10 ** -decimals };
    const chart: IChartApi = createChart(box, {
      autoSize: true,
      layout: {
        background: { type: ColorType.Solid, color: c.bg },
        textColor: c.muted,
        fontSize: px("--fs-13"),
        fontFamily: tok("--font-sans"),
        attributionLogo: true,
        panes: { separatorColor: c.line, separatorHoverColor: c.line, enableResize: false },
      },
      grid: { vertLines: { visible: false }, horzLines: { visible: false } },
      rightPriceScale: { borderColor: c.line, entireTextOnly: true }, // 맨 위·아래 숫자가 반쯤 잘리면 안 그림
      timeScale: {
        borderColor: c.line,
        rightOffset: 0,
        minBarSpacing: 0.001,
        lockVisibleTimeRangeOnResize: true,
        timeVisible: bars[0][0].length > 10, // 분봉: 눈금을 시각으로
        tickMarkFormatter: tick,
      },
      crosshair: {
        mode: compact ? CrosshairMode.Hidden : CrosshairMode.Normal,
        vertLine: { color: c.muted, width: 1, style: LineStyle.Dashed, labelVisible: false },
        horzLine: { color: c.muted, width: 1, style: LineStyle.Dashed, labelBackgroundColor: c.ink },
      },
      // 끌기·확대 없음: 기간은 버튼으로만. 손가락 세로 끌기는 페이지 스크롤에 양보
      handleScroll: { mouseWheel: false, pressedMouseMove: false, horzTouchDrag: false, vertTouchDrag: false },
      handleScale: { mouseWheel: false, pinch: false, axisPressedMouseMove: false, axisDoubleClickReset: false },
    });

    const colorOf = (b: Candle) => (b[4] > b[1] ? c.up : b[4] < b[1] ? c.down : c.flat);
    const base = { lastValueVisible: false, priceLineVisible: false, crosshairMarkerVisible: false };
    // 차트에는 기간 봉만 넣는다(지표는 앞 봉까지 써서 계산된 값을 그 자리부터 그림). 그래야 양 끝 축 글자가 안 잘림
    const shown = bars.slice(from);
    const time = (i: number) => toTime(bars[i][0]);
    const points = (s: Series) =>
      s.flatMap((v, i) => (v === null || i < from ? [] : [{ time: time(i), value: v }]));

    // 가격 칸
    let main: ISeriesApi<SeriesType>;
    if (type === "candle") {
      const s = chart.addSeries(CandlestickSeries, { priceFormat: priceFmt, priceLineVisible: false, lastValueVisible: true });
      s.setData(shown.map((b) => {
        const color = colorOf(b);
        return { time: toTime(b[0]), open: b[1], high: b[2], low: b[3], close: b[4], color, wickColor: color, borderColor: color };
      }));
      main = s;
    } else {
      const color = tone === "up" ? c.up : tone === "down" ? c.down : c.flat;
      const s = chart.addSeries(LineSeries, {
        color,
        lineWidth: 2,
        priceFormat: priceFmt,
        priceLineVisible: false,
        lastValueVisible: true,
        pointMarkersVisible: shown.length === 1,
        // 선은 종가만 그려서 기간 최고(고가)·최저(저가)가 축 밖일 수 있다 → 그 값까지 축에 넣어 표시가 봉 높이에 붙게
        autoscaleInfoProvider: (original: () => { priceRange: { minValue: number; maxValue: number } | null } | null) => {
          const res = original();
          if (!res?.priceRange || !marks) return res;
          return {
            ...res,
            priceRange: {
              minValue: Math.min(res.priceRange.minValue, marks.lowPrice),
              maxValue: Math.max(res.priceRange.maxValue, marks.highPrice),
            },
          };
        },
      });
      s.setData(shown.map((b) => ({ time: toTime(b[0]), value: b[4] })));
      if (!compact) {
        s.createPriceLine({ price: baseline, color: c.line, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: false, title: "" });
      }
      main = s;
    }
    for (const ma of lines.ma) {
      if (!show[ma.key]) continue;
      chart.addSeries(LineSeries, { ...base, color: ma.color, lineWidth: THIN, priceFormat: priceFmt }).setData(points(ma.values));
    }
    if (show.bb) {
      const opt = { ...base, color: c.muted, lineWidth: 1 as LineWidth, priceFormat: priceFmt };
      chart.addSeries(LineSeries, opt).setData(points(lines.bb.upper));
      chart.addSeries(LineSeries, { ...opt, lineStyle: LineStyle.Dashed }).setData(points(lines.bb.mid));
      chart.addSeries(LineSeries, opt).setData(points(lines.bb.lower));
    }

    let pane = 0;
    if (volumeOn) {
      pane += 1;
      const s = chart.addSeries(
        HistogramSeries,
        { priceFormat: { type: "custom", formatter: (v: number) => formatCount(v), minMove: 1 }, priceLineVisible: false, lastValueVisible: false },
        pane,
      );
      s.setData(shown.map((b) => (b[5] === null ? { time: toTime(b[0]) } : { time: toTime(b[0]), value: b[5], color: colorOf(b) })));
    }
    if (show.rsi) {
      pane += 1;
      const s = chart.addSeries(
        LineSeries,
        {
          ...base,
          color: c.ink,
          lineWidth: THIN,
          priceFormat: { type: "custom", formatter: (v: number) => formatNum(v, 0), minMove: 0.01 },
          autoscaleInfoProvider: () => ({ priceRange: { minValue: 0, maxValue: 100 } }),
        },
        pane,
      );
      s.setData(points(lines.rsi));
      for (const level of [70, 30]) {
        s.createPriceLine({ price: level, color: c.muted, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: false, title: "" });
      }
    }
    if (show.macd) {
      pane += 1;
      const fmt = { type: "custom" as const, formatter: (v: number) => formatNum(v, decimals), minMove: 10 ** -decimals };
      chart
        .addSeries(HistogramSeries, { ...base, priceFormat: fmt }, pane)
        .setData(lines.macd.hist.flatMap((v, i) => (v === null || i < from ? [] : [{ time: time(i), value: v, color: v > 0 ? c.up : v < 0 ? c.down : c.flat }])));
      chart.addSeries(LineSeries, { ...base, color: c.ink, lineWidth: THIN, priceFormat: fmt }, pane).setData(points(lines.macd.macd));
      chart.addSeries(LineSeries, { ...base, color: c.muted, lineWidth: 1, priceFormat: fmt }, pane).setData(points(lines.macd.signal));
    }
    chart.panes().forEach((p, i) => p.setStretchFactor(heights[i] ?? 1));

    // 보이는 범위 = 기간 봉만 (앞 봉은 지표 계산용)
    const last = bars.length - 1; // 순번은 bars 기준, 차트 논리 순번 = 순번 − from
    // 캔들은 양 끝 봉이 반쯤 잘리지 않게 반 칸 여유, 선은 기간 밖 봉에서 선이 들어오지 않게 딱 맞춤
    const pad = type === "candle" ? 0.5 : 0;
    const xOf = (i: number) => chart.timeScale().logicalToCoordinate((i - from) as Logical);

    // 덧그림 좌표: 그림 영역 폭, 가격 칸 높이, 최고·최저 꼬리 끝
    let frame = 0;
    const report = () => {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        const size = chart.paneSize(0);
        const pt = (i: number, price: number) => {
          const x = xOf(i);
          const y = main.priceToCoordinate(price);
          return x === null || y === null ? null : { x, y };
        };
        const logoEl = box.querySelector<HTMLElement>('a[href*="tradingview.com"]');
        const r = logoEl?.getBoundingClientRect();
        const o = box.getBoundingClientRect();
        const logo =
          r && r.width > 0 && r.top - o.top < size.height
            ? { left: r.left - o.left, top: r.top - o.top, right: r.right - o.left, bottom: r.bottom - o.top }
            : null;
        layoutRef.current({
          plotW: size.width,
          priceH: size.height,
          logo,
          high: marks ? pt(marks.highIndex, marks.highPrice) : null,
          low: marks ? pt(marks.lowIndex, marks.lowPrice) : null,
        });
      });
    };
    const fit = () => {
      chart.timeScale().setVisibleLogicalRange({ from: -pad, to: last - from + pad });
      report();
    };
    fit();
    chart.timeScale().subscribeSizeChange(fit);
    resizeRef.current = () => {
      heights = heightsNow();
      setBoxHeight();
      chart.panes().forEach((p, i) => p.setStretchFactor(heights[i] ?? 1));
      report();
    };

    const clamp = (logical: number) => Math.min(last, Math.max(from, Math.round(logical) + from));
    const hoverAt = (i: number, touch: boolean) => {
      const x = xOf(i);
      heldRef.current = { index: i, touch };
      hoverRef.current(x === null ? null : { index: i, x, touch });
    };
    const onMove = (param: MouseEventParams<Time>) => {
      if (!param.point || param.logical === undefined || param.logical < -0.5 || param.logical > last - from + 0.5) {
        heldRef.current = null;
        hoverRef.current(null);
        return;
      }
      hoverAt(clamp(param.logical), false);
    };
    chart.subscribeCrosshairMove(onMove);

    // 손가락: 가로 끌기 = 십자선 따라감, 세로 끌기 = 페이지 스크롤(touch-action: pan-y, CSS)
    const touchIndex = (e: PointerEvent) => {
      const x = e.clientX - box.getBoundingClientRect().left;
      const logical = chart.timeScale().coordinateToLogical(x);
      return logical === null ? null : clamp(logical);
    };
    const onPointer = (e: PointerEvent) => {
      if (e.pointerType !== "touch") return;
      const i = touchIndex(e);
      if (i === null) return;
      const first = chart.panes()[0].getSeries()[0];
      chart.setCrosshairPosition(bars[i][4], time(i), first);
      hoverAt(i, true);
    };
    const onPointerEnd = (e: PointerEvent) => {
      if (e.pointerType !== "touch") return;
      chart.clearCrosshairPosition();
      heldRef.current = null;
      hoverRef.current(null);
    };
    const onLeave = () => {
      heldRef.current = null;
    };
    box.addEventListener("mouseleave", onLeave);
    // 값 갱신으로 다시 그렸으면 올려 두었던 봉에 십자선·상자를 다시(가리키던 봉이 끝 봉이면 새 값)
    const held = heldRef.current;
    let restore = 0;
    if (held && !compact) {
      restore = requestAnimationFrame(() => {
        const i = Math.min(Math.max(held.index, from), last);
        const first = chart.panes()[0].getSeries()[0];
        if (first) chart.setCrosshairPosition(bars[i][4], time(i), first);
        hoverAt(i, held.touch);
      });
    }
    box.addEventListener("pointerdown", onPointer);
    box.addEventListener("pointermove", onPointer);
    box.addEventListener("pointerup", onPointerEnd);
    box.addEventListener("pointercancel", onPointerEnd);
    box.addEventListener("pointerleave", onPointerEnd);

    return () => {
      cancelAnimationFrame(restore);
      box.removeEventListener("mouseleave", onLeave);
      box.removeEventListener("pointerdown", onPointer);
      box.removeEventListener("pointermove", onPointer);
      box.removeEventListener("pointerup", onPointerEnd);
      box.removeEventListener("pointercancel", onPointerEnd);
      box.removeEventListener("pointerleave", onPointerEnd);
      chart.unsubscribeCrosshairMove(onMove);
      cancelAnimationFrame(frame);
      resizeRef.current = null;
      chart.remove();
      hoverRef.current(null);
      layoutRef.current(null);
    };
  }, [bars, from, decimals, type, tone, baseline, show, hasVolume, lines, marks, mobile, compact]);

  useEffect(() => {
    resizeRef.current?.();
  }, [wide]);

  if (compact) return <div ref={boxRef} className="stock-candle" aria-hidden="true" />;
  return <div ref={boxRef} className="stock-candle" role="img" aria-label={label} />;
}
