/** 동향 탭 (S12f.design): 칩 줄 [투자자 | 프로그램 | 공매도 | 신용 | 대차] → 고른 칩 하나만.
 * 투자자 = S11g InvestorPanel 그대로(제목 줄만 칩이 대신). 나머지 4개 = 최근 20일 FlowTable(1시간 폴링, 탭이 보일 때만).
 * 입문: 날짜 줄 + 가장 최근 1행을 라벨·값 한 줄 + "더 보기". 숙련: 표 펼침(프로그램은 7열).
 * 0건 칩은 없음, 다 없으면 "안 줘요". 미국은 칩 없이 "안 줘요" 한 줄. 상승·하락색·해석 말·합계 없음. */
import { useCallback, useState } from "react";
import {
  getStockActivity,
  getStockInvestors,
  type Activity,
  type CreditRow,
  type Experience,
  type FlowRowBase,
  type LendingRow,
  type Market,
  type Panel,
  type ProgramRow,
  type ShortRow,
} from "../api";
import { MOBILE, useMedia } from "../components/useMedia";
import FlowTable, { FlowDate, FlowValue, type FlowCol } from "./FlowTable";
import InvestorPanel from "./InvestorPanel";
import { TEXT } from "./stockText";
import { usePoll } from "./usePoll";

const FLOW_MS = 3600_000;

type Chip = "investor" | "program" | "short" | "credit" | "lending";
type Kind = Exclude<Chip, "investor">;

const CHIP_LABEL: Record<Chip, string> = {
  investor: TEXT.chipInvestor,
  program: TEXT.chipProgram,
  short: TEXT.chipShort,
  credit: TEXT.chipCredit,
  lending: TEXT.chipLending,
};

const PROGRAM_SHORT: FlowCol<ProgramRow>[] = [
  { label: TEXT.arbNet, kind: "net", value: (r) => r.arb_net, width: "wide" },
  { label: TEXT.nonNet, kind: "net", value: (r) => r.non_net, width: "wide" },
];
const PROGRAM_FULL: FlowCol<ProgramRow>[] = [
  ...PROGRAM_SHORT,
  { label: TEXT.arbBuy, kind: "shares", value: (r) => r.arb_buy, width: "mid" },
  { label: TEXT.arbSell, kind: "shares", value: (r) => r.arb_sell, width: "mid" },
  { label: TEXT.nonBuy, kind: "shares", value: (r) => r.non_buy, width: "mid" },
  { label: TEXT.nonSell, kind: "shares", value: (r) => r.non_sell, width: "mid" },
];
const SHORT: FlowCol<ShortRow>[] = [
  { label: TEXT.shortVolume, kind: "shares", value: (r) => r.volume, width: "mid" },
  { label: TEXT.shortAmount, kind: "won", value: (r) => r.amount, width: "mid" },
  { label: TEXT.shortRate, kind: "rate", value: (r) => r.volume_rate, width: "rate" },
];
const CREDIT: FlowCol<CreditRow>[] = [
  { label: TEXT.marginBalance, kind: "shares", value: (r) => r.margin?.balance ?? null, width: "mid" },
  { label: TEXT.loanBalance, kind: "shares", value: (r) => r.stock_loan?.balance ?? null, width: "mid" },
  { label: TEXT.balanceRate, kind: "rate", value: (r) => r.margin?.balance_rate ?? null, width: "rate" },
  { label: TEXT.supplyRate, kind: "rate", value: (r) => r.margin?.supply_rate ?? null, width: "rate" },
];
const LENDING: FlowCol<LendingRow>[] = [
  { label: TEXT.lendExecuted, kind: "shares", value: (r) => r.executed, width: "num" },
  { label: TEXT.lendRepaid, kind: "shares", value: (r) => r.repaid, width: "num" },
  { label: TEXT.lendBalance, kind: "shares", value: (r) => r.balance, width: "num" },
  { label: TEXT.lendAmount, kind: "won", value: (r) => r.balance_amount, width: "num" },
];

interface FlowPanelProps {
  market: Market;
  code: string;
  experience: Experience;
}

