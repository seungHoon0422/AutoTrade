import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { getAgent, getLatestRun, getRun, type Run } from "../api";
import ErrorLine from "../components/ErrorLine";
import Page from "../components/Page";
import SubTabs, { simulationTabs } from "../components/SubTabs";
import { formatLocal } from "../format";
import DecisionList from "./DecisionList";
import { parseIndex } from "./decisions";
import { RUN_NOW_PATH, TEXT as SIM_TEXT } from "../simulation/simText";
import YearPicker from "../simulation/YearPicker";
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
  /** 해 바꾸기 (L1e4b): 받는 동안 먼저 칠할 해, 받지 못한 해 */
  const [pendingYear, setPendingYear] = useState<number | null>(null);
  const [yearFailed, setYearFailed] = useState<number | null>(null);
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
      setPendingYear(null);
      setYearFailed(null);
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

  /** 해 바꾸기 = 그 해 run으로 (t 지움, replace). 앞 해 목록을 그대로 두고 버튼만 먼저 옮긴다.
   *  못 받으면 앞 해로 되돌리고 버튼 줄 아래 오류 줄. 늦게 온 응답은 seq로 버린다 */
  async function pickYear(id: number) {
    const mine = ++seq.current;
    setYearFailed(null);
    if (run && id === run.id) {
      setPendingYear(null);
      return;
    }
    setPendingYear(id);
    try {
      const found = await getRun(id);
      if (!alive.current || mine !== seq.current) return;
      if (!found) throw new Error(`run ${id} not found`);
      setRun(found);
      setPendingYear(null);
      loadedId.current = found.id; // 주소가 바뀌어도 다시 받지 않게
      setParams({ run: String(found.id) }, { replace: true });
    } catch {
      if (!alive.current || mine !== seq.current) return;
      setPendingYear(null);
      setYearFailed(id);
    }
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
    // 해가 여럿이면 지금 해는 버튼 줄이 알린다: 시각 줄은 모의매매와 같은 글자 (L1e.design 20절)
    body = (
      <>
        <p className="result-time">
          <time dateTime={run.created_at}>{formatLocal(run.created_at)}</time>
          {run.years ? SIM_TEXT.ranSuffix : TEXT.ranSuffix(Number(run.period.start.slice(0, 4)))}
        </p>
        {run.years && (
          <div className="dec-years">
            <YearPicker
              years={run.years}
              current={pendingYear ?? run.id}
              onPick={pickYear}
              failed={yearFailed}
            />
          </div>
        )}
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
        <SubTabs label={TEXT.heading} items={simulationTabs(phase === "ready" && run?.years ? run.id : null)} />
        {body}
      </Page>
    </div>
  );
}
