/** 호가·최근 체결 (S12e.design, D124): 기준 시각 → 호가 표(매도 잔량 | 가격 | 매수 잔량, 매도 위·매수 아래) → 체결 목록.
 * 이 탭이 보일 때만 부른다(탭을 떠나면 화면에서 빠져 폴링도 멈춤). 펼침(숙련, 또는 "더 보기")일 때만 장 열림 5초 폴링.
 * 사실 값만: 잔량 합계·비율·우위 문장 없음, 체결 매수·매도 구분 없음. 누르면 아무 동작 없음(주문 연결 0, D97).
 * 잔량 막대는 매도·매수 같은 회색(신호로 안 읽히게). 가격 색만 전날 종가 기준 상승·하락색. */
import { useCallback, useEffect, useLayoutEffect, useRef, useState, type CSSProperties } from "react";
import { getStockBook, type Experience, type Market } from "../api";
import ErrorLine from "../components/ErrorLine";
import Tooltip from "../components/Tooltip";
import { formatNum } from "../format";
import { kstToday, nextDelayFor } from "./liveMath";
import { bookClock, bookRows, formatQty, kstSec, priceTone } from "./panelMath";
import { TEXT } from "./stockText";
import { usePoll } from "./usePoll";

const BOOK_MS = 5_000;
const FOLDED_LEVELS = 5;

interface OrderBookProps {
  market: Market;
  code: string;
  experience: Experience;
  /** 지금 가격(머리와 같은 값): 같은 가격 단계 표시 */
  price: number | null;
  /** 전날 종가: 가격 색 */
  prevClose: number | null;
  decimals: number;
}

export default function OrderBook({ market, code, experience, price, prevClose, decimals }: OrderBookProps) {
  const [open, setOpen] = useState(experience === "expert");
  const [attempt, setAttempt] = useState(0);
  // 접힘(입문)은 한 번만 부르고, 펼침이면 장 열림 5초마다 (D124)
  const polled = usePoll(
    `${market}/${code}|${open ? "open" : "fold"}|${attempt}`,
    useCallback(() => getStockBook(market, code), [market, code]),
    (p, now) => {
      if (!open || !p || p.state === "not_connected" || p.state === "unsupported") return null;
      return nextDelayFor(p.data?.session ?? null, p.state === "ok" && !!p.data, now, BOOK_MS);
    },
  );
  // "더 보기"로 키가 바뀌어도 새 값이 올 때까지 같은 종목 직전 값 그대로(패널이 비지 않게)
  const last = useRef<{ key: string; v: NonNullable<typeof polled> } | null>(null);
  if (polled) last.current = { key: `${market}/${code}`, v: polled };
  const book = polled ?? (last.current?.key === `${market}/${code}` ? last.current.v : null);
  const boxRef = useRef<HTMLDivElement>(null);
  const centered = useRef(false);
  const d = book?.data ?? null;
  const rows = d ? bookRows(d.asks, d.bids, price, open ? null : FOLDED_LEVELS) : [];

  // 처음 펼쳐 볼 때 매도·매수 경계가 상자 가운데로 (그다음은 사용자가 둔 자리 그대로)
  useLayoutEffect(() => {
    const box = boxRef.current;
    if (!box || centered.current || rows.length === 0) return;
    const first = box.querySelector<HTMLElement>("tr.is-bid");
    if (!first) return;
    box.scrollTop = Math.max(0, first.offsetTop - box.clientHeight / 2);
    centered.current = true;
  });
  useEffect(() => {
    centered.current = false;
  }, [open]);

  if (!book) return <section className="book" aria-busy="true" />;
  if (book.state === "unsupported") return <Status text={TEXT.unsupported} />;
  if (book.state === "not_connected") return <Status text={TEXT.bookNotConnected} />;
  if (!d) {
    return (
      <section className="book">
        <ErrorLine className="book-error" message={TEXT.bookFailed} retryLabel={TEXT.retry} onRetry={() => setAttempt((n) => n + 1)} />
      </section>
    );
  }
  const today = kstToday(Date.now());
  const at = d.at ? bookClock(d.at, today) : null;
  const n = (v: number) => formatNum(v, decimals);
  const asOf = at && <span aria-hidden="true">{TEXT.asOf(at.text)}</span>;
  return (
    <section className="book">
      {at && (
        <p className="book-asof">
          {book.stale ? (
            <Tooltip text={TEXT.staleTip(at.text)}>
              <span tabIndex={0}>{asOf}</span>
            </Tooltip>
          ) : (
            asOf
          )}
        </p>
      )}
      <div ref={boxRef} className={open ? "book-box is-open" : "book-box"}>
        <table className="book-table">
          <caption className="sim-sr">{TEXT.srBook(at ? at.spoken : null)}</caption>
          <thead>
            <tr>
              <th scope="col">{TEXT.bookAsk}</th>
              <th scope="col">{TEXT.bookPrice}</th>
              <th scope="col">{TEXT.bookBid}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => {
              const tone = priceTone(r.price, prevClose);
              const qty = (
                <span className="book-qty">
                  <span className="book-bar" aria-hidden="true" style={{ "--ratio": r.ratio } as CSSProperties} />
                  <span className="book-qty-num">{formatQty(r.volume)}</span>
                </span>
              );
              return (
                <tr key={`${r.side}${r.price}`} className={r.side === "bid" ? "is-bid" : "is-ask"}>
                  <td className="book-ask">{r.side === "ask" && qty}</td>
                  <td className="book-price">
                    <span className={`book-price-num${r.now ? " is-now" : ""}${tone ? ` sim-${tone}` : ""}`}>{n(r.price)}</span>
                    {r.now && <span className="sim-sr"> {TEXT.srNow}</span>}
                  </td>
                  <td className="book-bid">{r.side === "bid" && qty}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {open && d.trades && d.trades.length > 0 && (
        <>
          <h2 className="book-title">{TEXT.bookTrades}</h2>
          <div className="trade-box">
            <table className="trade-table">
              <caption className="sim-sr">{TEXT.tradesCaption}</caption>
              <thead>
                <tr>
                  <th scope="col">{TEXT.bookTime}</th>
                  <th scope="col">{TEXT.bookPrice}</th>
                  <th scope="col">{TEXT.bookQty}</th>
                </tr>
              </thead>
              <tbody>
                {d.trades.map((t, i) => (
                  <tr key={`${t.at}-${i}`}>
                    <td>{kstSec(t.at)?.hms ?? ""}</td>
                    <td>{n(t.price)}</td>
                    <td>{formatQty(t.volume)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
      {experience !== "expert" && (
        <button type="button" className="inv-more" aria-expanded={open} onClick={() => setOpen(!open)}>
          {open ? TEXT.less : TEXT.more}
        </button>
      )}
    </section>
  );
}

function Status({ text }: { text: string }) {
  return (
    <section className="book">
      <p className="inv-status">{text}</p>
    </section>
  );
}
