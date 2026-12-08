/** 시세 표 (S9a.design 3절): 마지막 날 시가·고가·저가·거래량 | 52주 최고·최저, (국내) 시가총액·상장주식수.
 * 값이 없는 칸은 줄 자체가 없다. 종가와 기준 날짜는 머리가 맡는다. */
import { formatCap, formatCount, formatDate } from "../format";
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

export default function QuoteTable({ data, money }: { data: QuoteData; money: Money }) {
  const { last, w52 } = data;
  const shares = data.shares ?? null;
  const cap = data.market_cap ?? null;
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
  if (shares !== null && cap !== null) {
    right.push({ label: TEXT.marketCap, value: formatCap(cap) });
    right.push({ label: TEXT.shares, value: TEXT.sharesUnit(formatCount(shares)) });
  }
  const caption = TEXT.quoteCaption(formatDate(last.date, true));
  return (
    <section className="stock-quote">
      <Table rows={left} caption={caption} />
      <Table rows={right} caption={caption} />
    </section>
  );
}
