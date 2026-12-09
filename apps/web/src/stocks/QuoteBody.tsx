/** 종목·지수 화면의 숫자 부분 (S9a·S9b·S10c·S11).
 * 1280 미만: 머리(가격·전날 대비·4줄) → 툴바·차트 → 시세 표 → (관계 줄) → 일별 시세(펼치기) → 투자자별 매매.
 * 1280 이상: 머리는 StockHead(Page h1 자리) → [차트 열 | 오른쪽 패널(관계 줄 + 일별 시세 + 투자자별 매매)]. 시세 표 없음.
 * 종목(S12e~g): panel(탭 4개: 일별 시세·호가·동향·섹터)이 일별 시세·투자자별 매매 자리를 대신한다. 1280 미만은 시세 표 아래.
 * 폭이 1280을 넘나들어도 StockChart는 같은 자리에 남아 새로 만들지 않는다(옵션·메뉴 상태 유지, 높이만 바뀜). */
import type { ReactNode } from "react";
import type { InfoItem } from "./InfoLine";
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
  /** 1280 이상 넓은 배치 */
  wide: boolean;
  /** 머리 4줄(장 상태 + 기준 시각). 없으면 종가 문장 */
  line4?: ReactNode;
  /** 시세 표 시가총액 글자. 없으면 줄 없음 */
  cap?: string | null;
  /** 시세 표에 더할 종목 정보 줄(1280 미만) */
  info?: InfoItem[];
  /** 투자자별 매매(종목만) */
  investors?: ReactNode;
  /** 오늘 진행 중인 봉의 날짜(장 중 표시). 없으면 null */
  liveDay?: string | null;
  /** 종목만(S12e~g): 패널 탭 + 고른 탭 내용. 있으면 일별 시세·투자자별 매매 대신 */
  panel?: ReactNode;
}

export default function QuoteBody({ data, money, q, relation, wide, line4, cap = null, info = [], investors, liveDay = null, panel }: QuoteBodyProps) {
  return (
    <>
      {!wide && <QuoteHead data={data} money={money} line4={line4} />}
      <div className={wide ? "quote-grid is-wide" : "quote-grid"}>
        <div className="quote-main">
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
            wide={wide}
            liveDay={liveDay}
          />
          {!wide && <QuoteTable data={data} money={money} cap={cap} info={info} />}
          {!wide && relation}
          {!wide && panel}
          {!wide && !panel && <DailyTable decimals={data.decimals} days={data.days} open={q.dailyOpen} onToggle={q.toggleDaily} liveDay={liveDay} />}
          {!wide && !panel && investors}
        </div>
        {wide && (
          <aside className="quote-panel">
            <div className="quote-panel-inner">
              {relation}
              {panel ?? (
                <>
                  <DailyTable decimals={data.decimals} days={data.days} open onToggle={q.toggleDaily} panel liveDay={liveDay} />
                  {investors}
                </>
              )}
            </div>
          </aside>
        )}
      </div>
    </>
  );
}

/** "{M월 D일}보다 {±가격} ({±%})" 한 줄. 0이면 "{M월 D일}과 같아요". 직전 봉 없으면 없음 */
export function ChangeLine({ data, money }: { data: QuoteData; money: Money }) {
  const { prev, change, change_pct: pct } = data;
  if (!prev || change === null || pct === null) return null;
  const day = formatDate(prev.date);
  if (change === 0) return <p className="stock-change agent-muted">{TEXT.same(day)}</p>;
  const up = change > 0;
  return (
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

/** 큰 값 → 직전 봉보다 → 4줄(장 상태 + 기준 시각, 없으면 종가 문장) (1280 미만) */
function QuoteHead({ data, money, line4 }: { data: QuoteData; money: Money; line4?: ReactNode }) {
  return (
    <>
      <p className="agent-big stock-price">{money.price(data.last.close)}</p>
      <ChangeLine data={data} money={money} />
      <p className="stock-date">{line4 ?? TEXT.closeOn(formatDate(data.last.date, true))}</p>
    </>
  );
}
