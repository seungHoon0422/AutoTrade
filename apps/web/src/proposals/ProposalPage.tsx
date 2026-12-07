import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  getAgent,
  getLatestProposal,
  isOpen,
  NotOpenError,
  rejectProposal,
  type Agent,
  type KeyValueKey,
  type Proposal,
} from "../api";
import { TEXT as AGENT_TEXT } from "../agent/agentText";
import { computeMoney, DEFAULT_AMOUNT_MAN, WON_PER_MAN, type Money } from "../agent/money";
import Button from "../components/Button";
import ErrorLine from "../components/ErrorLine";
import Page from "../components/Page";
import { formatDate, formatLocal, formatWon } from "../format";
import { KEY_VALUES } from "../onboarding/onboardingText";
import { TEXT } from "./proposalText";
import "../components/Button.css";
import "../onboarding/onboarding.css"; // .result-time, .basis-table
import "../agent/agent.css"; // .agent-col, .agent-status, .agent-muted, .agent-start
import "../simulation/simulation.css"; // .sim-sr
import "./proposals.css";

/** 이 시간 전에는 main을 비워 둔다(깜빡임 방지). 8초 timeout은 api.ts */
const LOADING_DELAY_MS = 300;

type Phase = "loading" | "error" | "noAgent" | "none" | "ready";
type RejectState = "idle" | "busy" | "failed";

/** 바뀌는 키 → 금액 행이 쓰는 칸 (S2 EDITABLE_ROWS.amount와 같은 짝) */
const AMOUNT_OF: Record<KeyValueKey, keyof Money> = {
  position_size_pct: "buy",
  max_positions: "invest",
  stop_loss_pct: "stop",
};

function kvOf(key: KeyValueKey) {
  return KEY_VALUES.find((kv) => kv.key === key);
}

function ChangeTable({ proposal, agent }: { proposal: Proposal; agent: Agent }) {
  const { key, from, to } = proposal.change;
  const kv = kvOf(key);
  const base = DEFAULT_AMOUNT_MAN * WON_PER_MAN;
  // 지금 버전 값에서 바뀌는 키만 지금 값 / 바꿀 값으로 (S2 computeMoney 그대로)
  const now = computeMoney(base, { ...agent.key_values, [key]: from });
  const next = computeMoney(base, { ...agent.key_values, [key]: to });
  const amount = AMOUNT_OF[key];
  const unit = kv?.unit ?? "";

  return (
    <table className="basis-table prop-table">
      <caption className="sim-sr">{TEXT.caption[key]}</caption>
      <thead>
        <tr>
          <td />
          <th scope="col">{TEXT.colNow}</th>
          <th scope="col">{TEXT.colNext}</th>
        </tr>
      </thead>
      <tbody>
        <tr>
          <th scope="row">
            {kv?.label ?? key}
            <span className="basis-source">{kv?.sub}</span>
          </th>
          <td className="prop-now">
            {from}
            {unit}
          </td>
          <td className="prop-next">
            {to}
            {unit}
          </td>
        </tr>
        <tr>
          <th scope="row">
            {AGENT_TEXT.colAmount(formatWon(base))}
            <span className="basis-source">{AGENT_TEXT.rowSub[key]}</span>
          </th>
          <td className="prop-now">{formatWon(now[amount])}</td>
          <td className="prop-next">{formatWon(next[amount])}</td>
        </tr>
      </tbody>
    </table>
  );
}

function stepText(proposal: Proposal, kind: "checked" | "found"): string {
  return proposal.steps.find((s) => s.kind === kind)?.text ?? "";
}

