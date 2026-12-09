import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  approveProposal,
  ConditionsChangedError,
  getAgent,
  getLatestProposal,
  getLatestRun,
  isOpen,
  NotOpenError,
  PricesMismatchError,
  PricesUnavailableError,
  rejectProposal,
  validateProposal,
  type Agent,
  type KeyValueKey,
  type Proposal,
} from "../api";
import Button from "../components/Button";
import ErrorLine from "../components/ErrorLine";
import Page from "../components/Page";
import { formatDate, formatLocal } from "../format";
import { KEY_VALUES } from "../onboarding/onboardingText";
import { RUN_NOW_PATH } from "../simulation/simText";
import ChangeTable from "./ChangeTable";
import CompareRow from "./CompareRow";
import { TEXT } from "./proposalText";
import "../components/Button.css";
import "../onboarding/onboarding.css"; // .result-time, .basis-table
import "../agent/agent.css"; // .agent-col, .agent-status, .agent-muted, .agent-start
import "../simulation/simulation.css"; // .sim-sr
import "./proposals.css";

/** 이 시간 전에는 main을 비워 둔다(깜빡임 방지). 8초 timeout은 api.ts */
const LOADING_DELAY_MS = 300;

type Phase = "loading" | "error" | "noAgent" | "none" | "ready";
/** 행동 줄 상태 (S5b.design 5절). 실패 줄이 있으면 실패한 그 버튼을 다시 누른다 */
type ActionState =
  | "idle"
  | "validating"
  | "approving"
  | "rejecting"
  | "pricesFailed"
  | "validateFailed"
  | "approveFailed"
  | "rejectFailed";
type Focus = "result" | "done" | null;

