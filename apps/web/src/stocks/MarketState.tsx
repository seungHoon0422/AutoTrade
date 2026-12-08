/** 장 상태 + 기준 시각 한 덩어리 (S11.design 0절): `장 마감  15:30 기준`. 머리 4줄, 시장 줄, 종목 표 위가 같이 쓴다.
 * 라벨: 열린 상태 13/600 ink-900, 닫힌 상태 13 ink-500. 시각: 13 ink-500, 한국 시각, 오늘이 아니면 날짜 붙임. null이면 칸 없음.
 * stale이면 시각이 멈춘 채 올리면 툴팁. 미국 지수는 lastCloseDay로 "지난 종가" + 날짜 툴팁. 움직임·색 번쩍임 없음. */
import Tooltip from "../components/Tooltip";
import type { Session } from "../api";
import { formatDate } from "../format";
import { clock, isOpen, phaseLabel } from "./liveMath";
import { TEXT } from "./stockText";

interface MarketStateProps {
  session?: Session | null;
  /** 값의 시각 ISO. null이면 시각 칸 없음 */
  at?: string | null;
  stale?: boolean;
  /** 미국 지수: "지난 종가"(툴팁 그 날짜 종가예요) */
  lastCloseDay?: string;
  className?: string;
}

/** "15:30" → "15시 30분" (화면 읽기) */
function spoken(time: string): string {
  return time.replace(/(\d{2}):(\d{2})/, (_, h: string, m: string) => `${Number(h)}시 ${Number(m)}분`);
}

export default function MarketState({ session, at, stale = false, lastCloseDay, className }: MarketStateProps) {
  const cls = className ? `mstate ${className}` : "mstate";
  if (lastCloseDay) {
    return (
      <span className={cls}>
        <Tooltip text={TEXT.tipCloseOn(formatDate(lastCloseDay))}>
          <span className="mstate-label" tabIndex={0}>
            <span aria-hidden="true">{TEXT.lastClose}</span>
            <span className="sim-sr">{`${TEXT.lastClose}, ${TEXT.tipCloseOn(formatDate(lastCloseDay))}`}</span>
          </span>
        </Tooltip>
      </span>
    );
  }
  const label = session ? phaseLabel(session.market, session.phase) : null;
  const time = at ? clock(at, Date.now()) : null;
  if (!label && !time) return null;
  const open = isOpen(session);
  const tip = session && session.market === "us" ? TEXT.tipPhase[session.phase] : undefined;
  const labelEl = label && (
    <span className={open ? "mstate-label is-open" : "mstate-label"} aria-hidden="true">
      {label}
    </span>
  );
  const timeEl = time && (
    <span className="mstate-time" aria-hidden="true">
      {TEXT.asOf(time)}
    </span>
  );
  return (
    <span className={cls}>
      {tip ? (
        <Tooltip text={tip}>
          <span tabIndex={0} className="mstate-tip">{labelEl}</span>
        </Tooltip>
      ) : (
        labelEl
      )}
      {timeEl &&
        (stale ? (
          <Tooltip text={TEXT.staleTip(time as string)}>
            <span tabIndex={0} className="mstate-tip">{timeEl}</span>
          </Tooltip>
        ) : (
          timeEl
        ))}
      <span className="sim-sr">{TEXT.srAsOf(label ?? "", time ? spoken(time) : null).replace(/^, /, "")}</span>
    </span>
  );
}
