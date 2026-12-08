/** 종목·지수 상세 1280 이상 머리 한 줄 (S10c.design 1·4절, S11.design 1절).
 * 왼쪽: 이름(h1 20) + 코드·시장 + 배지 / 가격 28 + 전날 대비 / 4줄(장 상태 + 기준 시각, 키 없음이면 종가 문장).
 * 오른쪽: ① 1일·52주 범위 막대 ② 시가·거래량 ③ 거래대금·시가총액. 머리 아래 종목 정보 줄(below).
 * 1280 이상에선 시세 표를 따로 두지 않는다: 고가·저가·52주 값은 막대 끝, 발행주식수는 종목 정보 줄. 값이 없는 줄은 없음. */
import type { ReactElement, ReactNode } from "react";
import Tooltip from "../components/Tooltip";
import { formatCount, formatDate, formatEok, formatNum } from "../format";
import type { Money } from "./money";
import { ChangeLine } from "./QuoteBody";
import RangeBar from "./RangeBar";
import { TEXT } from "./stockText";
import type { QuoteData } from "./useQuoteScreen";

interface StockHeadProps {
  h1: ReactElement;
  data: QuoteData;
  money: Money;
  /** 종목만: "005930 코스피" */
  codeLine?: ReactNode;
  /** 국내 종목만 거래대금 칸 */
  showAmount?: boolean;
  /** 시가총액 글자(발행주식수 × 지금 가격). 없으면 칸 없음 */
  cap?: string | null;
  /** 이름 줄 끝 배지 */
  badges?: ReactNode;
  /** 4줄. 없으면 S10c 종가 문장 */
  line4?: ReactNode;
  /** 머리 아래 종목 정보 줄 */
  below?: ReactNode;
}

type Num = { label: string; value: string; tip?: string };

function Group({ rows }: { rows: Num[] }) {
  if (rows.length === 0) return null;
  return (
    <dl className="head-group">
      {rows.map((r) => (
        <div key={r.label} className="head-num">
          <dt>{r.label}</dt>
          <dd>
            {r.tip ? (
              <Tooltip text={r.tip}>
                <span tabIndex={0}>{r.value}</span>
              </Tooltip>
            ) : (
              r.value
            )}
          </dd>
        </div>
      ))}
    </dl>
  );
}

export default function StockHead({ h1, data, money, codeLine, showAmount = false, cap = null, badges, line4, below }: StockHeadProps) {
  const { last, w52, decimals } = data;
  const n = (v: number) => formatNum(v, decimals);
  const middle: Num[] = [{ label: TEXT.open, value: n(last.open) }];
  if (last.volume !== null) middle.push({ label: TEXT.volume, value: formatCount(last.volume) });
  const right: Num[] = [];
  if (showAmount && data.amount) right.push({ label: TEXT.amount, value: formatEok(data.amount.value) });
  if (cap) right.push({ label: TEXT.marketCap, value: cap });
  return (
    <div className="head-wrap">
    <div className="head-wide">
      <div className="head-left">
        <div className="head-title">
          {h1}
          {codeLine}
          {badges}
        </div>
        <p className="agent-big head-price">{money.price(last.close)}</p>
        <ChangeLine data={data} money={money} />
        <p className="stock-date">{line4 ?? TEXT.closeOn(formatDate(last.date, true))}</p>
      </div>
      <div className="head-right">
        <div className="head-group head-ranges">
          <RangeBar
            label={TEXT.range1d}
            low={last.low}
            high={last.high}
            value={last.close}
            format={n}
            sr={TEXT.srRange1d(money.price(last.low), money.price(last.high))}
          />
          <RangeBar
            label={TEXT.range52w}
            low={w52.low.price}
            high={w52.high.price}
            value={last.close}
            format={n}
            lowTip={formatDate(w52.low.date, true)}
            highTip={formatDate(w52.high.date, true)}
            sr={TEXT.srRange52w(money.price(w52.low.price), money.price(w52.high.price))}
          />
        </div>
        <Group rows={middle} />
        <Group rows={right} />
      </div>
    </div>
    {below}
    </div>
  );
}
