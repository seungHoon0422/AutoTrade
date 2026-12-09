/** 섹터 탭 (S12g.design): 섹터 경로 줄(여러 개면 줄마다, 누르면 그 경로 목록) → 같은 섹터 종목 표(종목 | 현재가 | 시가총액).
 * 목록은 응답 순서(시가총액 큰 순) 그대로, 순번·등락률·순위 말 없음. 지금 종목은 바탕 --bg-sub + 이름 600, 링크 아님,
 * 몸통 스크롤 밖이면 상자 바닥에 붙어 늘 보임. 다른 종목 줄을 누르면 그 종목 상세(섹터 탭 유지).
 * 입문: 경로 줄만 + "더 보기". 펼치면(숙련) 목록 + 현재가 60초(장 열림, 탭이 보일 때만). 미국 금액 단위는 응답 통화 그대로. */
import { useCallback, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { getStockSectors, type Experience, type Market, type Panel, type Sectors, type Session } from "../api";
import { MOBILE, useMedia } from "../components/useMedia";
import { formatEok, formatNum } from "../format";
import { clock, nextDelayFor } from "./liveMath";
import { panelSearch } from "./PanelTabs";
import { TEXT } from "./stockText";
import { usePoll } from "./usePoll";

const PRICE_MS = 60_000;

interface SectorPanelProps {
  market: Market;
  code: string;
  experience: Experience;
  /** 상세가 먼저 받은 섹터 패널(가격 없음): 탭을 보일지 정할 때 같이 씀 */
  base: Panel<Sectors> | null;
  /** 장 상태(머리 지금 값): 가격 폴링 간격 */
  session: Session | null;
}

export default function SectorPanel({ market, code, experience, base, session }: SectorPanelProps) {
  const mobile = useMedia(MOBILE);
  const navigate = useNavigate();
  const [open, setOpen] = useState(experience === "expert");
  const [picked, setPicked] = useState(0);
  const priced = usePoll(
    open ? `${market}/${code}|prices` : null,
    useCallback(() => getStockSectors(market, code, true), [market, code]),
    (p, now) => (p && p.state === "ok" ? nextDelayFor(session, true, now, PRICE_MS) : null),
  );
  const p = (open && priced?.data ? priced : null) ?? base;
  if (!p) return <section className="sector" aria-busy="true" />;
  if (p.state === "unsupported") return <Status text={TEXT.unsupported} />;
  if (p.state === "not_connected") return <Status text={TEXT.sectorNotConnected} />;
  if (!p.data) return <Status text={TEXT.sectorFailed} />;
  const { groups, decimals } = p.data;
  if (groups.length === 0) return null;
  const g = groups[Math.min(picked, groups.length - 1)];
  const priceAt = p.data.price_at ? clock(p.data.price_at, Date.now()) : null;
  const priceHead = market === "us" ? TEXT.sectorUnit(TEXT.sectorPrice, p.data.price_currency) : TEXT.sectorPrice;
  const capCurrency = g.rows.find((r) => r.cap_currency)?.cap_currency ?? null;
  const capHead = market === "us" ? TEXT.sectorUnit(TEXT.sectorCap, capCurrency) : TEXT.sectorCap;
  const href = (c: string) => ({ pathname: `/stocks/${market}/${encodeURIComponent(c)}`, search: panelSearch("", "sector") });

  return (
    <section className="sector">
      <div className="sector-paths" role={groups.length > 1 ? "group" : undefined} aria-label={TEXT.sectorPaths}>
        {groups.map((x, i) => {
          const text = (
            <>
              {x.path.map((s, j) => (
                <span key={s.id} className={j === x.path.length - 1 ? "sector-leaf" : undefined}>
                  {j > 0 && " › "}
                  {s.name}
                </span>
              ))}
            </>
          );
          return groups.length > 1 ? (
            <button
              key={x.path[x.path.length - 1].id}
              type="button"
              className={i === picked ? "sector-path is-on" : "sector-path"}
              aria-pressed={i === picked}
              onClick={() => setPicked(i)}
            >
              {text}
            </button>
          ) : (
            <p key={x.path[x.path.length - 1].id} className="sector-path is-on">
              {text}
            </p>
          );
        })}
      </div>
      {open && (
        <>
          {priceAt && <p className="sector-asof">{TEXT.asOf(priceAt)}</p>}
          <div className="sector-box">
            <table className="sector-table">
              <caption className="sim-sr">{TEXT.sectorCaption(g.path[g.path.length - 1].name)}</caption>
              <thead>
                <tr>
                  <th scope="col">{TEXT.sectorStock}</th>
                  <th scope="col">{priceHead}</th>
                  <th scope="col">{capHead}</th>
                </tr>
              </thead>
              <tbody>
                {g.rows.map((r) => {
                  const link = r.listed && !r.me;
                  return (
                    <tr
                      key={r.code}
                      className={r.me ? "is-me" : link ? "is-link" : undefined}
                      onClick={link ? () => navigate(href(r.code)) : undefined}
                    >
                      <th scope="row">
                        {link ? (
                          <Link to={href(r.code)} onClick={(e) => e.stopPropagation()}>
                            {r.name}
                          </Link>
                        ) : (
                          <span>{r.name}</span>
                        )}
                        {!mobile && <span className="sector-code"> {r.code}</span>}
                      </th>
                      <td>{r.price === null ? "-" : formatNum(r.price, decimals)}</td>
                      <td>{r.market_cap === null ? "-" : formatEok(r.market_cap)}</td>
                    </tr>
                  );
                })}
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
    <section className="sector">
      <p className="inv-status">{text}</p>
    </section>
  );
}
