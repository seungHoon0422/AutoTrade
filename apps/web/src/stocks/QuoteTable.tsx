/** 시세 표 (S9a.design 3절, S11.design 2절): 마지막 날 시가·고가·저가·거래량 | 52주 최고·최저, 시가총액, 종목 정보(상한가·하한가·발행주식수·상장일).
 * 값이 없는 칸은 줄 자체가 없다. 종가와 기준 날짜는 머리가 맡는다.
 * 종목 정보 줄은 입문·중급이면 숨기고 표 끝 "더 보기"(누르면 펼치고 "접기"), 숙련은 펼침. 시가총액은 늘 보임. */
import { useState } from "react";
import { formatCount, formatDate } from "../format";
import type { InfoItem } from "./InfoLine";
import type { Money } from "./money";
import { TEXT } from "./stockText";
import type { QuoteData } from "./useQuoteScreen";

type Row = { label: string; date?: string; value: string };

function Table({ rows, caption }: { rows: Row[]; caption: string }) {
  return (
    <table className="stock-quote-table">
      <caption className="sim-sr">{caption}</caption>
      <tbody>
        {rows.map((r) => (
          <tr key={r.label}>
            <th scope="row">{r.label}</th>
            <td className="stock-quote-date">{r.date ?? ""}</td>
            <td className="stock-quote-value">{r.value}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

interface QuoteTableProps {
  data: QuoteData;
  money: Money;
  /** 시가총액 글자. 없으면 줄 없음 */
  cap?: string | null;
  /** 종목 정보 줄(S11b). 지수·키 없음이면 [] */
  info?: InfoItem[];
}

export default function QuoteTable({ data, money, cap = null, info = [] }: QuoteTableProps) {
  const [more, setMore] = useState(data.experience === "expert");
  const { last, w52 } = data;
  const left: Row[] = [
    { label: TEXT.open, value: money.price(last.open) },
    { label: TEXT.high, value: money.price(last.high) },
    { label: TEXT.low, value: money.price(last.low) },
  ];
  if (last.volume !== null) left.push({ label: TEXT.volume, value: formatCount(last.volume) });
  const right: Row[] = [
    { label: TEXT.w52High, date: formatDate(w52.high.date, true), value: money.price(w52.high.price) },
    { label: TEXT.w52Low, date: formatDate(w52.low.date, true), value: money.price(w52.low.price) },
  ];
  if (cap) right.push({ label: TEXT.marketCap, value: cap });
  // 종목 정보가 없으면(키 없음) 목록 값 발행주식수 한 줄(S9a 그대로)
  const extra: Row[] = info.length
    ? info.map((it) => ({ label: it.label, value: it.value }))
    : data.shares != null
      ? [{ label: TEXT.shares, value: TEXT.sharesUnit(formatCount(data.shares)) }]
      : [];
  const foldable = info.length > 0 && data.experience !== "expert";
  if (!foldable || more) right.push(...extra);
  const caption = TEXT.quoteCaption(formatDate(last.date, true));
  return (
    <section className="stock-quote">
      <Table rows={left} caption={caption} />
      <Table rows={right} caption={caption} />
      {foldable && (
        <button type="button" className="quote-more" aria-expanded={more} onClick={() => setMore(!more)}>
          {more ? TEXT.less : TEXT.more}
        </button>
      )}
    </section>
  );
}
