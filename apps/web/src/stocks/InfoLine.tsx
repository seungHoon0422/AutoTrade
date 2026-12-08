/** 종목 정보 줄 (S11.design 1절, 1280 이상 머리 아래): `종목 정보 ▴  상한가 77,350  하한가 41,650  발행주식수 50억 주  상장일 1975년 6월 11일`.
 * 입문·중급 접힘, 숙련 펼침(바꾼 상태는 이 화면 안에서만). null 항목은 빠지고, 하나도 없으면 줄 자체가 없다.
 * 미국은 상하한가 칸 자체 없음. 1280 미만은 시세 표 줄(QuoteTable)로 들어간다. */
import { useState } from "react";
import type { Experience, StockInfo } from "../api";
import { formatCount, formatDate } from "../format";
import { TEXT } from "./stockText";

export type InfoItem = { key: string; label: string; value: string };

/** 상한가·하한가(국내), 발행주식수, 상장일. price = 그 화면 가격 글자 */
export function infoItems(info: StockInfo, price: (v: number) => string): InfoItem[] {
  const out: InfoItem[] = [];
  if (info.limits) {
    out.push({ key: "upper", label: TEXT.upperLimit, value: price(info.limits.upper) });
    out.push({ key: "lower", label: TEXT.lowerLimit, value: price(info.limits.lower) });
  }
  if (info.shares !== null) out.push({ key: "shares", label: TEXT.shares, value: TEXT.sharesUnit(formatCount(info.shares)) });
  if (info.listed_on) out.push({ key: "listed", label: TEXT.listedOn, value: formatDate(info.listed_on, true) });
  return out;
}

export default function InfoLine({ items, experience }: { items: InfoItem[]; experience: Experience }) {
  const [open, setOpen] = useState(experience === "expert");
  if (items.length === 0) return null;
  return (
    <div className="info-line">
      <button type="button" className="info-toggle" aria-expanded={open} onClick={() => setOpen(!open)}>
        {TEXT.infoToggle}
        <span className="ind-button-chevron" aria-hidden="true" />
      </button>
      {open && (
        <dl className="info-items">
          {items.map((it) => (
            <div key={it.key} className="info-item">
              <dt>{it.label}</dt>
              <dd>{it.value}</dd>
            </div>
          ))}
        </dl>
      )}
    </div>
  );
}
