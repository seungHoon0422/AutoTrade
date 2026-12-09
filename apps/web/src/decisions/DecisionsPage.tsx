import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { getAgent, getLatestRun, getRun, type Run } from "../api";
import ErrorLine from "../components/ErrorLine";
import Page from "../components/Page";
import SubTabs, { SIMULATION_TABS } from "../components/SubTabs";
import { formatLocal } from "../format";
import DecisionList from "./DecisionList";
import { parseIndex } from "./decisions";
import { RUN_NOW_PATH } from "../simulation/simText";
import { TEXT } from "./decisionText";
import "../components/Button.css";
import "../onboarding/onboarding.css"; // .result-time
import "../agent/agent.css"; // .agent-col, .agent-status, .agent-muted, .agent-start
import "../simulation/simulation.css"; // .sim-up, .sim-down, .sim-sr, .sim-note
import "./decisions.css";

/** 이 시간 전에는 main을 비워 둔다(깜빡임 방지). 8초 timeout은 api.ts */
const LOADING_DELAY_MS = 300;

type Phase = "loading" | "error" | "empty" | "noRun" | "notFound" | "ready";

/** 판단 기록. 주소 = /decisions?run={id}&t={순번} (D39). run이 없으면 최근 실행 */
export default function DecisionsPage() {
  const [params, setParams] = useSearchParams();
  const runParam = params.get("run");
  const [phase, setPhase] = useState<Phase>("loading");
  const [showLoading, setShowLoading] = useState(false);
  const [retrying, setRetrying] = useState(false);
  const [run, setRun] = useState<Run | null>(null);
  /** 숙련이면 v2 목록 줄 끝에 비용 칸 (L1e2). 모의매매 펼침과 같은 기준 */
  const [expert, setExpert] = useState(false);
  const loadedId = useRef<number | null>(null);
  const seq = useRef(0); // 늦게 온 앞 요청이 뒤 요청 결과를 덮지 않게
  const alive = useRef(true);

  // 요청 두 개를 함께: 에이전트 유무 + (주소의 실행 또는 최근 실행). 숫자가 아닌 run은 요청하지 않는다
  const load = useCallback(async (runKey: string | null) => {
    const mine = ++seq.current;
    const runId = runKey === null ? null : parseIndex(runKey);
    try {
      const [agent, found] = await Promise.all([
        getAgent(),
        runKey === null ? getLatestRun().then((r) => r.run) : runId === null ? null : getRun(runId),
      ]);
      if (!alive.current || mine !== seq.current) return;
      setRun(found);
      setExpert(agent?.profile.experience === "expert");
      loadedId.current = found?.id ?? null;
      setPhase(!agent ? "empty" : found ? "ready" : runKey === null ? "noRun" : "notFound");
    } catch {
      if (alive.current && mine === seq.current) setPhase("error");
    }
  }, []);

  useEffect(() => {
    alive.current = true;
    const timer = setTimeout(() => setShowLoading(true), LOADING_DELAY_MS);
    return () => {
      alive.current = false;
      clearTimeout(timer);
    };
  }, []);

  // 펼치면서 run을 주소에 붙인 경우(이미 받은 실행)는 다시 받지 않는다
  useEffect(() => {
    if (runParam !== null && runParam === String(loadedId.current)) return;
    void load(runParam);
  }, [runParam, load]);

  async function retryLoad() {
    setRetrying(true);
    await load(runParam);
    if (alive.current) setRetrying(false);
  }

  const t = parseIndex(params.get("t"));
  const openIndex = run && t !== null && t < run.trades.length ? t : null;

  // 펼침 ?run={id}&t={순번}, 접음 ?run={id}. 뒤로 가기가 쌓이지 않게 replace
  function toggle(index: number) {
    if (!run) return;
    const next: Record<string, string> = { run: String(run.id) };
    if (index !== openIndex) next.t = String(index);
    setParams(next, { replace: true });
  }

  let body;
  if (phase === "loading") {
    if (!showLoading) return null;
    body = <p className="agent-status agent-muted">{TEXT.loading}</p>;
  } else if (phase === "error") {
    body = (
      <ErrorLine
        className="agent-status"
        message={TEXT.error}
        retryLabel={TEXT.retry}
        onRetry={retryLoad}
        retrying={retrying}
      />
    );
  } else if (phase === "empty") {
    body = (
      <>
        <p className="agent-status agent-muted">{TEXT.empty}</p>
        <Link to="/onboarding" className="btn btn--primary agent-start">
          {TEXT.startOnboarding}
        </Link>
      </>
    );
  } else if (phase === "noRun") {
    body = (
      <>
        <p className="agent-status agent-muted">{TEXT.noRun}</p>
        <Link to={RUN_NOW_PATH} className="btn btn--primary agent-start">
          {TEXT.goSimulation}
        </Link>
      </>
    );
  } else if (phase === "notFound" || !run) {
    body = <p className="agent-status agent-muted">{TEXT.notFound}</p>;
  } else {
    body = (
      <>
        <p className="result-time">
          <time dateTime={run.created_at}>{formatLocal(run.created_at)}</time>
          {TEXT.ranSuffix(Number(run.period.start.slice(0, 4)))}
        </p>
        <div className="dec-body">
          {run.trades.length > 0 ? (
            <DecisionList key={run.id} run={run} openIndex={openIndex} onToggle={toggle} expert={expert} />
          ) : (
            <p className="agent-muted">{TEXT.noTrades}</p>
          )}
        </div>
      </>
    );
  }

  return (
    <div className="agent-col">
      <Page title={TEXT.pageTitle} heading={TEXT.heading} focusKey={phase}>
        <SubTabs label={TEXT.heading} items={SIMULATION_TABS} />
        {body}
      </Page>
    </div>
  );
}
