import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  autoAppliedTo,
  getAgent,
  getLatestProposal,
  getLatestRun,
  isOpen,
  postRun,
  PricesUnavailableError,
  type Agent,
  type Conditions,
  type Proposal,
  type Run,
} from "../api";
import Button from "../components/Button";
import ErrorLine from "../components/ErrorLine";
import Page from "../components/Page";
import SubTabs, { SIMULATION_TABS } from "../components/SubTabs";
import { formatLocal, formatWon } from "../format";
import { TEXT as PROPOSAL_TEXT } from "../proposals/proposalText";
import SimDetails from "./SimDetails";
import SimResult from "./SimResult";
import { TEXT } from "./simText";
import "../components/Button.css";
import "../onboarding/onboarding.css"; // .result-time, .basis-table
import "../agent/agent.css"; // .agent-col, .agent-h2, .agent-big, .agent-status ...
import "./simulation.css";

/** 이 시간 전에는 main을 비워 둔다(깜빡임 방지). 8초·60초 timeout은 api.ts */
const LOADING_DELAY_MS = 300;

type Phase = "loading" | "error" | "empty" | "ready";
/** 결과가 없을 때 버튼 자리 */
type RunState = "idle" | "running" | "pricesFailed" | "serverFailed";

export default function SimulationPage() {
  const [phase, setPhase] = useState<Phase>("loading");
  const [showLoading, setShowLoading] = useState(false);
  const [retrying, setRetrying] = useState(false);
  const [agent, setAgent] = useState<Agent | null>(null);
  const [conditions, setConditions] = useState<Conditions | null>(null);
  const [run, setRun] = useState<Run | null>(null);
  const [runState, setRunState] = useState<RunState>("idle");
  /** 최근 제안: 링크 판단용. 부가 정보라 실패하면 링크만 숨긴다 (D56·D64) */
  const [latestProposal, setLatestProposal] = useState<Proposal | null>(null);
  const busy = useRef(false); // 두 번 눌러도 실행 1회
  const alive = useRef(true);
  /** ?start=1 로 들어왔으면 불러온 뒤 한 번 돌린다. ref라 StrictMode 두 번 실행에도 1회 */
  const [searchParams, setSearchParams] = useSearchParams();
  const autoStart = useRef(searchParams.get("start") === "1");

  // 요청 두 개를 함께: 에이전트 유무·경험 + 최근 실행·평가 조건
  const load = useCallback(async () => {
    try {
      const [current, latest] = await Promise.all([getAgent(), getLatestRun()]);
      if (!alive.current) return;
      setAgent(current);
      setConditions(latest.conditions);
      setRun(latest.run);
      setPhase(current ? "ready" : "empty");
    } catch {
      if (alive.current) setPhase("error");
    }
  }, []);

  const loadWaiting = useCallback(() => {
    getLatestProposal()
      .then((p) => alive.current && setLatestProposal(p))
      .catch(() => alive.current && setLatestProposal(null));
  }, []);

  useEffect(() => {
    alive.current = true;
    const timer = setTimeout(() => setShowLoading(true), LOADING_DELAY_MS);
    void load();
    loadWaiting();
    return () => {
      alive.current = false;
      clearTimeout(timer);
    };
  }, [load, loadWaiting]);

  // 주소의 start는 바로 지운다(replace): 뒤로 가기·새로 고침에 다시 돌지 않게
  useEffect(() => {
    if (!searchParams.has("start")) return;
    setSearchParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        next.delete("start");
        return next;
      },
      { replace: true },
    );
  }, [searchParams, setSearchParams]);

  // 불러온 뒤 한 번: 지금 규칙으로 돌린 결과가 이미 있으면 돌리지 않는다(중복 실행 방지)
  useEffect(() => {
    if (phase !== "ready" || !agent || !autoStart.current) return;
    autoStart.current = false;
    if (!run || run.harness_version !== agent.version) void start();
  });

  async function retryLoad() {
    setRetrying(true);
    await load();
    if (alive.current) setRetrying(false);
  }

  async function start() {
    if (busy.current) return;
    busy.current = true;
    setRunState("running");
    try {
      const next = await postRun();
      if (!alive.current) return;
      setRun(next);
      setRunState("idle");
      loadWaiting(); // 실행 직후 서버가 제안을 만들고 자동 적용했을 수 있다 (D51·D57)
      // 자동 적용이면 지금 규칙이 바뀐다: "규칙이 바뀌었어요" 줄 판단용. 실패하면 앞 값 그대로
      getAgent()
        .then((a) => alive.current && a && setAgent(a))
        .catch(() => undefined);
    } catch (e) {
      if (alive.current) setRunState(e instanceof PricesUnavailableError ? "pricesFailed" : "serverFailed");
    } finally {
      busy.current = false;
    }
  }

  let body;
  let focusKey: string = phase;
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
  } else if (phase === "empty" || !agent || !conditions) {
    body = (
      <>
        <p className="agent-status agent-muted">{TEXT.empty}</p>
        <Link to="/onboarding" className="btn btn--primary agent-start">
          {TEXT.startOnboarding}
        </Link>
      </>
    );
  } else {
    // 기간·금액은 늘 서버 값: 결과가 있으면 그 실행 당시 값, 없으면 지금 조건
    const basis = run ?? conditions;
    const heading = (
      <h2 className="agent-h2">
        {TEXT.heading(Number(basis.period.start.slice(0, 4)), formatWon(basis.capital_krw))}
      </h2>
    );
    focusKey = run ? "result" : runState;

    if (run) {
      // 기다리는 제안, 또는 이 실행으로 규칙이 자동으로 바뀐 때 (D56·D64)
      const proposalLink = isOpen(latestProposal)
        ? PROPOSAL_TEXT.waitingLink
        : autoAppliedTo(latestProposal, { runId: run.id })
          ? PROPOSAL_TEXT.autoAppliedLink
          : null;
      // 승인이나 자동 적용으로 규칙이 바뀐 뒤 아직 안 돌렸으면 한 줄 + "돌려 보기" (S6a, 같으면 없음)
      let rerun = null;
      if (run.harness_version !== agent.version) {
        let slot;
        if (runState === "running") {
          slot = (
            <p className="agent-muted" aria-live="polite">
              {TEXT.running}
            </p>
          );
        } else if (runState === "pricesFailed" || runState === "serverFailed") {
          slot = (
            <ErrorLine
              message={runState === "pricesFailed" ? TEXT.pricesFailed : TEXT.error}
              retryLabel={TEXT.retry}
              onRetry={start}
            />
          );
        } else {
          slot = <Button onClick={start}>{TEXT.rerun}</Button>;
        }
        rerun = (
          <div className="sim-rerun">
            <p className="agent-note">{TEXT.ruleChanged}</p>
            <div className="sim-rerun-slot">{slot}</div>
          </div>
        );
      }
      body = (
        <>
          <p className="result-time">
            <time dateTime={run.created_at}>{formatLocal(run.created_at)}</time>
            {TEXT.ranSuffix}
          </p>
          {rerun}
          <section className="sim-section">
            {heading}
            <SimResult run={run} />
          </section>
          <SimDetails
            key={run.id}
            run={run}
            initiallyOpen={agent.profile.experience === "expert"}
            proposalLink={proposalLink}
          />
        </>
      );
    } else {
      let slot;
      if (runState === "running") {
        slot = (
          <p className="agent-muted" aria-live="polite">
            {TEXT.running}
          </p>
        );
      } else if (runState === "pricesFailed" || runState === "serverFailed") {
        slot = (
          <ErrorLine
            message={runState === "pricesFailed" ? TEXT.pricesFailed : TEXT.error}
            retryLabel={TEXT.retry}
            onRetry={start}
          />
        );
      } else {
        slot = <Button onClick={start}>{TEXT.start}</Button>;
      }
      body = (
        <section className="sim-section">
          {heading}
          <p className="agent-note">{TEXT.idleNote}</p>
          <div className="sim-slot">{slot}</div>
        </section>
      );
    }
  }

  return (
    <div className="agent-col">
      <Page title={TEXT.pageTitle} focusKey={focusKey}>
        <SubTabs label={TEXT.pageTitle} items={SIMULATION_TABS} />
        {body}
      </Page>
    </div>
  );
}