export default function ProposalPage() {
  const [phase, setPhase] = useState<Phase>("loading");
  const [showLoading, setShowLoading] = useState(false);
  const [retrying, setRetrying] = useState(false);
  const [agent, setAgent] = useState<Agent | null>(null);
  const [proposal, setProposal] = useState<Proposal | null>(null);
  const [rejectState, setRejectState] = useState<RejectState>("idle");
  const [focusDone, setFocusDone] = useState(false);
  const doneRef = useRef<HTMLParagraphElement>(null);
  const busy = useRef(false);
  const alive = useRef(true);

  // 요청 두 개를 함께: 에이전트 유무·지금 값(금액 계산) + 가장 최근 제안
  const load = useCallback(async () => {
    try {
      const [current, latest] = await Promise.all([getAgent(), getLatestProposal()]);
      if (!alive.current) return;
      setAgent(current);
      setProposal(latest);
      setPhase(!current ? "noAgent" : latest ? "ready" : "none");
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

  // 거절 뒤 focus는 상태 문장으로
  useEffect(() => {
    if (focusDone && proposal?.status === "rejected") {
      doneRef.current?.focus();
      setFocusDone(false);
    }
  }, [focusDone, proposal]);

  async function retryLoad() {
    setRetrying(true);
    await load();
    if (alive.current) setRetrying(false);
  }

  async function reject() {
    if (!proposal || busy.current) return;
    busy.current = true;
    setRejectState("busy");
    try {
      const next = await rejectProposal(proposal.id);
      if (!alive.current) return;
      setProposal(next);
      setRejectState("idle");
      setFocusDone(true);
    } catch (e) {
      if (!alive.current) return;
      if (e instanceof NotOpenError) {
        // 이미 거절된 건: 다시 불러와 그 상태를 보인다
        try {
          const latest = await getLatestProposal();
          if (!alive.current) return;
          setProposal(latest);
          setRejectState("idle");
          setFocusDone(true);
        } catch {
          if (alive.current) setRejectState("failed");
        }
      } else {
        setRejectState("failed");
      }
    } finally {
      busy.current = false;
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
  } else if (phase === "noAgent" || !agent) {
    body = (
      <>
        <p className="agent-status agent-muted">{TEXT.noAgent}</p>
        <Link to="/onboarding" className="btn btn--primary agent-start">
          {TEXT.startOnboarding}
        </Link>
      </>
    );
  } else if (phase === "none" || !proposal) {
    body = (
      <>
        <p className="agent-status agent-muted">{TEXT.none}</p>
        <Link to="/simulation" className="btn btn--primary agent-start">
          {TEXT.goSimulation}
        </Link>
      </>
    );
  } else {
    const evidence = proposal.evidence[0];
    let actions = null;
    if (isOpen(proposal)) {
      actions =
        rejectState === "failed" ? (
          <ErrorLine message={TEXT.rejectFailed} retryLabel={TEXT.retry} onRetry={reject} />
        ) : (
          <>
            <Button variant="text" onClick={reject} disabled={rejectState === "busy"}>
              {TEXT.reject}
            </Button>
            <p className="prop-note">{TEXT.rejectNote}</p>
          </>
        );
    } else if (proposal.status === "rejected") {
      actions = (
        <>
          <p ref={doneRef} className="prop-done" role="status" tabIndex={-1}>
            {TEXT.rejected}
          </p>
          <Link to="/agent" className="btn btn--text btn--blue">
            {TEXT.agentLink}
          </Link>
        </>
      );
    }

    body = (
      <>
        <p className="result-time">
          <time dateTime={proposal.created_at}>{formatLocal(proposal.created_at)}</time>
          {TEXT.createdSuffix}
        </p>
        <dl className="prop-list">
          <div className="prop-row">
            <dt>{TEXT.rowChecked}</dt>
            <dd>{stepText(proposal, "checked")}</dd>
          </div>
          <div className="prop-row">
            <dt>{TEXT.rowFound}</dt>
            <dd>
              <p>{stepText(proposal, "found")}</p>
              {evidence && (
                <p className="prop-evidence">
                  <Link
                    to={`/decisions?run=${evidence.run_id}&t=${evidence.t}`}
                    className="btn btn--text btn--blue"
                  >
                    {TEXT.evidenceLink(formatDate(evidence.date))}
                  </Link>
                </p>
              )}
            </dd>
          </div>
          <div className="prop-row">
            <dt>{TEXT.rowSo}</dt>
            <dd>
              <ChangeTable proposal={proposal} agent={agent} />
            </dd>
          </div>
          <div className="prop-row">
            <dt>{TEXT.rowExpected}</dt>
            <dd>{proposal.expected}</dd>
          </div>
          <div className="prop-row">
            <dt>{TEXT.rowRisk}</dt>
            <dd>{proposal.risk}</dd>
          </div>
        </dl>
        {actions && <div className="prop-actions">{actions}</div>}
      </>
    );
  }

  return (
    <div className="agent-col">
      <Page title={TEXT.pageTitle} focusKey={phase}>
        {body}
      </Page>
    </div>
  );
}
