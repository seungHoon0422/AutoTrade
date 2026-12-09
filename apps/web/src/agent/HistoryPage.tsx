import { useCallback, useEffect, useId, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  getHistory,
  postRun,
  PricesMismatchError,
  PricesUnavailableError,
  type HistoryItem,
  type KeyValueKey,
} from "../api";
import Button from "../components/Button";
import ErrorLine from "../components/ErrorLine";
import Page from "../components/Page";
import { formatAbsPct, formatDate, formatLocal, formatLocalDay, formatSignedPct, formatSignedWon, formatWon } from "../format";
import { KEY_VALUES } from "../onboarding/onboardingText";
import ChangeTable from "../proposals/ChangeTable";
import { Cell } from "../proposals/CompareRow";
import { capitalOf } from "../proposals/compare";
import { TEXT as SIM_TEXT } from "../simulation/simText";
import { TEXT } from "./historyText";
import RollbackRow from "./RollbackRow";
import "../components/Button.css";
import "../onboarding/onboarding.css"; // .result-time, .basis-table
import "./agent.css"; // .agent-col, .agent-status, .agent-muted, .agent-start, .agent-note, .auto-confirm-*
import "../simulation/simulation.css"; // .sim-up, .sim-down, .sim-sr, .sim-nowrap
import "../proposals/proposals.css"; // .prop-row, .prop-table, .prop-compare
import "./history.css";

/** 이 시간 전에는 main을 비워 둔다(깜빡임 방지). 8초·60초 timeout은 api.ts */
const LOADING_DELAY_MS = 300;

type Phase = "loading" | "error" | "empty" | "ready";
/** "돌려 보기" 자리 (지금 규칙에 결과가 없을 때) */
type RunState = "idle" | "running" | "pricesFailed" | "pricesMismatch" | "serverFailed";

function kvOf(key: KeyValueKey) {
  return KEY_VALUES.find((kv) => kv.key === key);
}

function whatOf(item: HistoryItem): string {
  if (item.source === "onboarding") return TEXT.firstRule;
  if (item.source === "rollback") return item.rollback_to === null ? "" : TEXT.rollbackWhat(item.rollback_to);
  const change = item.changes[0];
  if (!change) return "";
  const kv = kvOf(change.key);
  const unit = kv?.unit ?? "";
  return TEXT.what(kv?.label ?? change.key, `${change.from}${unit}`, `${change.to}${unit}`);
}

/** ?v= 숫자만. 아니면 null (모두 접힘, 오류 없음) */
function parseVersion(raw: string | null): number | null {
  return raw !== null && /^\d+$/.test(raw) ? Number(raw) : null;
}

