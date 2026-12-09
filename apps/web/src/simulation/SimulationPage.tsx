import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  autoAppliedTo,
  getAgent,
  getLatestProposal,
  getLatestRun,
  getRun,
  isOpen,
  postRun,
  PricesMismatchError,
  PricesUnavailableError,
  type Agent,
  type Conditions,
  type Proposal,
  type Run,
} from "../api";
import Button from "../components/Button";
import ErrorLine from "../components/ErrorLine";
import Page from "../components/Page";
import SubTabs, { simulationTabs } from "../components/SubTabs";
import { parseIndex } from "../decisions/decisions";
import { formatLocal, formatWon } from "../format";
import { TEXT as PROPOSAL_TEXT } from "../proposals/proposalText";
import SimDetails from "./SimDetails";
import SimResult from "./SimResult";
import { batchKeyOf, proposalRunIdOf, STALE_LINE, staleOf, TEXT } from "./simText";
import YearPicker from "./YearPicker";
import "../components/Button.css";
import "../onboarding/onboarding.css"; // .result-time, .basis-table
import "../agent/agent.css"; // .agent-col, .agent-h2, .agent-big, .agent-status ...
import "./simulation.css";

/** 이 시간 전에는 main을 비워 둔다(깜빡임 방지). 8초·60초 timeout은 api.ts */
const LOADING_DELAY_MS = 300;

type Phase = "loading" | "error" | "empty" | "ready";
/** 결과가 없을 때 버튼 자리. pricesMismatch는 새로 고침 전까지 그대로 (L1e3) */
type RunState = "idle" | "running" | "pricesFailed" | "pricesMismatch" | "serverFailed";

