/** 차트 툴바 (S9a.design 1절): 기간 / 봉 / 차트 모양 / 지표 버튼, 그 아래 지표 줄(열었을 때).
 * 기간·봉·모양은 주소 상태, 지표 켜기는 화면 상태. 안 되는 봉 조합은 흐린 버튼(disabled). */
import { useState } from "react";
import type { ChartInterval, ChartRange } from "../api";
import { MA_PERIODS } from "./indicators";
import { allowed, INTERVALS, RANGES, TEXT, TYPES, type ChartType } from "./stockText";
import type { Toggles } from "./toggles";

interface ChartToolbarProps {
  range: ChartRange;
  interval: ChartInterval;
  type: ChartType;
  show: Toggles;
  hasVolume: boolean;
  onRange: (r: ChartRange) => void;
  onInterval: (i: ChartInterval) => void;
  onType: (t: ChartType) => void;
  onToggle: (key: keyof Toggles) => void;
}

function Btn(props: { on: boolean; disabled?: boolean; label?: string; onClick: () => void; children: string }) {
  return (
    <button
      type="button"
      className={props.on ? "stock-range is-on" : "stock-range"}
      aria-pressed={props.on}
      aria-label={props.label}
      disabled={props.disabled}
      onClick={props.onClick}
    >
      {props.children}
    </button>
  );
}

export default function ChartToolbar(p: ChartToolbarProps) {
  const [open, setOpen] = useState(false);
  return (
    <div className="stock-toolbar-wrap">
      <div className="stock-toolbar">
        <div className="stock-ranges" role="group" aria-label={TEXT.rangeGroup}>
          {RANGES.map((r) => (
            <Btn key={r.value} on={r.value === p.range} onClick={() => p.onRange(r.value)}>
              {r.label}
            </Btn>
          ))}
        </div>
        <div className="stock-toolbar-right">
          <div className="stock-toolbar-scroll">
            <div className="stock-btn-group" role="group" aria-label={TEXT.intervalGroup}>
              {INTERVALS.map((i) => (
                <Btn
                  key={i.value}
                  on={i.value === p.interval}
                  disabled={!allowed(p.range, i.value)}
                  onClick={() => p.onInterval(i.value)}
                >
                  {i.label}
                </Btn>
              ))}
            </div>
            <div className="stock-btn-group" role="group" aria-label={TEXT.typeGroup}>
              {TYPES.map((t) => (
                <Btn key={t.value} on={t.value === p.type} onClick={() => p.onType(t.value)}>
                  {t.label}
                </Btn>
              ))}
            </div>
          </div>
          <button
            type="button"
            className={open ? "stock-range stock-ind-button is-on" : "stock-range stock-ind-button"}
            aria-expanded={open}
            onClick={() => setOpen((o) => !o)}
          >
            {TEXT.indicatorButton}
          </button>
        </div>
      </div>
      {open && (
        <div className="stock-ind-row" role="group" aria-label={TEXT.indicatorGroup}>
          <span className="stock-ind-ma">
            <span className="stock-ind-name">{TEXT.ma}</span>
            {MA_PERIODS.map((n) => {
              const key = `ma${n}` as keyof Toggles;
              return (
                <Btn key={n} on={p.show[key]} label={TEXT.maAria(n)} onClick={() => p.onToggle(key)}>
                  {String(n)}
                </Btn>
              );
            })}
          </span>
          <Btn on={p.show.bb} onClick={() => p.onToggle("bb")}>
            {TEXT.bollinger}
          </Btn>
          {p.hasVolume && (
            <Btn on={p.show.volume} onClick={() => p.onToggle("volume")}>
              {TEXT.volume}
            </Btn>
          )}
          <Btn on={p.show.rsi} onClick={() => p.onToggle("rsi")}>
            {TEXT.rsi}
          </Btn>
          <Btn on={p.show.macd} onClick={() => p.onToggle("macd")}>
            {TEXT.macd}
          </Btn>
        </div>
      )}
    </div>
  );
}
