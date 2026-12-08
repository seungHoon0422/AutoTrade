/** 차트 툴바 (S9a.design 1절, S10a.design 1절): 기간 / 봉 / 차트 모양 / 지표 버튼(→ 펼침 메뉴).
 * 기간·봉·모양은 주소 상태, 지표 켜기는 화면 상태. 안 되는 봉은 흐린 버튼(aria-disabled: 포커스·툴팁은 됨, 눌러도 그대로).
 * 툴팁은 봉·차트형·지표 버튼과 메뉴 줄에만. 기간 버튼은 글자가 곧 뜻이라 없음. */
import { useState, type ButtonHTMLAttributes } from "react";
import type { ChartInterval, ChartRange } from "../api";
import Tooltip from "../components/Tooltip";
import IndicatorMenu from "./IndicatorMenu";
import { allowed, INTERVALS, RANGES, TEXT, TYPES, type ChartType } from "./stockText";
import type { Toggles } from "./toggles";

interface ChartToolbarProps {
  range: ChartRange;
  interval: ChartInterval;
  type: ChartType;
  show: Toggles;
  /** 지금 그리는 지표(1일이면 볼린저·RSI·MACD 쉼) */
  drawn: Toggles;
  /** 1일(분봉): 봉 버튼 셋 다 흐림, 지표 일부 흐림 */
  minute: boolean;
  hasVolume: boolean;
  onRange: (r: ChartRange) => void;
  onInterval: (i: ChartInterval) => void;
  onType: (t: ChartType) => void;
  onToggle: (key: keyof Toggles) => void;
}

/** 툴바 버튼. 나머지 속성(툴팁 이벤트, aria-describedby)은 button에 그대로 */
function Btn({ on, dim, onClick, children, ...rest }: { on: boolean; dim?: boolean; onClick: () => void; children: string } & Omit<
  ButtonHTMLAttributes<HTMLButtonElement>,
  "onClick" | "children"
>) {
  return (
    <button
      {...rest}
      type="button"
      className={on ? "stock-range is-on" : "stock-range"}
      aria-pressed={on}
      aria-disabled={dim || undefined}
      onClick={onClick}
    >
      {children}
    </button>
  );
}

export default function ChartToolbar(p: ChartToolbarProps) {
  const [open, setOpen] = useState(false);
  // 기간·봉·차트형을 바꾸면 메뉴는 닫힘(켠 상태 유지)
  const pick = <T,>(fn: (v: T) => void) => (v: T) => {
    setOpen(false);
    fn(v);
  };
  const onRange = pick(p.onRange);
  const onInterval = pick(p.onInterval);
  const onType = pick(p.onType);
  return (
    <div className="stock-toolbar-wrap">
      <div className="stock-toolbar">
        <div className="stock-ranges" role="group" aria-label={TEXT.rangeGroup}>
          {RANGES.map((r) => (
            <Btn key={r.value} on={r.value === p.range} onClick={() => onRange(r.value)}>
              {r.label}
            </Btn>
          ))}
        </div>
        <div className="stock-toolbar-right">
          <div className="stock-toolbar-scroll">
            <div className="stock-btn-group" role="group" aria-label={TEXT.intervalGroup}>
              {INTERVALS.map((i) => {
                const dim = p.minute || !allowed(p.range, i.value);
                const tip = p.minute ? TEXT.tipIntervalMinute : dim ? TEXT.tipIntervalOff[i.value] : TEXT.tipInterval[i.value];
                return (
                  <Tooltip key={i.value} text={tip} tapOnMobile={dim}>
                    <Btn on={!p.minute && i.value === p.interval} dim={dim} onClick={dim ? () => {} : () => onInterval(i.value)}>
                      {i.label}
                    </Btn>
                  </Tooltip>
                );
              })}
            </div>
            <div className="stock-btn-group" role="group" aria-label={TEXT.typeGroup}>
              {TYPES.map((t) => (
                <Tooltip key={t.value} text={TEXT.tipType[t.value]}>
                  <Btn on={t.value === p.type} onClick={() => onType(t.value)}>
                    {t.label}
                  </Btn>
                </Tooltip>
              ))}
            </div>
          </div>
          <IndicatorMenu show={p.show} drawn={p.drawn} minute={p.minute} hasVolume={p.hasVolume} open={open} setOpen={setOpen} onToggle={p.onToggle} />
        </div>
      </div>
    </div>
  );
}
