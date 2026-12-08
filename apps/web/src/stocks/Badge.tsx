/** 머리 배지 (S11.design 0·1절): 유형(중립 --bg-sub)과 거래소 지정 사항·거래정지(--warn 글자 + --warn-bg 바탕) 두 모양.
 * 순서 유형 → 거래정지 → 지정 사항(+ 기간). 일반 주식, 지정 사항 없음이면 아무것도 없음. 영어 코드는 안 보임. */
import type { Notice, StockInfo } from "../api";
import { formatDate } from "../format";
import { TEXT } from "./stockText";

export function Badge({ tone, children }: { tone: "kind" | "warn"; children: string }) {
  return <span className={tone === "warn" ? "badge badge--warn" : "badge"}>{children}</span>;
}

/** 유형 배지 글자: "ETF 2배", "ETN −1배", "리츠". 일반 주식·모름이면 null */
export function kindText(info: StockInfo): string | null {
  const name = TEXT.kind[info.kind];
  if (!name) return null;
  const lev = info.leverage;
  if ((info.kind === "etf" || info.kind === "etn") && lev !== null && lev !== 1) return `${name} ${TEXT.leverage(lev)}`;
  return name;
}

/** 기간: 올해가 아니면 연도 붙임. 끝이 없으면 "부터" */
function periodText(n: Notice, year: string): string | null {
  if (!n.start) return null;
  const day = (iso: string) => formatDate(iso, iso.slice(0, 4) !== year);
  return n.end ? TEXT.period(day(n.start), day(n.end)) : TEXT.since(day(n.start));
}

export default function Badges({ info, className }: { info: StockInfo; className?: string }) {
  const kind = kindText(info);
  const notices = info.notices ?? [];
  if (!kind && !info.suspended && notices.length === 0) return null;
  const year = String(new Date().getFullYear());
  return (
    <span className={className ? `badges ${className}` : "badges"}>
      {kind && <Badge tone="kind">{kind}</Badge>}
      {info.suspended && <Badge tone="warn">{TEXT.suspended}</Badge>}
      {notices.map((n, i) => {
        const name = TEXT.notice[n.code] ?? TEXT.noticeOther;
        const period = periodText(n, year);
        return (
          <span key={`${n.code}-${i}`} className="badge-pair">
            <span aria-hidden="true" className="badge-pair-in">
              <Badge tone="warn">{name}</Badge>
              {period && <span className="badge-period">{period}</span>}
            </span>
            <span className="sim-sr">{period ? `${name}, ${period}` : name}</span>
          </span>
        );
      })}
    </span>
  );
}