export default function FlowPanel({ market, code, experience }: FlowPanelProps) {
  const mobile = useMedia(MOBILE);
  const key = `${market}/${code}`;
  const hourly = (p: { state: string } | null) => (p && p.state === "ok" ? FLOW_MS : null);
  const investors = usePoll(key, useCallback(() => getStockInvestors(market, code), [market, code]), hourly);
  const activity = usePoll<Activity | null>(
    key,
    useCallback(() => getStockActivity(market, code), [market, code]),
    (a) => (a && Object.values(a).some((p) => p.state === "ok") ? FLOW_MS : null),
  );
  const [picked, setPicked] = useState<Chip | null>(null);
  const [open, setOpen] = useState(experience === "expert");

  if (!investors && !activity) return <section className="flow" aria-busy="true" />;
  const panels: Panel<unknown>[] = [...(investors ? [investors] : []), ...(activity ? Object.values(activity) : [])];
  if (panels.length > 0 && panels.every((p) => p.state === "unsupported")) return <Status text={TEXT.unsupported} />;
  if (panels.length > 0 && panels.every((p) => p.state === "not_connected")) return <Status text={TEXT.flowNotConnected} />;

  // 칩: 받은 기록이 0건이면 그 칩 없음. 받지 못함(unavailable)은 칩을 두고 안에서 문구. 아직 안 온 묶음은 칩을 기다림
  const shown = (p: Panel<{ rows: unknown[] }> | undefined) =>
    !!p && (p.state === "unavailable" || (p.state === "ok" && (p.data?.rows.length ?? 0) > 0));
  const chips: Chip[] = [];
  if (investors && shown(investors)) chips.push("investor");
  for (const k of ["program", "short", "credit", "lending"] as Kind[]) if (shown(activity?.[k])) chips.push(k);
  if (chips.length === 0) {
    return investors && activity ? <Status text={TEXT.unsupported} /> : <section className="flow" aria-busy="true" />;
  }
  const chip = picked && chips.includes(picked) ? picked : chips[0];
  const year = String(new Date().getFullYear());

  return (
    <section className="flow">
      <div className="flow-chips" role="group" aria-label={TEXT.flowChips}>
        {chips.map((c) => (
          <button
            key={c}
            type="button"
            className={c === chip ? "stock-range flow-chip is-on" : "stock-range flow-chip"}
            aria-pressed={c === chip}
            onClick={() => setPicked(c)}
          >
            {CHIP_LABEL[c]}
          </button>
        ))}
      </div>
      {chip === "investor" ? (
        <InvestorPanel key={key} panel={investors} experience={experience} bare />
      ) : (
        <KindView
          kind={chip}
          panel={activity?.[chip] ?? null}
          open={open}
          mobile={mobile}
          year={year}
        />
      )}
      {chip !== "investor" && experience !== "expert" && activity?.[chip]?.data && (
        <button type="button" className="inv-more" aria-expanded={open} onClick={() => setOpen(!open)}>
          {open ? TEXT.less : TEXT.more}
        </button>
      )}
    </section>
  );
}

type AnyRows = ProgramRow[] | ShortRow[] | CreditRow[] | LendingRow[];

function colsOf(kind: Kind, full: boolean): FlowCol<FlowRowBase>[] {
  const cols = { program: full ? PROGRAM_FULL : PROGRAM_SHORT, short: SHORT, credit: CREDIT, lending: LENDING }[kind];
  return cols as unknown as FlowCol<FlowRowBase>[];
}

function KindView({ kind, panel, open, mobile, year }: {
  kind: Kind;
  panel: Panel<{ rows: AnyRows }> | null;
  open: boolean;
  mobile: boolean;
  year: string;
}) {
  if (!panel) return null;
  const rows = (panel.data?.rows ?? null) as FlowRowBase[] | null;
  if (!rows) return <p className="inv-status">{TEXT.flowFailed(CHIP_LABEL[kind])}</p>;
  if (rows.length === 0) return null;
  const latest = rows[0];
  if (!open) {
    // 입문 접힘: 날짜 줄 + 가장 최근 1행을 라벨·값 한 줄
    return (
      <div className="flow-latest">
        <p className="inv-bars-day">
          <FlowDate row={latest} year={year} />
        </p>
        <dl className="flow-latest-items">
          {colsOf(kind, false).map((c) => (
            <div key={c.label} className="flow-latest-item">
              <dt>{c.label}</dt>
              <dd>
                <FlowValue v={c.value(latest)} kind={c.kind} mobile={mobile} />
              </dd>
            </div>
          ))}
        </dl>
      </div>
    );
  }
  return (
    <>
      <p className="inv-bars-day">
        <FlowDate row={latest} year={year} />
      </p>
      <FlowTable caption={TEXT.flowCaption(CHIP_LABEL[kind])} rows={rows} cols={colsOf(kind, true)} mobile={mobile} year={year} />
    </>
  );
}

function Status({ text }: { text: string }) {
  return (
    <section className="flow">
      <p className="inv-status">{text}</p>
    </section>
  );
}