/** 변경 이력 (S6a). 주소 = /agent/history?v={버전} (펼친 줄) */
export default function HistoryPage() {
  const [params, setParams] = useSearchParams();
  const [phase, setPhase] = useState<Phase>("loading");
  const [showLoading, setShowLoading] = useState(false);
  const [retrying, setRetrying] = useState(false);
  const [items, setItems] = useState<HistoryItem[]>([]);
  const [runState, setRunState] = useState<RunState>("idle");
  /** 되돌린 뒤 새 맨 위 줄 버튼으로 포커스를 옮길 때마다 +1 */
  const [focusTop, setFocusTop] = useState(0);
  const busy = useRef(false);
  const alive = useRef(true);

  const load = useCallback(async () => {
    try {
      const next = await getHistory();
      if (!alive.current) return;
      setItems(next);
      setPhase(next.length ? "ready" : "empty");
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

  /** 지금 규칙으로 한 번 돌리기 (모의매매 "시작"과 같은 POST /api/runs). 끝나면 이력을 다시 읽는다 */
  async function runNow() {
    if (busy.current) return;
    busy.current = true;
    setRunState("running");
    try {
      await postRun();
      if (!alive.current) return;
      await load();
      if (alive.current) setRunState("idle");
    } catch (e) {
      if (!alive.current) return;
      if (e instanceof PricesMismatchError) setRunState("pricesMismatch"); // 새로 고침 전까지 (L1e3)
      else setRunState(e instanceof PricesUnavailableError ? "pricesFailed" : "serverFailed");
    } finally {
      busy.current = false;
    }
  }

  /** 되돌린 뒤 (S6b): 이력 다시 읽기 → 새 맨 위 줄 펼침(?v= replace) → 포커스 그 줄 버튼. 알림 문장 없음.
   * 다시 읽기가 실패하면 load()가 서버 꺼짐 상태로 바꾼다 */
  const afterRollback = useCallback(async () => {
    try {
      const next = await getHistory();
      if (!alive.current) return;
      setItems(next);
      setPhase(next.length ? "ready" : "empty");
      setRunState("idle");
      if (next.length) {
        setParams({ v: String(next[0].version) }, { replace: true });
        setFocusTop((n) => n + 1);
      }
    } catch {
      if (alive.current) setPhase("error");
    }
  }, [setParams]);

  const openVersion = parseVersion(params.get("v"));

  // 펼침 ?v={버전}, 같은 줄을 다시 누르면 접음. 뒤로 가기가 쌓이지 않게 replace. focus는 옮기지 않는다
  function toggle(version: number) {
    setParams(version === openVersion ? {} : { v: String(version) }, { replace: true });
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
        <p className="agent-status agent-muted">{TEXT.noAgent}</p>
        <Link to="/onboarding" className="btn btn--primary agent-start">
          {TEXT.startOnboarding}
        </Link>
      </>
    );
  } else {
    body = (
      <>
        <p className="agent-note">{TEXT.intro}</p>
        <HistoryList
          items={items}
          openVersion={openVersion}
          onToggle={toggle}
          runState={runState}
          onRun={runNow}
          onRollback={afterRollback}
          onReload={load}
          focusTop={focusTop}
        />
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

interface ListProps {
  items: HistoryItem[];
  openVersion: number | null;
  onToggle: (version: number) => void;
  runState: RunState;
  onRun: () => void;
  onRollback: () => Promise<void>;
  onReload: () => Promise<void>;
  /** 바뀔 때마다 맨 위 줄 버튼에 포커스 (0이면 그대로) */
  focusTop: number;
}

/** 선 목록 + 누른 줄 바로 아래 펼침 (S4와 같은 모양). 한 번에 하나만 */
function HistoryList({ items, openVersion, onToggle, runState, onRun, onRollback, onReload, focusTop }: ListProps) {
  const baseId = useId();
  const openRef = useRef<HTMLLIElement>(null);
  const topRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (focusTop > 0) topRef.current?.focus();
  }, [focusTop]);

  // 처음 열 때 주소의 v가 있으면 그 줄을 화면 안으로 (focus는 h1 그대로). 누를 때는 스크롤하지 않는다
  useEffect(() => {
    const frame = requestAnimationFrame(() => openRef.current?.scrollIntoView({ block: "nearest" }));
    return () => cancelAnimationFrame(frame);
  }, []);

  return (
    <ul className="hist-list">
      {items.map((item, i) => {
        const open = item.version === openVersion;
        const panelId = `${baseId}-${item.version}`;
        const day = formatLocalDay(item.created_at);
        const who = TEXT.who(item);
        return (
          <li key={item.version} className="hist-item" ref={open ? openRef : undefined}>
            <button
              ref={i === 0 ? topRef : undefined}
              type="button"
              className="hist-row"
              aria-expanded={open}
              aria-controls={panelId}
              onClick={() => onToggle(item.version)}
            >
              <span className="hist-date">{day}</span> <span className="hist-who">{who}</span>{" "}
              <span className="hist-what">{whatOf(item)}</span>{" "}
              <span className="hist-amount">{item.after ? formatWon(item.after.final_krw) : ""}</span>
            </button>
            <div id={panelId} className="hist-panel" role="region" aria-label={`${day} ${who}`} hidden={!open}>
              {open && (
                <HistoryDetail
                  item={item}
                  current={items[0]}
                  target={item.rollback_to === null ? undefined : items.find((v) => v.version === item.rollback_to)}
                  runState={runState}
                  onRun={onRun}
                  onRollback={onRollback}
                  onReload={onReload}
                />
              )}
            </div>
          </li>
        );
      })}
    </ul>
  );
}

function stepText(item: HistoryItem, kind: "checked" | "found"): string {
  return item.proposal?.steps.find((s) => s.kind === kind)?.text ?? "";
}

interface DetailProps {
  item: HistoryItem;
  /** 맨 위 줄 = 지금 규칙. 결과가 없을 때 "돌려 보기"는 이 줄에만, "되돌리기"는 이 줄이 아닐 때만 */
  current: HistoryItem;
  /** 되돌린 줄이면 대상 줄 (그때 결과) */
  target: HistoryItem | undefined;
  runState: RunState;
  onRun: () => void;
  onRollback: () => Promise<void>;
  onReload: () => Promise<void>;
}

/** 펼침: 시각 → 판단 과정(또는 처음 규칙, 되돌린 줄은 바뀐 값 → 그때 결과) → 검증 → 모의매매 → 되돌리기.
 * 없는 덩어리는 줄 자체를 그리지 않는다 */
function HistoryDetail({ item, current, target, runState, onRun, onRollback, onReload }: DetailProps) {
  const p = item.proposal;
  const change = item.changes[0];
  const evidence = p?.evidence[0];
  const validation = p?.validation ?? null;
  const onboarding = item.source === "onboarding";
  const rolledBack = item.source === "rollback";
  const isCurrent = item.version === current.version;

  return (
    <>
      <p className="result-time hist-time">
        <time dateTime={item.created_at}>{formatLocal(item.created_at)}</time>
        {onboarding ? TEXT.createdSuffix : rolledBack ? TEXT.rolledBackSuffix : TEXT.changedSuffix}
      </p>
      <dl className="hist-dl">
        {onboarding && (
          <div className="prop-row hist-pair hist-pair--group">
            <dt>{TEXT.rowRules}</dt>
            <dd>
              <RulesTable keyValues={item.key_values} />
              <p className="hist-link">
                <Link to="/onboarding" className="btn btn--text btn--blue">
                  {TEXT.diagnosisLink}
                </Link>
              </p>
            </dd>
          </div>
        )}
        {rolledBack && item.changes.length > 0 && (
          <div className="prop-row hist-pair hist-pair--group">
            <dt>{TEXT.rowChanged}</dt>
            <dd>
              <ChangesTable changes={item.changes} keyValues={item.key_values} />
            </dd>
          </div>
        )}
        {rolledBack && target?.after && (
          <div className="prop-row hist-pair hist-pair--group">
            <dt>{TEXT.rowThen}</dt>
            <dd>
              <RunResult after={target.after} link={false} />
            </dd>
          </div>
        )}
        {p && (
          <>
            <div className="prop-row hist-pair hist-pair--group">
              <dt>{TEXT.rowChecked}</dt>
              <dd>{stepText(item, "checked")}</dd>
            </div>
            <div className="prop-row hist-pair">
              <dt>{TEXT.rowFound}</dt>
              <dd>
                <p>{stepText(item, "found")}</p>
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
            {change && (
              <div className="prop-row hist-pair">
                <dt>{TEXT.rowSo}</dt>
                <dd>
                  <ChangeTable change={change} keyValues={item.key_values} approved />
                </dd>
              </div>
            )}
          </>
        )}
        {p && validation && (
          <div className="prop-row hist-pair hist-pair--group">
            <dt>{TEXT.rowValidation}</dt>
            <dd>
              <p className="prop-compare-head">
                {SIM_TEXT.heading(
                  Number((evidence?.date ?? "").slice(0, 4)),
                  formatWon(capitalOf(validation.current)),
                )}
              </p>
              <div className="prop-compare">
                <Cell label={TEXT.colBefore} summary={validation.current} />
                <Cell label={TEXT.colAfter} summary={validation.proposed} />
              </div>
              {item.by === "auto" && <p className="hist-auto">{TEXT.autoNote}</p>}
            </dd>
          </div>
        )}
        <div className="prop-row hist-pair hist-pair--group">
          <dt>{TEXT.rowRun}</dt>
          <dd>
            {item.after ? (
              <RunResult after={item.after} />
            ) : (
              <>
                <p className="hist-none">{TEXT.noRun}</p>
                {isCurrent && <RunSlot runState={runState} onRun={onRun} />}
              </>
            )}
          </dd>
        </div>
      </dl>
      {!isCurrent && (
        <RollbackRow item={item} now={current.key_values} onDone={onRollback} onReload={onReload} />
      )}
    </>
  );
}

/** 되돌린 줄 바뀐 값. 키 하나면 ChangeTable(금액 줄 포함), 여럿이면 키마다 한 줄 (S5a ChangeTable 규칙) */
function ChangesTable({ changes, keyValues }: { changes: HistoryItem["changes"]; keyValues: HistoryItem["key_values"] }) {
  if (changes.length === 1) return <ChangeTable change={changes[0]} keyValues={keyValues} approved />;
  return (
    <table className="basis-table prop-table">
      <caption className="sim-sr">{TEXT.rowChanged}</caption>
      <thead>
        <tr>
          <td />
          <th scope="col">{TEXT.colBefore}</th>
          <th scope="col">{TEXT.colAfter}</th>
        </tr>
      </thead>
      <tbody>
        {changes.map((c) => {
          const kv = kvOf(c.key);
          const unit = kv?.unit ?? "";
          return (
            <tr key={c.key}>
              <th scope="row">
                {kv?.label ?? c.key}
                <span className="basis-source">{kv?.sub}</span>
              </th>
              <td className="prop-now">
                {c.from}
                {unit}
              </td>
              <td className="prop-next">
                {c.to}
                {unit}
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

/** 진단 줄: 처음 규칙 세 값 (basis-table 모양, 값 오른쪽) */
function RulesTable({ keyValues }: { keyValues: HistoryItem["key_values"] }) {
  return (
    <table className="basis-table hist-rules">
      <tbody>
        {KEY_VALUES.map((kv) => (
          <tr key={kv.key}>
            <th scope="row">{kv.label}</th>
            <td>
              {keyValues[kv.key]}
              {kv.unit}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** 그 규칙으로 돌린 가장 최근 모의매매 한 칸. 색은 손익 숫자에만 */
function RunResult({ after, link = true }: { after: NonNullable<HistoryItem["after"]>; link?: boolean }) {
  const { final_krw, pnl_krw, pnl_pct } = after;
  const tone = pnl_krw > 0 ? "hist-pnl sim-up" : pnl_krw < 0 ? "hist-pnl sim-down" : "hist-pnl";
  const pct = pnl_krw === 0 ? 0 : Math.sign(pnl_krw) * Math.abs(pnl_pct);
  const spoken =
    pnl_krw > 0
      ? SIM_TEXT.srUp(formatWon(pnl_krw), formatAbsPct(pnl_pct))
      : pnl_krw < 0
        ? SIM_TEXT.srDown(formatWon(-pnl_krw), formatAbsPct(pnl_pct))
        : SIM_TEXT.srFlat;
  return (
    <>
      <p>{SIM_TEXT.heading(Number(after.period_start.slice(0, 4)), formatWon(capitalOf(after)))}</p>
      <p className="hist-final">{formatWon(final_krw)}</p>
      <p className={tone}>
        <span aria-hidden="true">
          <span className="sim-nowrap">{formatSignedWon(pnl_krw)}</span>{" "}
          <span className="sim-nowrap">({formatSignedPct(pct)})</span>
        </span>
        <span className="sim-sr">{spoken}</span>
      </p>
      {link && (
        <p className="hist-link">
          <Link to={`/decisions?run=${after.run_id}`} className="btn btn--text btn--blue">
            {TEXT.decisionsLink}
          </Link>
        </p>
      )}
    </>
  );
}

function RunSlot({ runState, onRun }: { runState: RunState; onRun: () => void }) {
  let slot;
  if (runState === "running") {
    slot = (
      <p className="agent-muted" aria-live="polite">
        {TEXT.running}
      </p>
    );
  } else if (runState === "pricesMismatch") {
    slot = <ErrorLine message={TEXT.pricesMismatch} />;
  } else if (runState === "pricesFailed" || runState === "serverFailed") {
    slot = (
      <ErrorLine
        message={runState === "pricesFailed" ? TEXT.pricesFailed : TEXT.error}
        retryLabel={TEXT.retry}
        onRetry={onRun}
      />
    );
  } else {
    slot = <Button onClick={onRun}>{TEXT.run}</Button>;
  }
  return <div className="hist-slot">{slot}</div>;
}