function kvOf(key: KeyValueKey) {
  return KEY_VALUES.find((kv) => kv.key === key);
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
  /** 최근 실행의 규칙 번호(실행 없음 null). "돌려 보기" 판단용. 부가 정보라 모르면(undefined) 링크만 숨긴다 */
  const [ranVersion, setRanVersion] = useState<number | null | undefined>(undefined);
  const [action, setAction] = useState<ActionState>("idle");
  /** 검증·승인 응답 409 conditions_changed: 같은 화면에선 "검증"·"승인"을 다시 보이지 않는다.
   * 처음부터 조건이 다른 제안은 서버 플래그(proposal.same_conditions)로 판단한다 */
  const [conditionsChanged, setConditionsChanged] = useState(false);
  /** 검증 응답 503 prices_mismatch: 새로 고침 전까지 "검증"을 숨기고 불일치 줄 (L1e3) */
  const [pricesMismatch, setPricesMismatch] = useState(false);
  const [focus, setFocus] = useState<Focus>(null);
  const doneRef = useRef<HTMLParagraphElement>(null);
  const resultRef = useRef<HTMLParagraphElement>(null);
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
    getLatestRun()
      .then((r) => alive.current && setRanVersion(r.run?.harness_version ?? null))
      .catch(() => alive.current && setRanVersion(undefined));
    return () => {
      alive.current = false;
      clearTimeout(timer);
    };
  }, [load]);

  // 검증 뒤 focus는 결과 머리 문장, 승인·거절 뒤는 상태 문장
  useEffect(() => {
    if (focus === "result" && proposal?.validation) {
      resultRef.current?.focus();
      setFocus(null);
    } else if (focus === "done" && proposal && !isOpen(proposal)) {
      doneRef.current?.focus();
      setFocus(null);
    }
  }, [focus, proposal]);

  async function retryLoad() {
    setRetrying(true);
    await load();
    if (alive.current) setRetrying(false);
  }

  /** 409: 이미 상태가 바뀐 제안. 다시 불러와 그 상태를 보인다. 불러오기도 실패하면 그 버튼의 실패 줄 */
  async function reloadProposal(failed: ActionState) {
    try {
      const [current, latest] = await Promise.all([getAgent(), getLatestProposal()]);
      if (!alive.current) return;
      setAgent(current);
      setProposal(latest);
      setAction("idle");
      setFocus(latest?.validation && isOpen(latest) ? "result" : "done");
    } catch {
      if (alive.current) setAction(failed);
    }
  }

  /** 버튼 하나의 요청. 한 번에 하나만 */
  async function act(running: ActionState, failed: ActionState, run: (p: Proposal) => Promise<void>) {
    if (!proposal || busy.current) return;
    busy.current = true;
    setAction(running);
    try {
      await run(proposal);
    } catch (e) {
      if (!alive.current) return;
      if (e instanceof NotOpenError) await reloadProposal(failed);
      else if (e instanceof PricesMismatchError) {
        setPricesMismatch(true);
        setAction("idle");
      } else if (e instanceof PricesUnavailableError) setAction("pricesFailed");
      else if (e instanceof ConditionsChangedError) {
        setConditionsChanged(true);
        setAction("idle");
      } else setAction(failed);
    } finally {
      busy.current = false;
    }
  }

  const validate = () =>
    act("validating", "validateFailed", async (p) => {
      const next = await validateProposal(p.id);
      if (!alive.current) return;
      setProposal(next);
      setAction("idle");
      setFocus("result");
    });

  const approve = () =>
    act("approving", "approveFailed", async (p) => {
      const next = await approveProposal(p.id);
      if (!alive.current) return;
      setProposal(next.proposal);
      setAgent(next.agent);
      setAction("idle");
      setFocus("done");
    });

  const reject = () =>
    act("rejecting", "rejectFailed", async (p) => {
      const next = await rejectProposal(p.id);
      if (!alive.current) return;
      setProposal(next);
      setAction("idle");
      setFocus("done");
    });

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
        <Link to={RUN_NOW_PATH} className="btn btn--primary agent-start">
          {TEXT.goSimulation}
        </Link>
      </>
    );
  } else {
    const evidence = proposal.evidence[0];
    const open = isOpen(proposal);
    // 승인 뒤와 자동 적용 뒤는 열 제목이 바꾸기 전 / 바꾼 뒤
    const approved = proposal.status === "approved" || proposal.status === "auto_applied";
    const year = Number((evidence?.date ?? "").slice(0, 4));
    // 열린 제안의 근거 실행 계산 조건이 지금과 다름: 거절만 남기고 옛 결과 숫자는 숨긴다 (옛 계산으로 규칙을 바꾸지 않게).
    // 끝난 제안은 그때 기록이라 그대로 보인다
    const changed = open && (conditionsChanged || proposal.same_conditions !== true);
    let actions = null;
    if (open) {
      const validated = proposal.validation !== null;
      const locked = action === "validating" || action === "approving" || action === "rejecting";
      const failed: Partial<Record<ActionState, string>> = {
        pricesFailed: TEXT.pricesFailed,
        validateFailed: TEXT.validateFailed,
        approveFailed: TEXT.approveFailed,
        rejectFailed: TEXT.rejectFailed,
      };
      let note = null;
      if (failed[action]) {
        note = (
          <p className="prop-note" role="alert">
            {failed[action]}
          </p>
        );
      } else if (action === "validating") {
        note = (
          <p className="prop-note" aria-live="polite">
            {TEXT.validating}
          </p>
        );
      } else if (changed) {
        note = <p className="prop-note">{TEXT.conditionsChanged}</p>;
      } else if (pricesMismatch && !validated) {
        note = (
          <p className="prop-note" role="alert">
            {TEXT.pricesMismatch}
          </p>
        );
      } else if (!validated && !locked) {
        note = <p className="prop-note">{TEXT.validateNote(year)}</p>;
      } else if (proposal.status === "held" && !locked) {
        note = <p className="prop-note">{TEXT.held}</p>;
      }
      actions = (
        <>
          <div className="prop-buttons">
            {changed ? null : validated ? (
              <Button onClick={approve} disabled={locked}>
                {TEXT.approve}
              </Button>
            ) : (
              !pricesMismatch && (
                <Button onClick={validate} disabled={locked}>
                  {TEXT.validate}
                </Button>
              )
            )}
            <Button variant="text" onClick={reject} disabled={locked}>
              {TEXT.reject}
            </Button>
          </div>
          {note}
        </>
      );
    } else {
      const kv = kvOf(proposal.change.key);
      const label = kv?.label ?? proposal.change.key;
      const value = `${proposal.change.to}${kv?.unit ?? ""}`;
      const done =
        proposal.status === "rejected"
          ? TEXT.rejected
          : proposal.status === "approved"
            ? TEXT.approved(label, value)
            : proposal.status === "auto_applied"
              ? TEXT.autoApplied(label, value)
              : proposal.status === "expired"
                ? TEXT.expired
                : null;
      if (done)
        actions = (
          <>
            <p ref={doneRef} className="prop-done" role="status" tabIndex={-1}>
              {done}
            </p>
            {/* 규칙이 바뀐 뒤 지금 규칙으로 아직 안 돌렸으면 다음 행동 (S8 흐름 다듬기) */}
            {(proposal.status === "approved" || proposal.status === "auto_applied") &&
              ranVersion !== undefined &&
              ranVersion !== agent.version && (
                <Link to={RUN_NOW_PATH} className="btn btn--text btn--blue">
                  {TEXT.goSimulation}
                </Link>
              )}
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
              <ChangeTable change={proposal.change} keyValues={agent.key_values} approved={approved} />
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
          {proposal.validation && !changed && (
            <CompareRow
              ref={resultRef}
              proposal={proposal}
              validation={proposal.validation}
              approved={approved}
              open={open}
            />
          )}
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
