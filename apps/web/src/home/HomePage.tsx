import { useCallback, useEffect, useId, useRef, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { getHome, isOpen, type Agent, type Home, type Run } from "../api";
import ErrorLine from "../components/ErrorLine";
import LineChart from "../components/LineChart";
import Page from "../components/Page";
import { TEXT as DEC_TEXT } from "../decisions/decisionText";
import { formatAbsPct, formatDate, formatSignedPct, formatSignedWon, formatWon } from "../format";
import { KEY_VALUES, MARKET_LABEL, RISK_LABEL } from "../onboarding/onboardingText";
import { costLineOf, RUN_NOW_PATH, staleOf, TEXT as SIM_TEXT } from "../simulation/simText";
import StockSearch from "../stocks/StockSearch";
import { changeLine, HOME_STALE_LINE, proposalLine, TEXT } from "./homeText";
import MarketLine, { useMarketLine } from "./MarketLine";
import "../components/Button.css";
import "../agent/agent.css"; // .agent-col, .agent-status, .agent-muted, .agent-start, .agent-big
import "../simulation/simulation.css"; // .sim-pnl, .sim-up, .sim-down, .sim-sr, .sim-nowrap
import "../decisions/decisions.css"; // .dec-list, .dec-row
import "../stocks/stocks.css"; // 검색창
import "./home.css";

/** 이 시간 전에는 main을 비워 둔다(깜빡임 방지). 8초 timeout은 api.ts */
const LOADING_DELAY_MS = 300;
/** 홈에 보이는 판단 건수 */
const DECISIONS_SHOWN = 3;

type Phase = "loading" | "error" | "ready";

/** 홈 (S8): 들어올 때 한 번 GET /api/home. 덩어리 제목과 줄이 곧 그 화면 입구 */
export default function HomePage() {
  const [phase, setPhase] = useState<Phase>("loading");
  const [showLoading, setShowLoading] = useState(false);
  const [retrying, setRetrying] = useState(false);
  const [home, setHome] = useState<Home | null>(null);
  const alive = useRef(true);
  const market = useMarketLine(); // /api/home과 따로 (D87)

  const load = useCallback(async () => {
    try {
      const data = await getHome();
      if (!alive.current) return;
      setHome(data);
      setPhase("ready");
    } catch {
      if (alive.current) setPhase("error");
    }
  }, []);

  useEffect(() => {
    alive.current = true;
    const timer = setTimeout(() => setShowLoading(true), LOADING_DELAY_MS);
    void load();
    return () => {
      alive.current = false;
      clearTimeout(timer);
    };
  }, [load]);

  async function retryLoad() {
    setRetrying(true);
    await load();
    if (alive.current) setRetrying(false);
  }

  let body: ReactNode;
  let focusKey: string = phase;
  if (phase === "loading") {
    if (!showLoading) return null;
    body = <p className="agent-status agent-muted">{TEXT.loading}</p>;
  } else if (phase === "error" || !home) {
    body = (
      <ErrorLine
        className="agent-status"
        message={TEXT.error}
        retryLabel={TEXT.retry}
        onRetry={retryLoad}
        retrying={retrying}
      />
    );
  } else if (!home.agent) {
    focusKey = "empty";
    body = (
      <>
        <p className="agent-status agent-muted">{TEXT.empty}</p>
        <Link to="/onboarding" className="btn btn--primary agent-start">
          {TEXT.startOnboarding}
        </Link>
      </>
    );
  } else {
    const { agent, run, proposal } = home;
    body = (
      <div className="home">
        {isOpen(proposal) && proposal && (
          <p className="home-block home-proposal">
            <span>{proposalLine(proposal.change)}</span>
            <Link
              to="/agent/proposals"
              className="btn btn--text btn--blue"
              aria-label={TEXT.proposalLinkLabel}
            >
              {TEXT.proposalLink}
            </Link>
          </p>
        )}
        <SimulationBlock home={home} agent={agent} />
        {run && <DecisionsBlock run={run} />}
        <AgentBlock home={home} agent={agent} />
        <Block title={TEXT.hStocks} to="/stocks">
          <div className="home-search">
            <StockSearch />
          </div>
        </Block>
      </div>
    );
  }

  return (
    <div className="agent-col">
      <Page title={TEXT.pageTitle} headingHidden focusKey={focusKey}>
        <MarketLine state={market} />
        {body}
      </Page>
    </div>
  );
}

/** 덩어리 = 제목 링크(이름이자 입구) + 내용. 상자 없음 */
function Block({ title, to, children }: { title: string; to: string; children: ReactNode }) {
  const id = useId();
  return (
    <section className="home-block" aria-labelledby={id}>
      <h2 id={id} className="home-h2">
        <Link to={to}>{title}</Link>
      </h2>
      {children}
    </section>
  );
}

/** 모의매매: S3a 금액 모양 + 작은 자산 그래프(축·올려 보기 없음). 실행 없으면 "돌려 보기"(한 번에 실행) */
function SimulationBlock({ home, agent }: { home: Home; agent: Agent }) {
  const { run, conditions, equity } = home;
  const basis = run ?? conditions;
  if (!basis) return null;
  const year = Number(basis.period.start.slice(0, 4));
  const stale = run ? staleOf(run, agent) : null; // 규칙·계산 조건 바뀜 (L1e3, 모의매매와 같은 판단)
  return (
    <Block title={TEXT.hSimulation} to="/simulation">
      {/* 바뀜 줄은 맨 위: 파란 링크가 하락 파랑 손익과 붙지 않게 */}
      {stale && (
        <div className="home-rerun">
          <p className="agent-note">{HOME_STALE_LINE[stale]}</p>
          <Link to={RUN_NOW_PATH} className="btn btn--text btn--blue">
            {TEXT.run}
          </Link>
        </div>
      )}
      <p className="home-lead">{TEXT.heading(year, formatWon(basis.capital_krw))}</p>
      {run ? (
        <>
          <p className="agent-big home-big">{formatWon(run.summary.final_krw)}</p>
          <PnlLine run={run} />
          <CostLine run={run} />
          {equity && equity.length >= 2 && (
            <div className="home-chart">
              <LineChart
                values={equity.map((p) => p[1])}
                tone={run.summary.pnl_krw > 0 ? "up" : run.summary.pnl_krw < 0 ? "down" : "flat"}
                baseline={run.capital_krw}
                label={TEXT.chartLabel(year)}
              />
            </div>
          )}
        </>
      ) : (
        <Link to={RUN_NOW_PATH} className="btn btn--primary home-run">
          {TEXT.run}
        </Link>
      )}
    </Block>
  );
}

/** 비용 합계 한 줄 (v2만, 모의매매 결과 블록과 같은 글자). v1 카드엔 없다 (L1e.design 3절) */
function CostLine({ run }: { run: Run }) {
  const line = costLineOf(run);
  return line ? <p className="sim-note home-cost">{line}</p> : null;
}

/** 손익 한 줄: S3a SimResult와 같은 모양·화면 읽기 문장. 상승·하락색은 이 줄에만 */
function PnlLine({ run }: { run: Run }) {
  const { pnl_krw, pnl_pct } = run.summary;
  const tone = pnl_krw > 0 ? "sim-pnl sim-up" : pnl_krw < 0 ? "sim-pnl sim-down" : "sim-pnl";
  const pct = pnl_krw === 0 ? 0 : Math.sign(pnl_krw) * Math.abs(pnl_pct);
  const spoken =
    pnl_krw > 0
      ? SIM_TEXT.srUp(formatWon(pnl_krw), formatAbsPct(pnl_pct))
      : pnl_krw < 0
        ? SIM_TEXT.srDown(formatWon(-pnl_krw), formatAbsPct(pnl_pct))
        : SIM_TEXT.srFlat;
  return (
    <p className={tone}>
      <span aria-hidden="true">
        <span className="sim-nowrap">{formatSignedWon(pnl_krw)}</span>{" "}
        <span className="sim-nowrap">({formatSignedPct(pct)})</span>
      </span>
      <span className="sim-sr">{spoken}</span>
    </p>
  );
}

/** 최근 판단 3건: "들고 있었어요·못 팔았어요"(end)와 "못 샀어요"(skip) 뺀 최신순. 줄 → 그 건이 펼쳐진 판단 기록 (D39) */
function DecisionsBlock({ run }: { run: Run }) {
  const names = new Map(run.symbols.map((s) => [s.code, s.name || s.code]));
  const recent = run.trades
    .map((trade, t) => ({ trade, t }))
    .filter(({ trade }) => trade.action !== "end" && trade.action !== "skip")
    .reverse()
    .slice(0, DECISIONS_SHOWN);
  if (recent.length === 0) return null;
  return (
    <Block title={TEXT.hDecisions} to="/decisions">
      <ol className="dec-list home-dec-list">
        {recent.map(({ trade, t }) => (
          <li key={t} className="dec-item">
            <Link className="dec-row" to={`/decisions?run=${run.id}&t=${t}`}>
              <span className="dec-date">{formatDate(trade.date)}</span>{" "}
              <span className="dec-name">{names.get(trade.code) ?? trade.code}</span>{" "}
              <span className="dec-action">{DEC_TEXT.action[trade.action] ?? ""}</span>{" "}
              <span className="dec-amount">{formatWon(trade.amount_krw)}</span>
            </Link>
          </li>
        ))}
      </ol>
    </Block>
  );
}

/** 내 에이전트: 5칸 숫자 + 자동 적용 한 문장 + 최근 변경 한 줄(진단뿐이면 없음) */
function AgentBlock({ home, agent }: { home: Home; agent: Agent }) {
  const change = home.last_change ? changeLine(home.last_change) : null;
  const cells: { label: string; value: string }[] = [
    { label: TEXT.risk, value: RISK_LABEL[agent.profile.risk] },
    { label: TEXT.market, value: MARKET_LABEL[agent.profile.market] },
    ...KEY_VALUES.map((k) => ({ label: k.label, value: `${agent.key_values[k.key]}${k.unit}` })),
  ];
  return (
    <Block title={TEXT.hAgent} to="/agent">
      <dl className="home-kv">
        {cells.map((c) => (
          <div key={c.label} className="home-kv-cell">
            <dt>{c.label}</dt>
            <dd>{c.value}</dd>
          </div>
        ))}
      </dl>
      <p className="home-auto">{home.settings.auto_apply ? TEXT.autoOn : TEXT.autoOff}</p>
      {change && home.last_change && (
        <div className="home-change">
          <Link className="home-change-row" to={`/agent/history?v=${home.last_change.version}`}>
            {change}
          </Link>
        </div>
      )}
    </Block>
  );
}