/** 버튼 자리 하나: 돌리는 중 / 실패 줄(다시 시도) / 시세 불일치 줄(버튼 없음) / 버튼 */
function runSlot(runState: RunState, label: string, start: () => void) {
  if (runState === "running") {
    return (
      <p className="agent-muted" aria-live="polite">
        {TEXT.running}
      </p>
    );
  }
  if (runState === "pricesMismatch") return <ErrorLine message={TEXT.pricesMismatch} />;
  if (runState === "pricesFailed" || runState === "serverFailed") {
    return (
      <ErrorLine
        message={runState === "pricesFailed" ? TEXT.pricesFailed : TEXT.error}
        retryLabel={TEXT.retry}
        onRetry={start}
      />
    );
  }
  return <Button onClick={start}>{label}</Button>;
}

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
  /** 해 바꾸기 (L1e4b): 받는 동안 먼저 칠할 해, 받지 못한 해. 화면 상태는 "지금 보는 Run" 하나 */
  const [pendingYear, setPendingYear] = useState<number | null>(null);
  const [yearFailed, setYearFailed] = useState<number | null>(null);
  const busy = useRef(false); // 두 번 눌러도 실행 1회
  const alive = useRef(true);
  /** 마지막 요청만 반영: 해 바꾸기 GET끼리, 그리고 시작 POST가 끝나면 앞 GET을 버린다 (22절 3) */
  const seq = useRef(0);
  /** ?start=1 로 들어왔으면 불러온 뒤 한 번 돌린다. ref라 StrictMode 두 번 실행에도 1회 */
  const [searchParams, setSearchParams] = useSearchParams();
  const autoStart = useRef(searchParams.get("start") === "1");
  /** 주소의 run = 보는 해 (없거나 없는 id면 최근 결과). 주소가 바뀌면(상단 메뉴, 뒤로 가기) 화면이 따라간다 */
  const runParamValue = searchParams.get("run");
  const runParam = useRef(runParamValue);
  runParam.current = runParamValue;
  /** 지금 보여 주는(또는 막 보여 주기로 한) 실행 id, 최근 결과 id. 주소와 비교해 다시 받을지 정한다 */
  const shownId = useRef<number | null>(null);
  const latestId = useRef<number | null>(null);

  /** 주소의 run 바꾸기 (replace). setSearchParams는 주소가 바뀔 때마다 새 함수라 ref로 잡는다:
   *  load가 다시 만들어지면 처음 불러오기가 또 돌아 고른 해를 최근 결과로 덮는다 */
  const setParams = useRef(setSearchParams);
  setParams.current = setSearchParams;
  const setRunParam = useCallback((id: number | null) => {
    setParams.current(
      (prev) => {
        const next = new URLSearchParams(prev);
        if (id === null) next.delete("run");
        else next.set("run", String(id));
        return next;
      },
      { replace: true },
    );
  }, []);

  // 요청 두 개(+ 주소에 run이 있으면 그 실행)를 함께: 에이전트 유무·경험 + 최근 실행·평가 조건
  const load = useCallback(async () => {
    const mine = ++seq.current;
    const asked = runParam.current;
    const wanted = parseIndex(asked);
    try {
      const [current, latest, picked] = await Promise.all([
        getAgent(),
        getLatestRun(),
        wanted === null ? null : getRun(wanted),
      ]);
      if (!alive.current || mine !== seq.current) return;
      const shown = picked ?? latest.run;
      latestId.current = latest.run?.id ?? null;
      shownId.current = shown?.id ?? null;
      setAgent(current);
      setConditions(latest.conditions);
      setRun(shown);
      // 없는 id(또는 숫자 아님)면 조용히 최근 결과로, 주소의 run을 지운다
      if (asked !== null && !picked) setRunParam(null);
      setPhase(current ? "ready" : "empty");
    } catch {
      if (alive.current && mine === seq.current) setPhase("error");
    }
  }, [setRunParam]);

  /** 주소의 run이 바뀌었는데 보여 주는 해와 다르면 그 해(없으면 최근 결과)를 받는다.
   *  해 바꾸기·시작과 같은 seq를 써서 마지막 요청만 반영한다 */
  const follow = useCallback(
    async (asked: string | null) => {
      const mine = ++seq.current;
      const wanted = parseIndex(asked);
      setPendingYear(null);
      setYearFailed(null);
      try {
        let found = wanted === null ? null : await getRun(wanted);
        if (!found) {
          found = (await getLatestRun()).run;
          if (alive.current && mine === seq.current) latestId.current = found?.id ?? null;
        }
        if (!alive.current || mine !== seq.current) return;
        shownId.current = found?.id ?? null;
        setRun(found);
        if (asked !== null && found?.id !== wanted) setRunParam(null);
      } catch {
        // 못 받으면 앞 화면 그대로 + 해 버튼 줄 아래 오류 줄(다시 시도 = 그 해)
        if (alive.current && mine === seq.current) setYearFailed(wanted ?? latestId.current);
      }
    },
    [setRunParam],
  );

  useEffect(() => {
    if (phase !== "ready") return;
    const wanted = parseIndex(runParamValue);
    const same = runParamValue === null ? shownId.current === latestId.current : wanted === shownId.current;
    if (!same) void follow(runParamValue);
  }, [runParamValue, phase, follow]);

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

  // 불러온 뒤 한 번: 지금 규칙·계산 조건으로 돌린 결과가 이미 있으면 돌리지 않는다(중복 실행 방지, L1e3)
  useEffect(() => {
    if (phase !== "ready" || !agent || !autoStart.current) return;
    autoStart.current = false;
    if (!run || staleOf(run, agent)) void start();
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
      seq.current += 1; // 새 결과가 이긴다: 아직 오는 해 바꾸기 응답은 버린다
      setPendingYear(null);
      setYearFailed(null);
      shownId.current = next.id;
      latestId.current = next.id;
      setRun(next);
      setRunParam(null); // 새 묶음의 마지막 해 = 최근 결과
      setRunState("idle");
      loadWaiting(); // 실행 직후 서버가 제안을 만들고 자동 적용했을 수 있다 (D51·D57)
      // 자동 적용이면 지금 규칙이 바뀐다: "규칙이 바뀌었어요" 줄 판단용. 실패하면 앞 값 그대로
      getAgent()
        .then((a) => alive.current && a && setAgent(a))
        .catch(() => undefined);
    } catch (e) {
      if (!alive.current) return;
      if (e instanceof PricesMismatchError) setRunState("pricesMismatch");
      else setRunState(e instanceof PricesUnavailableError ? "pricesFailed" : "serverFailed");
    } finally {
      busy.current = false;
    }
  }

  /** 해 바꾸기 = 그 해 run으로 바꾸기. 버튼을 먼저 옮기고, 받으면 화면·주소(replace), 못 받으면 앞 해로 되돌림 */
  async function pickYear(id: number) {
    const mine = ++seq.current;
    setYearFailed(null);
    if (run && id === run.id) {
      setPendingYear(null); // 받는 중에 지금 해를 다시 누름 = 그대로
      return;
    }
    setPendingYear(id);
    try {
      const found = await getRun(id);
      if (!alive.current || mine !== seq.current) return;
      if (!found) throw new Error(`run ${id} not found`);
      shownId.current = found.id; // 주소를 바꾸기 전에: 주소 따라가기가 다시 받지 않게
      setRun(found);
      setPendingYear(null);
      setRunParam(found.id);
    } catch {
      if (!alive.current || mine !== seq.current) return;
      setPendingYear(null);
      setYearFailed(id);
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
        : autoAppliedTo(latestProposal, { runId: proposalRunIdOf(run) })
          ? PROPOSAL_TEXT.autoAppliedLink
          : null;
      // 규칙(승인·자동 적용)이나 계산 조건이 바뀐 뒤 아직 안 돌렸으면 한 줄 + "돌려 보기" (S6a·L1e3, 같으면 없음)
      const stale = staleOf(run, agent);
      let rerun = null;
      if (stale) {
        const slot = runSlot(runState, TEXT.rerun, start);
        rerun = (
          <div className="sim-rerun">
            <p className="agent-note">{STALE_LINE[stale]}</p>
            <div className="sim-rerun-slot">{slot}</div>
          </div>
        );
      }
      // 해 버튼 줄·다섯 해 표가 칠할 해: 받는 중이면 새 해가 먼저
      const selected = pendingYear ?? run.id;
      body = (
        <>
          <p className="result-time">
            <time dateTime={run.created_at}>{formatLocal(run.created_at)}</time>
            {TEXT.ranSuffix}
          </p>
          {rerun}
          <section className="sim-section">
            {run.years && (
              <YearPicker years={run.years} current={selected} onPick={pickYear} failed={yearFailed} />
            )}
            {heading}
            <SimResult run={run} />
          </section>
          {/* key = 같이 계산한 해끼리 같은 값: 해를 바꿔도 펼침이 닫히지 않는다 */}
          <SimDetails
            key={batchKeyOf(run)}
            run={run}
            initiallyOpen={agent.profile.experience === "expert"}
            proposalLink={proposalLink}
            currentYear={selected}
            onPickYear={pickYear}
          />
        </>
      );
    } else {
      const slot = runSlot(runState, TEXT.start, start);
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
        <SubTabs label={TEXT.pageTitle} items={simulationTabs(phase === "ready" && run?.years ? run.id : null)} />
        {body}
      </Page>
    </div>
  );
}
