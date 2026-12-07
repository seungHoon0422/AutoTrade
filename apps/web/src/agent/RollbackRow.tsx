import { useEffect, useId, useRef, useState, type KeyboardEvent } from "react";
import { NoChangeError, postRollback, type HistoryItem } from "../api";
import Button from "../components/Button";
import { KEY_VALUES } from "../onboarding/onboardingText";
import { TEXT } from "./historyText";

type KeyValues = HistoryItem["key_values"];

/** 지금 → 대상으로 바뀌는 값만 "손절 기준은 12%에서 10%로" (키 순서는 KEY_VALUES) */
function changedText(now: KeyValues, target: KeyValues): string[] {
  return KEY_VALUES.filter((kv) => now[kv.key] !== target[kv.key]).map((kv) =>
    TEXT.rollbackChange(kv.label, `${now[kv.key]}${kv.unit}`, `${target[kv.key]}${kv.unit}`),
  );
}

interface Props {
  item: HistoryItem;
  /** 지금 규칙 세 값 (이력 맨 위 줄) */
  now: KeyValues;
  /** 201 뒤. 부르는 쪽이 이력을 다시 읽고 새 맨 위 줄을 펼친다 */
  onDone: () => Promise<void>;
  /** 409 no_change 뒤 이력만 다시 읽는다 */
  onReload: () => Promise<void>;
}

/** 지난 줄 펼침 맨 아래 (S6b.design 1절). "되돌리기" → 같은 자리에 확인 문장 + 되돌리기 / 취소.
 * 모달 없음 (S5c 스위치 확인과 같은 모양). 실패하면 확인 줄 그대로, 아래 실패 줄 */
export default function RollbackRow({ item, now, onDone, onReload }: Props) {
  const [confirming, setConfirming] = useState(false);
  const [saving, setSaving] = useState(false);
  const [failed, setFailed] = useState(false);
  const [noChange, setNoChange] = useState(false);
  const confirmId = useId();
  const openRef = useRef<HTMLButtonElement>(null);
  const confirmRef = useRef<HTMLParagraphElement>(null);
  const alive = useRef(true);

  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
    };
  }, []);

  useEffect(() => {
    if (confirming) confirmRef.current?.focus();
  }, [confirming]);

  const changed = changedText(now, item.key_values);
  if (noChange || changed.length === 0) {
    return <p className="hist-rollback hist-same">{TEXT.sameAsNow}</p>;
  }

  async function confirm() {
    if (saving) return;
    setSaving(true);
    setFailed(false);
    try {
      await postRollback(item.version);
      if (!alive.current) return;
      await onDone();
    } catch (e) {
      if (!alive.current) return;
      if (e instanceof NoChangeError) {
        setNoChange(true);
        setConfirming(false);
        await onReload();
      } else {
        setFailed(true);
      }
    } finally {
      if (alive.current) setSaving(false);
    }
  }

  function cancel() {
    setConfirming(false);
    setFailed(false);
    // 버튼이 다시 그려진 뒤 포커스
    requestAnimationFrame(() => openRef.current?.focus());
  }

  function onConfirmKey(e: KeyboardEvent<HTMLDivElement>) {
    if (e.key === "Escape" && !saving) cancel();
  }

  if (!confirming) {
    return (
      <div className="hist-rollback">
        {/* Button은 ref를 넘기지 않아 같은 class의 button (취소·Esc 뒤 포커스) */}
        <button
          ref={openRef}
          type="button"
          className="btn btn--text btn--blue"
          aria-expanded={false}
          onClick={() => setConfirming(true)}
        >
          {TEXT.rollback}
        </button>
      </div>
    );
  }

  return (
    <div
      role="group"
      aria-labelledby={confirmId}
      aria-busy={saving || undefined}
      className="hist-rollback"
      onKeyDown={onConfirmKey}
    >
      <p id={confirmId} ref={confirmRef} tabIndex={-1} className="auto-confirm-text">
        {TEXT.rollbackConfirm(item.version, changed)}
      </p>
      <div className="prop-buttons auto-confirm-buttons">
        <Button onClick={() => void confirm()} disabled={saving}>
          {TEXT.rollback}
        </Button>
        <Button variant="text" onClick={cancel} disabled={saving}>
          {TEXT.rollbackCancel}
        </Button>
      </div>
      {failed && (
        <p role="alert" className="auto-fail">
          {TEXT.rollbackFailed}
        </p>
      )}
    </div>
  );
}
