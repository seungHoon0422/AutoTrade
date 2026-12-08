/** 종목 차트 (S9a, D85). lightweight-charts 5.3.0을 import하는 유일한 파일. StockChart가 React.lazy로 불러온다.
 * 받은 봉 값을 그대로 그릴 뿐 계산은 안 한다(지표는 indicators.ts). 캔버스 안에 브랜드 파랑·글자·신호 표시 없음.
 * 라이선스: layout.attributionLogo 켠 채(tradingview.com 링크 포함, D85). */
import { useEffect, useRef, useState } from "react";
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
  type LineWidth,
  type MouseEventParams,
  type Time,
} from "lightweight-charts";
import type { Candle } from "../api";
import { formatCount, formatNum } from "../format";
import type { Series } from "./indicators";
import type { ChartType } from "./stockText";
import type { Toggles } from "./toggles";

export interface ChartLines {
  ma: { key: "ma5" | "ma20" | "ma60" | "ma120"; color: string; values: Series }[];
  bb: { upper: Series; mid: Series; lower: Series };
  rsi: Series;
  macd: { macd: Series; signal: Series; hist: Series };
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
  /** 올려 보기: 그 봉 순번, 손을 떼면 null */
  onHover: (index: number | null) => void;
  label: string;
}

const MOBILE = "(max-width: 767px)";
const THIN = 1.5 as LineWidth; // 지표 선 1.5px (타입은 정수만 적혀 있지만 그리기는 실수 폭을 받는다)

function useMobile(): boolean {
  const [mobile, setMobile] = useState(() => window.matchMedia(MOBILE).matches);
  useEffect(() => {
    const mq = window.matchMedia(MOBILE);
    const on = () => setMobile(mq.matches);
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, []);
  return mobile;
}

/** 시간 축 글자: 연 "2026년", 월 "3월", 일 "17일" */
function tick(time: Time, type: TickMarkType): string {
  let y: number;
  let m: number;
  let d: number;
  if (typeof time === "string") [y, m, d] = time.split("-").map(Number);
  else if (typeof time === "number") {
    const t = new Date(time * 1000);
    [y, m, d] = [t.getUTCFullYear(), t.getUTCMonth() + 1, t.getUTCDate()];
  } else ({ year: y, month: m, day: d } = time);
  if (type === TickMarkType.Year) return `${y}년`;
  if (type === TickMarkType.Month) return `${m}월`;
  return `${d}일`;
}

export default function CandleChart(props: CandleChartProps) {
  const { bars, from, decimals, type, tone, baseline, show, hasVolume, lines, label } = props;
  const boxRef = useRef<HTMLDivElement>(null);
  const hoverRef = useRef(props.onHover);
  hoverRef.current = props.onHover;
  const mobile = useMobile();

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
    const sm = mobile ? "-sm" : "";
    const heights = [px(`--candle-price-h${sm}`)];
    const volumeOn = show.volume && hasVolume;
    if (volumeOn) heights.push(px(`--candle-volume-h${sm}`));
    if (show.rsi) heights.push(px(`--candle-sub-h${sm}`));
    if (show.macd) heights.push(px(`--candle-sub-h${sm}`));
    const sepW = px("--border-w");
    box.style.height = `${heights.reduce((a, b) => a + b, 0) + sepW * (heights.length - 1) + px("--candle-axis-h")}px`;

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
        tickMarkFormatter: tick,
      },
      crosshair: {
        mode: CrosshairMode.Normal,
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
    const time = (i: number) => bars[i][0] as Time;
    const points = (s: Series) =>
      s.flatMap((v, i) => (v === null || i < from ? [] : [{ time: time(i), value: v }]));

    // 가격 칸
    if (type === "candle") {
      const s = chart.addSeries(CandlestickSeries, { priceFormat: priceFmt, priceLineVisible: false, lastValueVisible: true });
      s.setData(shown.map((b) => {
        const color = colorOf(b);
        return { time: b[0] as Time, open: b[1], high: b[2], low: b[3], close: b[4], color, wickColor: color, borderColor: color };
      }));
    } else {
      const color = tone === "up" ? c.up : tone === "down" ? c.down : c.flat;
      const s = chart.addSeries(LineSeries, {
        color,
        lineWidth: 2,
        priceFormat: priceFmt,
        priceLineVisible: false,
        lastValueVisible: true,
        pointMarkersVisible: shown.length === 1,
      });
      s.setData(shown.map((b) => ({ time: b[0] as Time, value: b[4] })));
      s.createPriceLine({ price: baseline, color: c.line, lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: false, title: "" });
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
      s.setData(shown.map((b) => (b[5] === null ? { time: b[0] as Time } : { time: b[0] as Time, value: b[5], color: colorOf(b) })));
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
    const fit = () => chart.timeScale().setVisibleLogicalRange({ from: -pad, to: last - from + pad });
    fit();
    chart.timeScale().subscribeSizeChange(fit);

    const clamp = (logical: number) => Math.min(last, Math.max(from, Math.round(logical) + from));
    const onMove = (param: MouseEventParams<Time>) => {
      if (!param.point || param.logical === undefined || param.logical < -0.5 || param.logical > last - from + 0.5) {
        hoverRef.current(null);
        return;
      }
      hoverRef.current(clamp(param.logical));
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
      hoverRef.current(i);
    };
    const onPointerEnd = (e: PointerEvent) => {
      if (e.pointerType !== "touch") return;
      chart.clearCrosshairPosition();
      hoverRef.current(null);
    };
    box.addEventListener("pointerdown", onPointer);
    box.addEventListener("pointermove", onPointer);
    box.addEventListener("pointerup", onPointerEnd);
    box.addEventListener("pointercancel", onPointerEnd);
    box.addEventListener("pointerleave", onPointerEnd);

    return () => {
      box.removeEventListener("pointerdown", onPointer);
      box.removeEventListener("pointermove", onPointer);
      box.removeEventListener("pointerup", onPointerEnd);
      box.removeEventListener("pointercancel", onPointerEnd);
      box.removeEventListener("pointerleave", onPointerEnd);
      chart.unsubscribeCrosshairMove(onMove);
      chart.remove();
      hoverRef.current(null);
    };
  }, [bars, from, decimals, type, tone, baseline, show, hasVolume, lines, mobile]);

  return <div ref={boxRef} className="stock-candle" role="img" aria-label={label} />;
}
