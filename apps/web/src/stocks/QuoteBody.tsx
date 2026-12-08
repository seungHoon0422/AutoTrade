/** 종목·지수 화면의 숫자 부분 (S9a·S9b): 머리 → 툴바·범례·차트 → 시세 표 → (관계 줄) → 일별 시세. */
import type { ReactNode } from "react";
import { formatAbsPct, formatDate, formatSignedPct } from "../format";
import DailyTable from "./DailyTable";
import type { Money } from "./money";
import QuoteTable from "./QuoteTable";
import StockChart from "./StockChart";
import { TEXT } from "./stockText";
import type { QuoteData, QuoteScreen } from "./useQuoteScreen";

interface QuoteBodyProps {
  data: QuoteData;
  money: Money;
  q: QuoteScreen;
  /** 종목만: 관계 줄 */
  relation?: ReactNode;
}

export default function QuoteBody({ data, money, q, relation }: QuoteBodyProps) {
  return (
    <>
      <QuoteHead data={data} money={money} />
      <StockChart
        money={money}
        decimals={data.decimals}
        chart={data.chart}
        range={q.range}
        interval={q.interval}
        type={q.type}
        show={q.show}
        onRange={q.pickRange}
        onInterval={q.pickInterval}
        onType={q.pickType}
        onToggle={q.toggle}
        error={q.chartError}
        onRetry={q.retry}
        retrying={q.retrying}
      />
      <QuoteTable data={data} money={money} />
      {relation}
      <DailyTable decimals={data.decimals} days={data.days} open={q.dailyOpen} onToggle={q.toggleDaily} />
    </>
  );
}

/** 큰 값 → 직전 봉보다 → 날짜 */
function QuoteHead({ data, money }: { data: QuoteData; money: Money }) {
  const { last, prev, change, change_pct: pct } = data;
  let changeLine = null;
  if (prev && change !== null && pct !== null) {
    const day = formatDate(prev.date);
    if (change === 0) {
      changeLine = <p className="stock-change agent-muted">{TEXT.same(day)}</p>;
    } else {
      const up = change > 0;
      changeLine = (
        <p className="stock-change">
          <span className="stock-change-visible" aria-hidden="true">
            <span className="sim-nowrap stock-muted">{TEXT.than(day)}</span>
            <span className={`sim-nowrap stock-num ${up ? "sim-up" : "sim-down"}`}>
              {money.signed(change)} ({formatSignedPct(pct)})
            </span>
          </span>
          <span className="sim-sr">{TEXT.srChange(day, money.price(Math.abs(change)), formatAbsPct(pct), up)}</span>
        </p>
      );
    }
  }
  return (
    <>
      <p className="agent-big stock-price">{money.price(last.close)}</p>
      {changeLine}
      <p className="stock-date">{TEXT.closeOn(formatDate(last.date, true))}</p>
    </>
  );
}
