import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  autoAppliedTo,
  getHarness,
  getLatestProposal,
  isOpen,
  type Harness,
  type KeyValueKey,
  type Proposal,
} from "../api";
import ErrorLine from "../components/ErrorLine";
import Page from "../components/Page";
import { formatLocal, formatWon } from "../format";
import { KEY_VALUES } from "../onboarding/onboardingText";
import { PROPOSALS_PATH, TEXT as PROPOSAL_TEXT } from "../proposals/proposalText";
import AutoApplyRow from "./AutoApplyRow";
import MoneyBlock from "./MoneyBlock";
import RawFiles from "./RawFiles";
import { TEXT } from "./agentText";
import { HISTORY_PATH, TEXT as HISTORY_TEXT } from "./historyText";
import { computeMoney, DEFAULT_AMOUNT_MAN, WON_PER_MAN, type Money } from "./money";
import "../components/Button.css";
import "../onboarding/onboarding.css"; // .result-time, .basis-table
import "./agent.css";
import "../proposals/proposals.css"; // .prop-waiting

/** 이 시간 전에는 main을 비워 둔다(깜빡임 방지). 8초 timeout은 api.ts */
const LOADING_DELAY_MS = 300;

type Phase = "loading" | "error" | "empty" | "ready";

/** 고칠 수 있는 것 표의 행 순서 */
const EDITABLE_ROWS: readonly { key: KeyValueKey; unit: string; amount: "buy" | "invest" | "stop" }[] = [
  { key: "position_size_pct", unit: TEXT.pctUnit, amount: "buy" },
  { key: "max_positions", unit: TEXT.countUnit, amount: "invest" },
  { key: "stop_loss_pct", unit: TEXT.pctUnit, amount: "stop" },
];

function labelOf(key: KeyValueKey): string {
  return KEY_VALUES.find((kv) => kv.key === key)?.label ?? key;
}

function EditableTable({ harness, money }: { harness: Harness; money: Money }) {
  return (
    <table className="basis-table agent-table">
      <thead>
        <tr>
          <td />
          <th scope="col">{TEXT.colSetting}</th>
          <th scope="col">{TEXT.colAmount(formatWon(money.base))}</th>
        </tr>
      </thead>
      <tbody>
        {EDITABLE_ROWS.map((row) => (
          <tr key={row.key}>
            <th scope="row">
              {labelOf(row.key)}
              <span className="basis-source">{TEXT.rowSub[row.key]}</span>
            </th>
            <td className="agent-strong">
              {harness.key_values[row.key]}
              {row.unit}
            </td>
            <td>{formatWon(money[row.amount])}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function LockedTable({ locked }: { locked: Harness["locked"] }) {
  const mode = TEXT.mode[locked.mode];
  return (
    <table className="basis-table agent-table agent-table--locked">
      <tbody>
        <tr>
          <th scope="row">
            {TEXT.modeLabel}
            <span className="basis-source">{mode.sub}</span>
          </th>
          <td className="agent-strong">{mode.value}</td>
        </tr>
        <tr>
          <th scope="row">{TEXT.lossLimitLabel}</th>
          {locked.loss_limit === null ? (
            <td className="basis-none">{TEXT.lossLimitNone}</td>
          ) : (
            // 숫자 형식(%, 원)은 손실 한도를 만드는 스텝에서 정한다 (S2.design 2-4)
            <td className="agent-strong">{String(locked.loss_limit)}</td>
          )}
        </tr>
      </tbody>
    </table>
  );
}

export default function AgentPage() {
  const [phase, setPhase] = useState<Phase>("loading");
  const [showLoading, setShowLoading] = useState(false);
  const [retrying, setRetrying] = useState(false);
  const [harness, setHarness] = useState<Harness | null>(null);
  /** 화면 안 계산용 기준 금액(만 원). 서버·localStorage·URL 어디에도 남기지 않는다 */
  const [amountMan, setAmountMan] = useState(DEFAULT_AMOUNT_MAN);
  /** 자동 적용 스위치 (D55). harness와 같은 응답의 형제 키 */
  const [autoApply, setAutoApply] = useState(false);
  /** 최근 제안: 링크 판단용. 부가 정보라 실패하면 링크만 숨긴다 (D56·D64) */
  const [latest, setLatest] = useState<Proposal | null>(null);
  const alive = useRef(true);

  // 요청 하나: GET /api/agent/harness 에 key_values·locked·files·settings가 다 있다 (D19·D21·D55)
  const load = useCallback(async () => {
    try {
      const { harness: current, settings } = await getHarness();
      if (!alive.current) return;
      setHarness(current);
      setAutoApply(settings.auto_apply);
      setPhase(current ? "ready" : "empty");
    } catch {
      if (alive.current) setPhase("error");
    }
  }, []);

  useEffect(() => {
    alive.current = true;
    const timer = setTimeout(() => setShowLoading(true), LOADING_DELAY_MS);
    void load();
    getLatestProposal()
      .then((p) => alive.current && setLatest(p))
      .catch(() => alive.current && setLatest(null));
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
  } else if (phase === "empty" || !harness) {
    body = (
      <>
        <p className="agent-status agent-muted">{TEXT.empty}</p>
        <Link to="/onboarding" className="btn btn--primary agent-start">
          {TEXT.startOnboarding}
        </Link>
      </>
    );
  } else {
    const money = computeMoney(amountMan * WON_PER_MAN, harness.key_values);
    // 기다리는 제안, 또는 지금 버전을 자동 적용이 만든 때 (D56·D64)
    const link = isOpen(latest)
      ? PROPOSAL_TEXT.waitingLink
      : autoAppliedTo(latest, { version: harness.version })
        ? PROPOSAL_TEXT.autoAppliedLink
        : null;
    body = (
      <>
        <p className="result-time">
          <time dateTime={harness.created_at}>{formatLocal(harness.created_at)}</time>
          {TEXT.createdSuffix}
        </p>
        <p className="agent-history-row">
          <Link to={HISTORY_PATH} className="btn btn--text btn--blue">
            {HISTORY_TEXT.pageTitle}
          </Link>
        </p>
        {link && (
          <p className="prop-waiting-row">
            <Link to={PROPOSALS_PATH} className="prop-waiting">
              {link}
            </Link>
          </p>
        )}
        <MoneyBlock
          money={money}
          positions={harness.key_values.max_positions}
          amountMan={amountMan}
          onApply={setAmountMan}
        />
        <section className="agent-section" aria-labelledby="agent-editable">
          <h2 id="agent-editable" className="agent-h2">
            {TEXT.editableHeading}
          </h2>
          <p className="agent-note">{autoApply ? TEXT.editableNoteAuto : TEXT.editableNote}</p>
          <AutoApplyRow enabled={autoApply} onChange={setAutoApply} />
          <EditableTable harness={harness} money={money} />
        </section>
        <section className="agent-section" aria-labelledby="agent-locked">
          <h2 id="agent-locked" className="agent-h2">
            {TEXT.lockedHeading}
          </h2>
          <p className="agent-note">{TEXT.lockedNote}</p>
          <LockedTable locked={harness.locked} />
        </section>
        <RawFiles files={harness.files} />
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
